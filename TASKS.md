# TASKS.md — Current Phase

> We only detail the *current* phase here. Finished phases move their summary to
> `PROGRESS.md`; this file resets to the next phase's task list when a phase completes.

## Phase 0 — Foundations & Planning

Goal: a correctly structured, empty-but-working Django project, with tooling and docs in
place, before any feature code is written.

- [x] 0.1 Define scope, architecture, roadmap (`PROJECT_PLAN.md`, `ARCHITECTURE.md`) — done
- [x] 0.2 Confirm local toolchain (Python 3.13, PostgreSQL 16 running, Node 22, venv
      created, `career_platform` DB created) — **learning checkpoint: Python virtual
      environments** (see `LEARNING_LOG.md`)
- [x] 0.3 Create Django project (`config` project) + apps skeleton (`accounts`, `jobs`,
      `applications`, `cv`, `ai_core`, `analysis`, `interview_prep`, `analytics`, `core`)
      with no models yet — **learning checkpoint: Django project vs. app** (see `LEARNING_LOG.md`)
- [x] 0.4 Settings split (`base.py`/`dev.py`/`prod.py`) + `django-environ` for `.env`
      handling — **learning checkpoint: 12-factor config / environment variables** (see `LEARNING_LOG.md`)
- [x] 0.5 Connect PostgreSQL locally, confirm `manage.py migrate` runs clean
- [x] 0.6 Base template + Tailwind CSS + HTMX wired in (home page with an HTMX button
      that swaps in a server-rendered fragment) — **learning checkpoint: Tailwind build
      step, HTMX core idea** (see `LEARNING_LOG.md`)
- [x] 0.7 `requirements/base.txt` + `dev.txt` + `prod.txt`, `.gitignore`, `.env.example`,
      commits made (local only — not pushed, per instruction)
- [x] 0.8 `pytest` + `pytest-django` installed, two passing tests (home page, HTMX
      fragment), confirmed via `pytest -q` — **learning checkpoint: why tests from day 1**
      (see `LEARNING_LOG.md`; also see `BUG_LOG.md` for the CREATEDB permission fix)
- [x] 0.9 Remaining docs scaffolded (`PROGRESS.md`, `LEARNING_LOG.md`, `BUG_LOG.md`)

**Phase 0 exit criteria: ALL MET**
- `python manage.py runserver` shows a styled page using Tailwind+HTMX ✅ (verified live)
- `pytest` passes (2/2) ✅
- repo committed locally ✅ (not pushed — waiting for explicit go-ahead)
- all Phase 0 docs exist ✅

---

## Phase 1 — Auth & User Profiles (not started — detailed when we begin)
Goal: custom `User` model (email-based), registration/login/logout, a `Profile` model
(full name, target role, location, bio, links). Will be broken into tasks when we start.

Next phase after this: **Phase 1 — Auth & User Profiles** (not detailed yet — we break it
down when we get there).
