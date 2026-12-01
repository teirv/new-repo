from ..config import settings
from .adzuna import AdzunaSource
from .base import JobPosting, JobSource
from .demo import DemoSource
from .usajobs import USAJobsSource


def enabled_sources() -> list[JobSource]:
    """Return the job sources that have credentials configured."""
    sources: list[JobSource] = []
    if settings.adzuna_app_id and settings.adzuna_app_key:
        sources.append(AdzunaSource())
    if settings.usajobs_api_key and settings.usajobs_email:
        sources.append(USAJobsSource())
    if settings.demo_mode:
        sources.append(DemoSource())
    return sources
