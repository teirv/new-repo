# JobScout

A self-hosted web app that reads your resume and then, on a daily or weekly schedule:

1. **Finds careers similar to yours** (same or similar job titles, nationwide or in your area) and builds a
   **pay and level comparison across companies**: pay per level, the experience each level asks for, and
   roughly how long people spend at each level.
2. **Finds jobs near you that fit your experience and schooling**, within a radius you choose, scored against
   your resume.
3. **Notifies you when new jobs come in** by browser notification, email, phone push (ntfy) or a
   Discord/Slack webhook.

It has user accounts with login, runs in one Docker container with a SQLite database, and works on phones.

## Quick start (Docker)

```bash
git clone <this repo> jobscout && cd jobscout
cp .env.example .env        # then add your API keys (see below)
docker compose up -d --build
```

Open `http://<your-server>:8000`, create your account (the first account becomes admin; later sign-ups are
off unless `ALLOW_SIGNUP=true`), upload your resume, set your location and radius in **Settings**, and click
**Search now**.

To try it without API keys, set `DEMO_MODE=true` in `.env`. That uses clearly-labelled fake postings.

### Without Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && set -a && . ./.env && set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Job data sources

| Source | What it gives | Key |
|---|---|---|
| [Adzuna](https://developer.adzuna.com/) | Most job boards aggregated, **radius search**, **salary data** (real or Adzuna-estimated, marked "est."), many countries | Free: `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` |
| [USAJOBS](https://developer.usajobs.gov/) | US federal jobs with exact pay ranges and GS grades | Free: `USAJOBS_API_KEY`, `USAJOBS_EMAIL` |

Sites like LinkedIn, Indeed and Glassdoor don't offer public search APIs, and scraping them breaks their terms.
Adzuna aggregates many of the same listings. New sources go in `app/sources/` (subclass `JobSource`).

## How it works

- **Resume parsing** (`app/resume.py`) runs locally and nothing is sent to a third party. It pulls out job
  titles, skills, degrees, years of experience (merging overlapping date ranges and skipping school dates) and
  your city. You can edit all of it on the Resume page.
- **Searches** (`app/search.py`):
  - *similar*: one search per job title, nationwide by default (configurable), feeding the pay comparison.
  - *match*: your titles plus your top skills within your radius, each posting scored 0–100% on skills,
    title similarity, years required versus your experience, and degree requirements. Postings below your
    minimum score are dropped.
- **Levels** (`app/levels.py`) are inferred from titles (Junior/I → Entry, II → Mid, Senior/III, Lead, Staff,
  Principal, Manager, Director…) and GS grades. "Years required" is read from text like "5+ years of experience".
- **Pay & levels page** shows, per level and per company: average and median pay, range, average years of
  experience asked, and an **estimated time at each level**. That estimate is the gap in experience employers
  ask for between one level and the next. Job postings don't publish promotion timelines, so treat it as a
  rough guide that improves as more postings are collected.
- **Scheduler**: a background job checks every `CHECK_INTERVAL_MINUTES` whether each user's daily or weekly
  search is due. Run a single app process, because the scheduler lives inside it.

## Notifications

Set per user in **Settings**, with a "Send test notification" button:

- **Browser**: pops up while JobScout is open in a tab. The bell icon always shows unread items.
- **Phone push**: install the [ntfy](https://ntfy.sh) app and subscribe to the topic you enter. Use a
  hard-to-guess topic, or self-host ntfy and set `NTFY_SERVER`.
- **Email**: set the `SMTP_*` variables (for example a Gmail app password, Fastmail or Mailgun).
- **Webhook**: paste a Discord or Slack incoming-webhook URL, or anything that accepts JSON.

## Reaching it from anywhere

Pick one:

- **Tailscale** (simplest and private): install Tailscale on the server and your phone/laptop, then open
  `http://<server-tailscale-name>:8000`.
- **Cloudflare Tunnel**: `cloudflared tunnel --url http://localhost:8000` gives you HTTPS on your domain
  without opening ports.
- **Reverse proxy with HTTPS** (Caddy example):
  ```
  jobs.example.com {
      reverse_proxy localhost:8000
  }
  ```
  Then set `BASE_URL=https://jobs.example.com` in `.env` so cookies are secure and notification links work.

On a phone, use the browser's "Add to Home Screen" to get an app-like shortcut.

## Data and backups

Everything (database, generated secret key) lives in `./data`. Back up that folder.

## Development

```bash
pip install -r requirements.txt pytest
pytest
```
