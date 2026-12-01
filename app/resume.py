"""Resume text extraction and lightweight parsing (no external services).

Everything parsed here pre-fills the search profile; users can edit it on the
Resume page if the heuristics miss something.
"""
import io
import re
from datetime import date

SKILLS = [
    # Software / data
    "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "C#", "Go", "Golang", "Rust", "Ruby",
    "PHP", "Swift", "Kotlin", "Scala", "R", "MATLAB", "SQL", "NoSQL", "PostgreSQL", "MySQL",
    "MongoDB", "Redis", "Elasticsearch", "Snowflake", "BigQuery", "Spark", "Hadoop", "Kafka",
    "Airflow", "dbt", "Pandas", "NumPy", "TensorFlow", "PyTorch", "scikit-learn",
    "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "Data Analysis",
    "Data Engineering", "Data Science", "Statistics", "ETL", "Tableau", "Power BI", "Looker",
    "Excel", "VBA", "React", "Angular", "Vue", "Node.js", "Next.js", "Django", "Flask",
    "FastAPI", "Spring", ".NET", "ASP.NET", "Rails", "HTML", "CSS", "GraphQL", "REST",
    "Microservices", "AWS", "Azure", "GCP", "Google Cloud", "Docker", "Kubernetes", "Terraform",
    "Ansible", "Jenkins", "CI/CD", "Git", "Linux", "Bash", "PowerShell", "DevOps", "SRE",
    "Networking", "TCP/IP", "Cisco", "Firewalls", "Cybersecurity", "SIEM", "Splunk",
    "Penetration Testing", "Active Directory", "VMware", "ServiceNow", "Salesforce", "SAP",
    "Oracle", "Jira", "Agile", "Scrum", "Kanban", "Unit Testing", "Selenium", "QA",
    "iOS", "Android", "Unity", "Embedded", "FPGA", "Verilog", "PLC", "SCADA",
    # Design / product
    "Figma", "Sketch", "Adobe Photoshop", "Adobe Illustrator", "InDesign", "UX", "UI",
    "User Research", "Wireframing", "Product Management", "Roadmapping", "A/B Testing",
    # Engineering (non-software)
    "AutoCAD", "SolidWorks", "Revit", "CAD", "GD&T", "Six Sigma", "Lean", "Kaizen",
    "Root Cause Analysis", "FMEA", "Quality Assurance", "Quality Control", "ISO 9001",
    "HVAC", "Electrical", "Mechanical Design", "Civil 3D", "Project Management", "PMP",
    # Business / finance
    "Accounting", "GAAP", "Financial Analysis", "Financial Modeling", "Budgeting", "Forecasting",
    "Auditing", "Tax", "QuickBooks", "Accounts Payable", "Accounts Receivable", "Payroll",
    "CPA", "Bookkeeping", "Risk Management", "Compliance", "Procurement", "Supply Chain",
    "Logistics", "Inventory Management", "Operations", "Business Analysis", "CRM", "Marketing",
    "SEO", "SEM", "Google Analytics", "Content Marketing", "Social Media", "Copywriting",
    "Sales", "Account Management", "Business Development", "Customer Service", "Negotiation",
    "Recruiting", "Human Resources", "Onboarding", "HRIS", "Workday", "Training",
    # Healthcare
    "Patient Care", "EMR", "EHR", "Epic", "Cerner", "HIPAA", "BLS", "ACLS", "PALS", "CPR",
    "Phlebotomy", "Medication Administration", "Triage", "ICU", "Medical Coding", "ICD-10",
    "Pharmacy", "Radiology", "Physical Therapy", "RN", "LPN", "CNA",
    # Trades / other
    "Forklift", "OSHA", "Welding", "Carpentry", "Plumbing", "Construction", "Blueprint Reading",
    "Machining", "CNC", "Maintenance", "Troubleshooting", "CDL", "Teaching", "Curriculum Development",
    "Classroom Management", "Public Speaking", "Leadership", "Mentoring", "Technical Writing",
    "Spanish", "Bilingual",
]

