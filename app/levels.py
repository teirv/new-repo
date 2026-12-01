"""Infer seniority level and years-of-experience requirements from postings."""
import re

LEVEL_ORDER = ["Intern", "Entry", "Mid", "Senior", "Lead", "Staff", "Principal", "Manager",
               "Director", "Executive", "Unspecified"]

# Order matters: first match wins.
_LEVEL_PATTERNS = [
    ("Intern", r"\b(intern|internship|co-?op|apprentice)\b"),
    ("Executive", r"\b(chief|cto|cfo|ceo|coo|cio|vp|vice president|svp|evp)\b"),
    ("Director", r"\b(director|head of)\b"),
    ("Principal", r"\b(principal|distinguished|fellow)\b|\b(v|5)\s*$"),
    ("Staff", r"\b(staff)\b|\b(iv|4)\s*$"),
    ("Manager", r"\b(manager|mgr|supervisor)\b"),
    ("Lead", r"\b(lead|team lead|tech lead)\b"),
    ("Senior", r"\b(senior|sr\.?|iii|3)\b|\blevel\s*(3|iii)\b"),
    ("Entry", r"\b(junior|jr\.?|entry[- ]level|graduate|new grad|associate|trainee)\b|\b(i|1)\s*$|\blevel\s*(1|i)\b"),
    ("Mid", r"\b(mid[- ]level|intermediate|ii|2)\b|\blevel\s*(2|ii)\b"),
]


def infer_level(title: str, grade: str = "") -> str:
    t = (title or "").lower()
    t = re.sub(r"[()\[\],/|]", " ", t).strip()
    # Federal GS grades map roughly onto career levels.
    m = re.match(r"gs-?(\d+)", (grade or "").lower())
    if m:
        g = int(m.group(1))
        if g <= 7:
            return "Entry"
        if g <= 11:
            return "Mid"
        if g <= 13:
            return "Senior"
        return "Staff"
    for level, pattern in _LEVEL_PATTERNS:
        if re.search(pattern, t):
            return level
    return "Unspecified"


_YEARS_RE = re.compile(
    r"(?<![\d.])(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*\+?\s*)?"
    r"(?:years?|yrs?)(?:'s)?\b[^.\n]{0,60}?\b(?:experience|exp\b)",
    re.IGNORECASE,
)
_WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
              "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15}


def extract_years_required(text: str) -> float | None:
    """Return the minimum years of experience a posting asks for, if stated."""
    if not text:
        return None
    t = text
    for word, num in _WORD_NUMS.items():
        t = re.sub(rf"\b{word}\b(?=\s*(?:\(\d+\)\s*)?\+?\s*(?:years?|yrs?))", str(num), t, flags=re.I)
    t = re.sub(r"\b\w+\s*\((\d{1,2})\)", r"\1", t)  # "five (5) years" -> "5 years"
    found = []
    for m in _YEARS_RE.finditer(t):
        low = int(m.group(1))
        if 0 < low <= 30:
            found.append(low)
    return float(min(found)) if found else None


def level_rank(level: str) -> int:
    try:
        return LEVEL_ORDER.index(level)
    except ValueError:
        return len(LEVEL_ORDER)
