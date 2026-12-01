"""Fake job source for trying the app without API keys (DEMO_MODE=true).

Every posting it returns is labelled as demo data in the UI.
"""
import hashlib
import re
import random

from .base import JobPosting, JobSource

COMPANIES = {"Northwind Labs": 72000, "Bluepeak Systems": 66000, "Cedar Health": 60000,
             "Ironleaf Logistics": 63000, "Brightwater Bank": 78000, "Summit Robotics": 84000,
             "Juniper & Vale": 69000, "Harborline Media": 57000}
LEVELS = [("Junior", 0, 2, 0.70), ("", 2, 4, 0.9), ("Senior", 4, 7, 1.15),
          ("Staff", 7, 10, 1.4), ("Principal", 10, 14, 1.65), ("Lead", 6, 9, 1.3)]


class DemoSource(JobSource):
    name = "demo"

    def search(self, what="", what_or=None, where="", radius_miles=None, max_results=50):
        base_title = what or (what_or[0] if what_or else "Analyst")
        base_title = re.sub(r"(?i)\b(senior|sr\.?|junior|jr\.?|lead|staff|principal|i{1,3})\b", "", base_title)
        base_title = " ".join(base_title.split()) or "Analyst"
        seed = int(hashlib.md5(f"{base_title}|{where}".encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        skills = list(what_or or []) or base_title.split()
        out = []
        for i in range(min(max_results, 24)):
            company = rng.choice(list(COMPANIES))
            prefix, ymin, ymax, mult = rng.choice(LEVELS)
            years = rng.randint(ymin, ymax)
            base = COMPANIES[company]
            sal = base * mult
            title = f"{prefix} {base_title.title()}".strip()
            used = rng.sample(skills, k=min(len(skills), 3)) if skills else []
            desc = (f"{company} is hiring a {title}. Requires {years}+ years of experience. "
                    f"Skills: {', '.join(used)}. Bachelor's degree preferred.")
            out.append(JobPosting(
                source="demo",
                external_id=f"{seed}-{i}",
                title=title,
                company=company,
                location=where or rng.choice(["Austin, TX", "Denver, CO", "Remote", "Chicago, IL"]),
                salary_min=round(sal * 0.9, -3),
                salary_max=round(sal * 1.15, -3),
                url="",
                description=desc,
            ))
        return out
