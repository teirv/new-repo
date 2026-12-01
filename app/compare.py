"""Aggregate stored postings into pay and level comparisons."""
from collections import defaultdict
from statistics import mean, median

from .levels import LEVEL_ORDER, level_rank

# Individual-contributor ladder used to estimate time at each level ("Lead" varies too much by company).
CAREER_LEVELS = ["Intern", "Entry", "Mid", "Senior", "Staff", "Principal"]


def _mid(j) -> float | None:
    if j.salary_min and j.salary_max:
        return (j.salary_min + j.salary_max) / 2
    return j.salary_min or j.salary_max


def _stats(jobs) -> dict:
    pays = [p for p in (_mid(j) for j in jobs) if p]
    mins = [j.salary_min for j in jobs if j.salary_min]
    maxs = [j.salary_max for j in jobs if j.salary_max]
    years = [j.years_required for j in jobs if j.years_required is not None]
    return {
        "count": len(jobs),
        "pay_count": len(pays),
        "avg_pay": mean(pays) if pays else None,
        "median_pay": median(pays) if pays else None,
        "min_pay": min(mins) if mins else None,
        "max_pay": max(maxs) if maxs else None,
        "avg_years": mean(years) if years else None,
        "years_count": len(years),
        "estimated_share": (sum(1 for j in jobs if j.salary_estimated) / len(jobs)) if jobs else 0,
    }


def level_summary(jobs) -> list[dict]:
    """Per level: pay, typical years of experience asked, and estimated years to reach the next level."""
    by_level = defaultdict(list)
    for j in jobs:
        by_level[j.level].append(j)
    rows = []
    for lvl in sorted(by_level, key=level_rank):
        rows.append({"level": lvl, **_stats(by_level[lvl])})
    # Time in level ≈ difference in typical experience asked between consecutive career levels.
    ladder = [r for r in rows if r["level"] in CAREER_LEVELS and r["avg_years"] is not None]
    for a, b in zip(ladder, ladder[1:]):
        a["years_in_level"] = max(0.0, b["avg_years"] - a["avg_years"])
    return rows


def company_matrix(jobs, min_postings: int = 1) -> tuple[list[str], list[dict]]:
    """Rows = companies, columns = levels, cells = stats."""
    by_company = defaultdict(lambda: defaultdict(list))
    for j in jobs:
        by_company[j.company][j.level].append(j)
    levels_present = sorted({j.level for j in jobs}, key=level_rank)
    rows = []
    for company, lv in by_company.items():
        all_jobs = [j for js in lv.values() for j in js]
        if len(all_jobs) < min_postings:
            continue
        cells = {lvl: _stats(js) for lvl, js in lv.items()}
        overall = _stats(all_jobs)
        ladder = [(lvl, cells[lvl]["avg_years"]) for lvl in CAREER_LEVELS
                  if lvl in cells and cells[lvl]["avg_years"] is not None]
        progression = {}
        for (l1, y1), (l2, y2) in zip(ladder, ladder[1:]):
            progression[l1] = max(0.0, y2 - y1)
        rows.append({"company": company, "cells": cells, "overall": overall, "progression": progression})
    rows.sort(key=lambda r: (-(r["overall"]["avg_pay"] or 0), r["company"]))
    return levels_present, rows


__all__ = ["level_summary", "company_matrix", "LEVEL_ORDER"]
