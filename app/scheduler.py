import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from .config import settings
from .search import run_due_searches

log = logging.getLogger("jobscout.scheduler")
_scheduler: BackgroundScheduler | None = None


def start():
    global _scheduler
    if not settings.scheduler_enabled or _scheduler:
        return
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(run_due_searches, "interval", minutes=settings.check_interval_minutes,
                       id="due-searches", max_instances=1, coalesce=True,
                       next_run_time=datetime.now() + timedelta(minutes=1))
    _scheduler.start()
    log.info("Scheduler started; checking for due searches every %s min", settings.check_interval_minutes)


def shutdown():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
