import re

from fastapi.testclient import TestClient

from app.main import app
from tests.test_parsing import RESUME


def _csrf(client, path):
    html = client.get(path).text
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def test_end_to_end():
    with TestClient(app) as c:
        assert c.get("/", follow_redirects=False).headers["location"] == "/login"
        tok = _csrf(c, "/register")
        r = c.post("/register", data={"email": "me@example.com", "password": "password123", "csrf": tok})
        assert r.status_code == 200 and "Resume" in r.text

        tok = _csrf(c, "/resume")
        r = c.post("/resume", data={"csrf": tok}, files={"file": ("resume.txt", RESUME.encode(), "text/plain")})
        assert "Senior Data Analyst" in r.text

        tok = _csrf(c, "/settings")
        c.post("/settings", data={"csrf": tok, "location": "Denver, CO", "radius_miles": 30,
                                  "frequency": "daily", "min_match_score": 0, "notify_browser": "true"})

        tok = _csrf(c, "/")
        c.post("/run", data={"csrf": tok})  # TestClient runs background tasks synchronously
        dash = c.get("/").text
        assert "demo data" in dash

        pending = c.get("/api/notifications/pending").json()
        assert pending["notifications"] and "new jobs" in pending["notifications"][0]["title"]

        compare = c.get("/compare").text
        assert "By company" in compare and "$" in compare and "No data yet" not in compare
        assert "Data Analyst" in c.get("/jobs?kind=similar").text

        # CSRF is enforced
        assert c.post("/run", data={"csrf": "bad"}, follow_redirects=False).status_code == 303
