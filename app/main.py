import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from starlette.middleware.sessions import SessionMiddleware

from . import scheduler
from .auth import LoginRequired, current_user, hash_password, verify_password
from .compare import company_matrix, level_summary
from .config import settings
from .db import Job, Notification, Resume, RunLog, SessionLocal, User, init_db
from .levels import LEVEL_ORDER
from .notify import email_configured, notify
from .resume import extract_text, parse_resume
from .search import build_queries, is_running, run_search
from .sources import enabled_sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
BASE = Path(__file__).parent
MAX_UPLOAD = 5 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="JobScout", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, session_cookie="jobscout",
                   max_age=60 * 60 * 24 * 30, same_site="lax", https_only=settings.secure_cookies)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


def money(v):
    return f"${v:,.0f}" if v else "—"


def kmoney(v):
    return f"${v / 1000:,.0f}k" if v else "—"


templates.env.filters["money"] = money
templates.env.filters["kmoney"] = kmoney


@app.exception_handler(LoginRequired)
async def _login_redirect(request: Request, exc: LoginRequired):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": "login required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def csrf_token(request: Request) -> str:
    tok = request.session.get("csrf")
    if not tok:
        tok = secrets.token_urlsafe(24)
        request.session["csrf"] = tok
    return tok


def check_csrf(request: Request, token: str):
    if not token or not secrets.compare_digest(token, request.session.get("csrf", "")):
        raise LoginRequired()


def render(request: Request, name: str, user: User | None = None, **ctx):
    unread = 0
    if user:
        with SessionLocal() as s:
            unread = s.scalar(select(func.count()).select_from(Notification).where(
                Notification.user_id == user.id, Notification.read.is_(False))) or 0
    return templates.TemplateResponse(request, name, {
        "user": user, "unread": unread, "csrf": csrf_token(request),
        "flash": request.session.pop("flash", None), **ctx})


def flash(request: Request, msg: str):
    request.session["flash"] = msg


def _split(text: str) -> list[str]:
    seen, out = set(), []
    for part in text.replace("\n", ",").split(","):
        p = part.strip()
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


# ---------- auth ----------

def _signup_open() -> bool:
    with SessionLocal() as s:
        has_users = s.scalar(select(func.count()).select_from(User)) > 0
    return settings.allow_signup or not has_users


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return render(request, "login.html", signup_open=_signup_open())


@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), csrf: str = Form("")):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        user = s.scalar(select(User).where(User.email == email.strip().lower()))
    if not user or not verify_password(password, user.password_hash):
        flash(request, "Wrong email or password.")
        return RedirectResponse("/login", status_code=303)
    request.session.clear()
    request.session["uid"] = user.id
    return RedirectResponse("/", status_code=303)


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if not _signup_open():
        flash(request, "Sign-ups are closed on this server.")
        return RedirectResponse("/login", status_code=303)
    return render(request, "register.html")


@app.post("/register")
def register(request: Request, email: str = Form(...), password: str = Form(...), name: str = Form(""),
             csrf: str = Form("")):
    check_csrf(request, csrf)
    if not _signup_open():
        return RedirectResponse("/login", status_code=303)
    email = email.strip().lower()
    if len(password) < 8 or "@" not in email:
        flash(request, "Use a valid email and a password of at least 8 characters.")
        return RedirectResponse("/register", status_code=303)
    with SessionLocal() as s:
        if s.scalar(select(User).where(User.email == email)):
            flash(request, "That email is already registered.")
            return RedirectResponse("/register", status_code=303)
        first = s.scalar(select(func.count()).select_from(User)) == 0
        user = User(email=email, password_hash=hash_password(password), name=name.strip(), is_admin=first)
        s.add(user)
        s.commit()
        request.session.clear()
        request.session["uid"] = user.id
    flash(request, "Welcome! Start by uploading your resume.")
    return RedirectResponse("/resume", status_code=303)


@app.post("/logout")
def logout(request: Request, csrf: str = Form("")):
    check_csrf(request, csrf)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ---------- dashboard ----------

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, user: User = Depends(current_user)):
    with SessionLocal() as s:
        base = select(Job).where(Job.user_id == user.id, Job.hidden.is_(False))
        new_matches = s.scalars(base.where(Job.is_new.is_(True), Job.kind == "match")
                                .order_by(Job.match_score.desc()).limit(10)).all()
        counts = dict(s.execute(select(Job.kind, func.count()).where(Job.user_id == user.id)
                                .group_by(Job.kind)).all())
        new_count = s.scalar(select(func.count()).select_from(Job).where(
            Job.user_id == user.id, Job.is_new.is_(True), Job.hidden.is_(False))) or 0
        runs = s.scalars(select(RunLog).where(RunLog.user_id == user.id)
                         .order_by(RunLog.started_at.desc()).limit(5)).all()
        similar = s.scalars(base.where(Job.kind == "similar")).all()
    levels = level_summary(similar)
    return render(request, "dashboard.html", user, new_matches=new_matches, counts=counts,
                  new_count=new_count, runs=runs, levels=levels, running=is_running(user.id),
                  sources=[src.name for src in enabled_sources()], queries=build_queries(user))


