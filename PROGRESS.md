# PROGRESS.md

Chronological log of completed work, newest first.

## 2026-11-22 — Phase 0 complete
- Installed `pytest` + `pytest-django`, added `pytest.ini`
- Wrote 2 passing tests covering the home page and the HTMX ping fragment
- Fixed a real Postgres permission bug (test DB creation needs `CREATEDB`) — logged in
  `BUG_LOG.md`
- Finalized `requirements/base.txt`, `dev.txt`, `prod.txt`
- All Phase 0 exit criteria met: styled Tailwind+HTMX page works live, `pytest` passes,
  repo committed locally (not pushed yet)

## 2026-11-22 — Phase 0: Tailwind + HTMX wired in
- `npm` project with Tailwind v4 CLI (`npm run build:css`) and `htmx.org` vendored to
  `static/js/htmx.min.js` (no CDN dependency at runtime)
- `templates/base.html` + `core` app home page with a working HTMX button that fetches
  a server-rendered fragment — verified via `curl` against the running dev server
  (home page 200, `/ping/` fragment 200, both static assets served 200)

## 2026-11-22 — Phase 0: Django project & settings scaffolded
- Created `config` project + 9 apps under `apps/` (accounts, jobs, applications, cv,
  ai_core, analysis, interview_prep, analytics, core) — no models yet
- Split settings into `base.py`/`dev.py`/`prod.py`, wired to `django-environ` + `.env`
- Connected to PostgreSQL (`career_platform` DB); `manage.py migrate` runs clean
- Installed: Django 5.1, django-environ, psycopg (only what Task 0.3–0.5 needed)

## 2026-11-22 — Phase 0 kicked off
- Defined project scope and explicit non-goals (`PROJECT_PLAN.md`)
- Designed app layout and target data model (`ARCHITECTURE.md`)
- Set operating rules for how we work together (`CLAUDE.md`)
- Broke Phase 0 into tasks (`TASKS.md`)
- Initialized git repo
