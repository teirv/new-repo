"""Run a user's saved searches, store new postings and send notifications."""
import logging
import threading
from datetime import timedelta

from sqlalchemy import select

from .db import Job, RunLog, SessionLocal, User, utcnow
from .levels import extract_years_required, infer_level
from .matching import score_job
from .notify import notify
from .sources import enabled_sources

log = logging.getLogger("jobscout.search")
_running: set[int] = set()
_lock = threading.Lock()

FREQUENCY = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}


def is_due(user: User, now=None) -> bool:
    if user.frequency not in FREQUENCY or not (user.target_titles or user.skills):
        return False
    now = now or utcnow()
    # Allow a little slack so a daily run doesn't drift later each day.
    return user.last_run_at is None or now - user.last_run_at >= FREQUENCY[user.frequency] - timedelta(minutes=30)


def build_queries(user: User) -> list[dict]:
    """Two kinds of search:

    * similar - postings with titles like mine (nationwide by default) for pay/level comparison
    * match   - jobs within my radius that fit my titles, skills and schooling
    """
    queries = []
    titles = [t for t in (user.target_titles or []) if t.strip()][:4]
    local = {"where": user.location, "radius_miles": user.radius_miles} if user.location else {}
    for t in titles:
        if user.similar_scope == "radius" and local:
            queries.append({"kind": "similar", "what": t, **local})
        else:
            queries.append({"kind": "similar", "what": t})
        if local:
            queries.append({"kind": "match", "what": t, **local})
    skills = [s for s in (user.skills or []) if s.strip()][:8]
    if skills and local:
        queries.append({"kind": "match", "what_or": skills, **local})
    if not local and skills and not titles:
        queries.append({"kind": "match", "what_or": skills})
    return queries


def run_search(user_id: int, trigger: str = "schedule") -> RunLog | None:
    with _lock:
        if user_id in _running:
            return None
        _running.add(user_id)
    try:
        return _run(user_id, trigger)
    finally:
        with _lock:
            _running.discard(user_id)


def is_running(user_id: int) -> bool:
    return user_id in _running


def _run(user_id: int, trigger: str) -> RunLog:
    with SessionLocal() as session:
        user = session.get(User, user_id)
        run = RunLog(user_id=user_id, trigger=trigger)
        session.add(run)
        session.commit()
        errors: list[str] = []
        sources = enabled_sources()
        if not sources:
            errors.append("No job sources configured. Add Adzuna/USAJOBS keys or set DEMO_MODE=true.")

        new_jobs: list[Job] = []
        seen = 0
        now = utcnow()
        for q in build_queries(user):
            kind = q.pop("kind")
            label = q.get("what") or ", ".join(q.get("what_or", []))
            for src in sources:
                try:
                    postings = src.search(**q, max_results=50)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{src.name} '{label}': {e}")
                    continue
                for p in postings:
                    if not p.external_id or not p.title:
                        continue
                    seen += 1
                    job = session.scalar(select(Job).where(
                        Job.user_id == user_id, Job.source == p.source, Job.external_id == p.external_id))
                    if job:
                        job.last_seen_at = now
                        if kind == "match" and job.kind != "match":
                            job.kind = "match"  # local fit beats "similar elsewhere"
                        continue
                    years = extract_years_required(p.description)
                    score, matched = score_job(p.title, p.description, user.target_titles or [],
                                               user.skills or [], user.years_experience or 0, years,
                                               user.degrees or [])
                    if kind == "match" and score < (user.min_match_score or 0):
                        continue
                    job = Job(
                        user_id=user_id, source=p.source, external_id=p.external_id, kind=kind,
                        query=label[:255], title=p.title[:512], company=p.company[:255] or "Unknown",
                        location=p.location[:255], salary_min=p.salary_min, salary_max=p.salary_max,
                        salary_estimated=p.salary_estimated,
                        level=infer_level(p.title, p.extra.get("grade", "")),
                        years_required=years, match_score=score, matched_skills=matched,
                        url=p.url, description=p.description, posted_at=p.posted_at,
                        first_seen_at=now, last_seen_at=now,
                    )
                    session.add(job)
                    session.flush()
                    new_jobs.append(job)

        user.last_run_at = now
        run.finished_at = utcnow()
        run.found = seen
        run.new = len(new_jobs)
        run.errors = "\n".join(errors)
        session.commit()

        if new_jobs:
            matches = sorted([j for j in new_jobs if j.kind == "match"], key=lambda j: -j.match_score)
            similar = [j for j in new_jobs if j.kind == "similar"]
            lines = []
            if matches:
                lines.append(f"{len(matches)} new jobs near you that fit your resume:")
                for j in matches[:5]:
                    lines.append(f"  • {j.title} at {j.company} ({int(j.match_score * 100)}% match{_pay(j)})")
            if similar:
                lines.append(f"{len(similar)} new similar roles added to your pay comparison.")
            notify(session, user, f"JobScout: {len(new_jobs)} new jobs", "\n".join(lines), "/jobs?new=1")
        elif errors and trigger == "manual":
            notify(session, user, "JobScout search had problems", "\n".join(errors[:5]), "/")
        log.info("User %s search: %s seen, %s new, %s errors", user_id, seen, len(new_jobs), len(errors))
        return run


def _pay(j: Job) -> str:
    if j.salary_min or j.salary_max:
        lo, hi = j.salary_min or j.salary_max, j.salary_max or j.salary_min
        return f", ${lo / 1000:.0f}k–${hi / 1000:.0f}k" if lo != hi else f", ${lo / 1000:.0f}k"
    return ""


def run_due_searches():
    with SessionLocal() as session:
        ids = [u.id for u in session.scalars(select(User)) if is_due(u)]
    for uid in ids:
        try:
            run_search(uid, "schedule")
        except Exception:  # noqa: BLE001
            log.exception("Scheduled search failed for user %s", uid)