@app.post("/run")
def run_now(request: Request, background: BackgroundTasks, csrf: str = Form(""),
            user: User = Depends(current_user)):
    check_csrf(request, csrf)
    if not (user.target_titles or user.skills):
        flash(request, "Add job titles or skills first (upload a resume or edit your profile).")
        return RedirectResponse("/resume", status_code=303)
    if not is_running(user.id):
        background.add_task(run_search, user.id, "manual")
        flash(request, "Search started. Results and a notification will appear shortly.")
    return RedirectResponse("/", status_code=303)


# ---------- resume / profile ----------

@app.get("/resume", response_class=HTMLResponse)
def resume_page(request: Request, user: User = Depends(current_user)):
    with SessionLocal() as s:
        resume = s.scalar(select(Resume).where(Resume.user_id == user.id).order_by(Resume.uploaded_at.desc()))
    return render(request, "resume.html", user, resume=resume)


@app.post("/resume")
async def upload_resume(request: Request, file: UploadFile = File(...), csrf: str = Form(""),
                        user: User = Depends(current_user)):
    check_csrf(request, csrf)
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        flash(request, "That file is over 5 MB.")
        return RedirectResponse("/resume", status_code=303)
    try:
        text = extract_text(file.filename or "", data)
    except Exception as e:  # noqa: BLE001
        flash(request, f"Couldn't read that file: {e}")
        return RedirectResponse("/resume", status_code=303)
    if len(text.strip()) < 50:
        flash(request, "Couldn't find text in that file. If it's a scanned PDF, try a DOCX or TXT version.")
        return RedirectResponse("/resume", status_code=303)
    parsed = parse_resume(text)
    with SessionLocal() as s:
        s.add(Resume(user_id=user.id, filename=file.filename or "resume", text=text, parsed=parsed))
        u = s.get(User, user.id)
        u.target_titles = parsed["titles"] or u.target_titles
        u.skills = parsed["skills"] or u.skills
        u.degrees = parsed["degrees"] or u.degrees
        u.years_experience = parsed["years_experience"] or u.years_experience
        if parsed["location"] and not u.location:
            u.location = parsed["location"]
        s.commit()
    flash(request, "Resume parsed. Check the profile below, fix anything it missed, then save.")
    return RedirectResponse("/resume", status_code=303)


@app.post("/profile")
def save_profile(request: Request, csrf: str = Form(""), titles: str = Form(""), skills: str = Form(""),
                 degrees: str = Form(""), years_experience: float = Form(0),
                 user: User = Depends(current_user)):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        u = s.get(User, user.id)
        u.target_titles = _split(titles)[:10]
        u.skills = _split(skills)[:60]
        u.degrees = _split(degrees)[:10]
        u.years_experience = max(0.0, min(60.0, years_experience))
        s.commit()
    flash(request, "Profile saved.")
    return RedirectResponse("/resume", status_code=303)


# ---------- settings ----------

@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user: User = Depends(current_user)):
    return render(request, "settings.html", user, email_ok=email_configured(), ntfy_server=settings.ntfy_server,
                  suggested_topic=f"jobscout-{secrets.token_hex(6)}")


@app.post("/settings")
def save_settings(request: Request, csrf: str = Form(""), location: str = Form(""), radius_miles: int = Form(25),
                  frequency: str = Form("weekly"), similar_scope: str = Form("nationwide"),
                  min_match_score: int = Form(25), notify_email: bool = Form(False),
                  notify_browser: bool = Form(False), ntfy_topic: str = Form(""), webhook_url: str = Form(""),
                  name: str = Form(""), user: User = Depends(current_user)):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        u = s.get(User, user.id)
        u.name = name.strip()[:255]
        u.location = location.strip()[:255]
        u.radius_miles = max(1, min(500, radius_miles))
        u.frequency = frequency if frequency in {"daily", "weekly", "off"} else "weekly"
        u.similar_scope = similar_scope if similar_scope in {"nationwide", "radius"} else "nationwide"
        u.min_match_score = max(0, min(100, min_match_score)) / 100
        u.notify_email = notify_email
        u.notify_browser = notify_browser
        u.ntfy_topic = "".join(c for c in ntfy_topic.strip() if c.isalnum() or c in "-_")[:64]
        wh = webhook_url.strip()
        u.webhook_url = wh if wh.startswith(("https://", "http://")) else ""
        s.commit()
    flash(request, "Settings saved.")
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/test-notification")
def test_notification(request: Request, csrf: str = Form(""), user: User = Depends(current_user)):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        errors = notify(s, s.get(User, user.id), "JobScout test notification",
                        "If you can see this, notifications work.", "/")
    flash(request, "Test sent." if not errors else "Some channels failed: " + "; ".join(errors))
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/password")
def change_password(request: Request, csrf: str = Form(""), current: str = Form(...), new: str = Form(...),
                    user: User = Depends(current_user)):
    check_csrf(request, csrf)
    if not verify_password(current, user.password_hash) or len(new) < 8:
        flash(request, "Current password wrong, or new password under 8 characters.")
    else:
        with SessionLocal() as s:
            s.get(User, user.id).password_hash = hash_password(new)
            s.commit()
        flash(request, "Password changed.")
    return RedirectResponse("/settings", status_code=303)


