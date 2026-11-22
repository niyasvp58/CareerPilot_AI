# PROGRESS.md

Chronological log of completed work, newest first.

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
