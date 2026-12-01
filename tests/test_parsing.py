from datetime import date

from app.levels import extract_years_required, infer_level
from app.matching import score_job
from app.resume import estimate_years, parse_resume

RESUME = """Jordan Sample
Denver, CO 80202 | jordan@example.com

Experience
Senior Data Analyst | Brightwater Bank | Denver, CO
Jan 2021 - Present
- Built Tableau dashboards and ETL pipelines in Python and SQL
Data Analyst at Cedar Health
June 2018 - Dec 2020

Education
Bachelor of Science in Statistics, University of Colorado, 2014 - 2018

Skills
Python, SQL, Tableau, Excel, Power BI
"""


def test_parse_resume():
    p = parse_resume(RESUME)
    assert p["titles"][:2] == ["Senior Data Analyst", "Data Analyst"]
    assert {"Python", "SQL", "Tableau", "Excel", "Power BI"} <= set(p["skills"])
    assert p["degrees"] and p["degrees"][0].startswith("Bachelor")
    assert p["location"] == "Denver, CO"
    assert p["years_experience"] > 5  # education years excluded


def test_estimate_years_merges_overlaps():
    text = "Jan 2020 - Jan 2022\nJan 2021 - Jan 2023"
    assert estimate_years(text, today=date(2024, 1, 1)) == 3.0


def test_levels():
    assert infer_level("Senior Software Engineer") == "Senior"
    assert infer_level("Software Engineer II") == "Mid"
    assert infer_level("Software Engineer I") == "Entry"
    assert infer_level("Junior Developer") == "Entry"
    assert infer_level("Staff Engineer") == "Staff"
    assert infer_level("Engineering Manager") == "Manager"
    assert infer_level("Data Analyst") == "Unspecified"
    assert infer_level("IT Specialist", "GS-12") == "Senior"


def test_years_required():
    assert extract_years_required("Requires 5+ years of experience with SQL") == 5
    assert extract_years_required("3-5 years relevant experience") == 3
    assert extract_years_required("five (5) years of professional experience") == 5
    assert extract_years_required("Team of 10 people") is None


def test_score_prefers_relevant_jobs():
    good, matched = score_job("Data Analyst", "SQL, Python and Tableau. 3 years experience.",
                              ["Data Analyst"], ["SQL", "Python", "Tableau"], 5, 3, ["Bachelor in Statistics"])
    bad, _ = score_job("Registered Nurse", "Patient care, BLS, Epic EMR.",
                       ["Data Analyst"], ["SQL", "Python", "Tableau"], 5, None, [])
    assert good > 0.6 and bad < 0.2
    assert set(matched) == {"SQL", "Python", "Tableau"}
