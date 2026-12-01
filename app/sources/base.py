from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class JobPosting:
    source: str
    external_id: str
    title: str
    company: str = ""
    location: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_estimated: bool = False
    url: str = ""
    description: str = ""
    posted_at: datetime | None = None
    extra: dict = field(default_factory=dict)


class JobSource:
    name = "base"

    def search(self, what: str = "", what_or: list[str] | None = None, where: str = "",
               radius_miles: int | None = None, max_results: int = 50) -> list[JobPosting]:
        raise NotImplementedError


def annualize(amount: float | None, interval: str) -> float | None:
    """Convert a pay amount to a yearly figure."""
    if amount is None:
        return None
    interval = (interval or "").upper()
    factor = {"PH": 2080, "HOUR": 2080, "PD": 260, "DAY": 260, "PW": 52, "WEEK": 52,
              "BW": 26, "PM": 12, "MONTH": 12}.get(interval, 1)
    return round(float(amount) * factor, 2)
