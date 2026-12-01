"""Score how well a posting matches the user's resume profile."""
import re

from .resume import find_skills

DEGREE_RANK = {"High School": 0, "Associate": 1, "Bachelor": 2, "Master": 3, "MBA": 3, "Doctorate": 4}


def _norm(s: str) -> set[str]:
    stop = {"and", "of", "the", "a", "an", "for", "to", "in", "i", "ii", "iii", "sr", "jr",
            "senior", "junior", "lead", "staff", "principal"}
    return {w for w in re.findall(r"[a-z0-9+#]+", s.lower()) if w not in stop}


def score_job(title: str, description: str, profile_titles: list[str], profile_skills: list[str],
              years_experience: float, years_required: float | None,
              degrees: list[str]) -> tuple[float, list[str]]:
    """Return (score 0..1, matched skills)."""
    text = f"{title}\n{description}"
    job_skills = set(find_skills(text, extra=profile_skills))
    mine = {s.lower() for s in profile_skills}
    matched = sorted(s for s in job_skills if s.lower() in mine)

    # Skill overlap: what share of the job's recognised skills do I have,
    # blended with how many of my skills it uses (capped so long resumes aren't punished).
    if job_skills:
        coverage = len(matched) / len(job_skills)
        breadth = min(1.0, len(matched) / 5)
        skill_score = 0.6 * coverage + 0.4 * breadth
    else:
        skill_score = 0.3 if not mine else 0.15

    # Title similarity to any of my titles.
    tw = _norm(title)
    title_score = 0.0
    for pt in profile_titles:
        pw = _norm(pt)
        if pw and tw:
            title_score = max(title_score, len(tw & pw) / len(pw | tw) * 1.5)
    title_score = min(1.0, title_score)

    score = 0.55 * skill_score + 0.45 * title_score

    # Experience fit.
    if years_required is not None:
        gap = years_required - (years_experience or 0)
        if gap > 2:
            score *= max(0.4, 1 - 0.12 * (gap - 2))
        elif gap < -8:
            score *= 0.85  # likely too junior for me

    # Degree requirement.
    low = description.lower()
    my_rank = max([DEGREE_RANK.get(d.split(" in ")[0].split(" (")[0], 0) for d in degrees] or [0])
    if re.search(r"\b(phd|ph\.d|doctorate)\b.{0,40}\brequired\b", low) and my_rank < 4:
        score *= 0.7
    elif re.search(r"\bmaster'?s\b.{0,40}\brequired\b", low) and my_rank < 3:
        score *= 0.8
    elif re.search(r"\bbachelor'?s\b.{0,40}\brequired\b", low) and my_rank < 2:
        score *= 0.85

    return round(min(1.0, score), 3), matched