TITLE_WORDS = [
    "engineer", "developer", "programmer", "architect", "analyst", "scientist", "manager",
    "director", "administrator", "specialist", "consultant", "coordinator", "designer",
    "technician", "technologist", "accountant", "auditor", "nurse", "therapist", "assistant",
    "associate", "representative", "officer", "supervisor", "lead", "teacher", "instructor",
    "professor", "advisor", "planner", "recruiter", "strategist", "writer", "editor", "producer",
    "mechanic", "electrician", "operator", "clerk", "agent", "pharmacist", "physician",
    "intern", "executive", "president", "owner", "founder", "head of", "controller", "buyer",
    "estimator", "inspector", "machinist", "welder", "paralegal", "attorney", "counselor",
]

SECTION_HEADINGS = {
    "experience": r"(professional |work |relevant |employment )?(experience|history)|employment|work history|career history",
    "education": r"education|academic background|academics|education (and|&) training",
    "skills": r"(technical |core |key )?skills|competencies|technologies|tools",
    "other": r"summary|profile|objective|projects|certifications?|licenses?|awards|publications|volunteer(ing)?|references|interests",
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if name.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    if name.endswith((".txt", ".md", ".rtf")):
        return data.decode("utf-8", errors="ignore")
    raise ValueError("Unsupported file type. Upload a PDF, DOCX or TXT resume.")


def _skill_pattern(skill: str) -> re.Pattern:
    return re.compile(rf"(?<![A-Za-z0-9+#.]){re.escape(skill)}(?![A-Za-z0-9+#])", re.IGNORECASE)


_SKILL_RES = {s: _skill_pattern(s) for s in SKILLS}
# Single letters/very short names are only matched case-sensitively to avoid noise.
_CASE_SENSITIVE = {"C", "R", "Go", "QA", "UI", "UX", "RN", "LPN", "CNA", "Tax", "Lean", "Epic"}


def find_skills(text: str, extra: list[str] | None = None) -> list[str]:
    found = []
    candidates = dict(_SKILL_RES)
    for s in extra or []:
        if s and s not in candidates:
            candidates[s] = _skill_pattern(s)
    for skill, pat in candidates.items():
        if skill in _CASE_SENSITIVE:
            if re.search(rf"(?<![A-Za-z0-9+#.]){re.escape(skill)}(?![A-Za-z0-9+#])", text):
                found.append(skill)
        elif pat.search(text):
            found.append(skill)
    return found


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        stripped = line.strip().strip(":").strip()
        if 0 < len(stripped) <= 40:
            low = stripped.lower()
            for name, pat in SECTION_HEADINGS.items():
                if re.fullmatch(pat, low):
                    current = name
                    sections.setdefault(current, [])
                    break
            else:
                sections.setdefault(current, []).append(line)
                continue
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v) for k, v in sections.items()}


_DATE = r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}/\d{4}|\d{4})"
_RANGE_RE = re.compile(rf"({_DATE})\s*(?:-|–|—|to|until)\s*({_DATE}|present|current|now|today)", re.IGNORECASE)


def _to_month(s: str, today: date) -> int | None:
    s = s.strip().lower()
    if s in {"present", "current", "now", "today"}:
        return today.year * 12 + today.month
    m = re.match(r"([a-z]+)\.?\s+(\d{4})", s)
    if m:
        return int(m.group(2)) * 12 + MONTHS.get(m.group(1)[:3], 1)
    m = re.match(r"(\d{1,2})/(\d{4})", s)
    if m:
        return int(m.group(2)) * 12 + int(m.group(1))
    m = re.match(r"(\d{4})", s)
    if m:
        return int(m.group(1)) * 12 + 1
    return None