# ---------- jobs ----------

@app.get("/jobs", response_class=HTMLResponse)
def jobs_page(request: Request, kind: str = "match", new: int = 0, level: str = "", q: str = "",
              sort: str = "score", saved: int = 0, page: int = 1, user: User = Depends(current_user)):
    per_page = 50
    with SessionLocal() as s:
        stmt = select(Job).where(Job.user_id == user.id, Job.hidden.is_(False))
        if kind in {"match", "similar"}:
            stmt = stmt.where(Job.kind == kind)
        if new:
            stmt = stmt.where(Job.is_new.is_(True))
        if saved:
            stmt = stmt.where(Job.saved.is_(True))
        if level:
            stmt = stmt.where(Job.level == level)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(Job.title.ilike(like) | Job.company.ilike(like) | Job.location.ilike(like))
        order = {"score": Job.match_score.desc(), "pay": func.coalesce(Job.salary_max, Job.salary_min, 0).desc(),
                 "date": Job.first_seen_at.desc()}.get(sort, Job.match_score.desc())
        total = s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        jobs = s.scalars(stmt.order_by(order, Job.id.desc()).offset((page - 1) * per_page).limit(per_page)).all()
    return render(request, "jobs.html", user, jobs=jobs, kind=kind, new=new, level=level, q=q, sort=sort,
                  saved=saved, page=page, total=total, pages=max(1, -(-total // per_page)), levels=LEVEL_ORDER)


@app.post("/jobs/{job_id}/{action}")
def job_action(request: Request, job_id: int, action: str, csrf: str = Form(""), back: str = Form("/jobs"),
               user: User = Depends(current_user)):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        job = s.get(Job, job_id)
        if job and job.user_id == user.id:
            if action == "save":
                job.saved = not job.saved
            elif action == "hide":
                job.hidden = True
            elif action == "seen":
                job.is_new = False
            s.commit()
    return RedirectResponse(back if back.startswith("/") and not back.startswith("//") else "/jobs", status_code=303)


@app.post("/jobs/mark-seen")
def mark_all_seen(request: Request, csrf: str = Form(""), user: User = Depends(current_user)):
    check_csrf(request, csrf)
    with SessionLocal() as s:
        for j in s.scalars(select(Job).where(Job.user_id == user.id, Job.is_new.is_(True))):
            j.is_new = False
        s.commit()
    return RedirectResponse("/jobs", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: int, user: User = Depends(current_user)):
    with SessionLocal() as s:
        job = s.get(Job, job_id)
        if not job or job.user_id != user.id:
            return RedirectResponse("/jobs", status_code=303)
        job.is_new = False
        s.commit()
        peers = s.scalars(select(Job).where(Job.user_id == user.id, Job.level == job.level,
                                            Job.kind == "similar")).all()
    return render(request, "job.html", user, job=job, peer=level_summary(peers)[0] if peers else None)


# ---------- compare ----------

@app.get("/compare", response_class=HTMLResponse)
def compare_page(request: Request, scope: str = "similar", min_postings: int = 1, q: str = "",
                 user: User = Depends(current_user)):
    with SessionLocal() as s:
        stmt = select(Job).where(Job.user_id == user.id, Job.hidden.is_(False))
        if scope in {"similar", "match"}:
            stmt = stmt.where(Job.kind == scope)
        if q:
            stmt = stmt.where(Job.title.ilike(f"%{q}%") | Job.query.ilike(f"%{q}%"))
        jobs = s.scalars(stmt).all()
    levels = level_summary(jobs)
    level_cols, companies = company_matrix(jobs, max(1, min_postings))
    return render(request, "compare.html", user, scope=scope, levels=levels, level_cols=level_cols,
                  companies=companies, min_postings=min_postings, q=q, total=len(jobs))


# ---------- notifications ----------

@app.get("/notifications", response_class=HTMLResponse)
def notifications_page(request: Request, user: User = Depends(current_user)):
    with SessionLocal() as s:
        items = s.scalars(select(Notification).where(Notification.user_id == user.id)
                          .order_by(Notification.created_at.desc()).limit(100)).all()
        for n in items:
            n.read = True
            n.delivered_browser = True
        s.commit()
    return render(request, "notifications.html", user, items=items)


@app.get("/api/notifications/pending")
def pending_notifications(user: User = Depends(current_user)):
    """Polled by open browser tabs to show desktop/mobile browser notifications."""
    with SessionLocal() as s:
        items = s.scalars(select(Notification).where(
            Notification.user_id == user.id, Notification.delivered_browser.is_(False))
            .order_by(Notification.created_at)).all()
        out = [{"id": n.id, "title": n.title, "body": n.body, "link": n.link} for n in items]
        for n in items:
            n.delivered_browser = True
        s.commit()
        unread = s.scalar(select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id, Notification.read.is_(False))) or 0
    return {"notifications": out if user.notify_browser else [], "unread": unread,
            "running": is_running(user.id)}


@app.get("/healthz")
def healthz():
    return {"ok": True}
