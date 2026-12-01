"""USAJOBS API (free key at https://developer.usajobs.gov/). US federal jobs."""
from datetime import datetime

import httpx

from ..config import settings
from .base import JobPosting, JobSource, annualize


class USAJobsSource(JobSource):
    name = "usajobs"
    url = "https://data.usajobs.gov/api/search"

    def search(self, what="", what_or=None, where="", radius_miles=None, max_results=50):
        keyword = what or " ".join(what_or or [])
        params = {"ResultsPerPage": min(max_results, 500), "DatePosted": 30}
        if keyword:
            params["Keyword"] = keyword
        if where:
            params["LocationName"] = where
            if radius_miles:
                params["Radius"] = radius_miles
        headers = {
            "Host": "data.usajobs.gov",
            "User-Agent": settings.usajobs_email,
            "Authorization-Key": settings.usajobs_api_key,
        }
        with httpx.Client(timeout=30) as client:
            resp = client.get(self.url, params=params, headers=headers)
            resp.raise_for_status()
            items = resp.json().get("SearchResult", {}).get("SearchResultItems", [])
        return [self._parse(i.get("MatchedObjectDescriptor", {})) for i in items][:max_results]

    @staticmethod
    def _parse(d: dict) -> JobPosting:
        pay = (d.get("PositionRemuneration") or [{}])[0]
        interval = pay.get("RateIntervalCode", "PA")
        posted = None
        if d.get("PublicationStartDate"):
            try:
                posted = datetime.fromisoformat(d["PublicationStartDate"][:19])
            except ValueError:
                pass
        details = (d.get("UserArea") or {}).get("Details") or {}
        desc = " ".join(filter(None, [details.get("JobSummary", ""), d.get("QualificationSummary", "")]))
        grade = ""
        grades = d.get("JobGrade") or []
        if grades and details.get("LowGrade"):
            grade = f"{grades[0].get('Code', '')}-{details.get('LowGrade')}"
        return JobPosting(
            source="usajobs",
            external_id=str(d.get("PositionID") or d.get("PositionURI")),
            title=d.get("PositionTitle", "").strip(),
            company=d.get("OrganizationName", "").strip(),
            location=d.get("PositionLocationDisplay", ""),
            salary_min=annualize(_num(pay.get("MinimumRange")), interval),
            salary_max=annualize(_num(pay.get("MaximumRange")), interval),
            url=d.get("PositionURI", ""),
            description=desc,
            posted_at=posted,
            extra={"grade": grade},
        )


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