def estimate_years(experience_text: str, today: date | None = None) -> float:
    """Total years worked, merging overlapping date ranges."""
    today = today or date.today()
    spans = []
    for a, b in _RANGE_RE.findall(experience_text):
        start, end = _to_month(a, today), _to_month(b, today)
        if start and end and 1950 * 12 < start <= end <= today.year * 12 + 12:
            spans.append((start, end))
    if not spans:
        m = re.search(r"(\d{1,2})\+?\s*years?\s+(?:of\s+)?(?:professional\s+)?experience", experience_text, re.I)
        return float(m.group(1)) if m else 0.0
    spans.sort()
    total, cur_s, cur_e = 0, *spans[0]
    for s, e in spans[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return round(total / 12, 1)


def find_titles(experience_text: str, limit: int = 5) -> list[str]:
    titles: list[str] = []
    word_re = re.compile(r"\b(" + "|".join(TITLE_WORDS) + r")s?\b", re.I)
    for line in experience_text.splitlines():
        line = line.strip(" •-*–\t")
        if not line or len(line) > 100 or not word_re.search(line):
            continue
        # Drop dates and split "Title at Company | City" style lines.
        cleaned = _RANGE_RE.sub("", line)
        parts = re.split(r"\s+(?:at|@)\s+|\s*[|,–—]\s*|\s+-\s+", cleaned)
        for part in parts:
            part = part.strip(" .:;()")
            if word_re.search(part) and 2 <= len(part) <= 60 and len(part.split()) <= 7:
                if part.split()[0].lower() in {"managed", "led", "developed", "worked", "responsible",
                                               "assisted", "supported", "created", "built", "with"}:
                    continue
                if part.lower() not in {t.lower() for t in titles}:
                    titles.append(part)
                break
        if len(titles) >= limit:
            break
    return titles


_DEGREE_PATTERNS = [
    ("Doctorate", r"\b(ph\.?\s?d\.?|doctor of [a-z ]+|doctorate|ed\.?d\.?|m\.?d\.?|j\.?d\.?)\b"),
    ("MBA", r"\bm\.?b\.?a\.?\b"),
    ("Master", r"\b(master'?s?( of| in| degree)?|m\.?s\.?c?\.?|m\.?a\.?|m\.?eng\.?|m\.?ed\.?)\b"),
    ("Bachelor", r"\b(bachelor'?s?( of| in| degree)?|b\.?s\.?c?\.?|b\.?a\.?|b\.?eng\.?|b\.?b\.?a\.?|bsn)\b"),
    ("Associate", r"\b(associate'?s? (degree|of|in)|a\.?a\.?s?\.?|a\.?s\.?)\b"),
    ("High School", r"\b(high school|ged)\b"),
]


def find_degrees(education_text: str) -> list[str]:
    degrees = []
    for line in education_text.splitlines():
        for name, pat in _DEGREE_PATTERNS:
            m = re.search(pat, line, re.I)
            if not m:
                continue
            # Short tokens like "MA"/"AS" must be uppercase-ish to count.
            token = m.group(0)
            if len(token.replace(".", "")) <= 3 and token.replace(".", "").islower():
                continue
            field = ""
            fm = re.search(r"\b(?:in|of)\s+([A-Z][A-Za-z&/ ]{2,50})", line[m.end():])
            if fm:
                field = fm.group(1).strip()
                field = re.split(r"\s{2,}|\s(?:from|at|,)\s|\d", field)[0].strip()
            label = f"{name} in {field}" if field and name not in {"High School"} else name
            if label not in degrees:
                degrees.append(label)
            break
    return degrees


_LOCATION_RE = re.compile(r"\b([A-Z][a-zA-Z.]+(?:[ ][A-Z][a-zA-Z.]+){0,2}),[ ]*([A-Z]{2})\b(?:[ ]+\d{5})?")
_US_STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
                 "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


def find_location(header_text: str) -> str:
    for m in _LOCATION_RE.finditer(header_text):
        if m.group(2) in _US_STATES:
            return f"{m.group(1)}, {m.group(2)}"
    return ""


def parse_resume(text: str) -> dict:
    sections = split_sections(text)
    experience = sections.get("experience") or text
    education = sections.get("education") or text
    header = "\n".join(text.splitlines()[:15])
    return {
        "titles": find_titles(experience),
        "skills": find_skills(text),
        "degrees": find_degrees(education),
        "years_experience": estimate_years(experience if sections.get("experience") else
                                           text.replace(sections.get("education", ""), "")),
        "location": find_location(header),
    }
