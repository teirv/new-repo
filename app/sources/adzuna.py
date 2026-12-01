"""Adzuna job search API (free key at https://developer.adzuna.com/).

Supports keyword + location + radius and returns salary data (actual or
Adzuna-estimated) which powers the pay comparisons.
"""
from datetime import datetime

import httpx

from ..config import settings
from .base import JobPosting, JobSource


class AdzunaSource(JobSource):
    name = "adzuna"
    base = "https://api.adzuna.com/v1/api/jobs"

    def search(self, what="", what_or=None, where="", radius_miles=None, max_results=50):
        results: list[JobPosting] = []
        per_page = 50
        pages = max(1, (max_results + per_page - 1) // per_page)
        with httpx.Client(timeout=30) as client:
            for page in range(1, pages + 1):
                params = {
                    "app_id": settings.adzuna_app_id,
                    "app_key": settings.adzuna_app_key,
                    "results_per_page": per_page,
                    "max_days_old": 30,
                    "sort_by": "date",
                    "content-type": "application/json",
                }
                if what:
                    params["what"] = what
                if what_or:
                    params["what_or"] = " ".join(what_or)
                if where:
                    params["where"] = where
                    if radius_miles:
                        params["distance"] = int(round(radius_miles * 1.609))
                resp = client.get(f"{self.base}/{settings.adzuna_country}/search/{page}", params=params)
                resp.raise_for_status()
                data = resp.json().get("results", [])
                for r in data:
                    results.append(self._parse(r))
                if len(data) < per_page:
                    break
        return results[:max_results]

    @staticmethod
    def _parse(r: dict) -> JobPosting:
        posted = None
        if r.get("created"):
            try:
                posted = datetime.fromisoformat(r["created"].replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                pass
        return JobPosting(
            source="adzuna",
            external_id=str(r.get("id")),
            title=r.get("title", "").strip(),
            company=(r.get("company") or {}).get("display_name", "").strip(),
            location=(r.get("location") or {}).get("display_name", ""),
            salary_min=r.get("salary_min"),
            salary_max=r.get("salary_max"),
            salary_estimated=str(r.get("salary_is_predicted", "0")) == "1",
            url=r.get("redirect_url", ""),
            description=r.get("description", ""),
            posted_at=posted,
        )
