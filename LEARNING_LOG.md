# LEARNING_LOG.md

Concepts learned, in order, with the resource used. One entry per learning checkpoint.

## Python virtual environments
- What: an isolated folder (`venv/`) containing its own Python interpreter and its own
  installed packages, separate from system Python.
- Why: lets this project pin exact Django/DRF/anthropic versions without clashing with
  other projects or the system's Python tools.
- Resource: https://docs.python.org/3/library/venv.html ("venv — Creation of virtual
  environments")
- Studied on: 2026-11-22

## Django project vs. app
- What: the "project" (`config/`) holds settings/URLs/WSGI — one per site. An "app"
  (`apps/<name>/`) is a self-contained module for one domain concern, plugged into
  `INSTALLED_APPS`.
- Why: lets `ai_core` (Claude API plumbing) stay fully decoupled from `jobs`/`cv`/etc.,
  matching the app boundaries in `ARCHITECTURE.md`.
- Resource: https://docs.djangoproject.com/en/5.1/intro/tutorial01/ ("Writing your first
  Django app, part 1")
- Studied on: 2026-11-22

## 12-factor config / environment variables
- What: config that differs per environment (SECRET_KEY, DEBUG, DATABASE_URL) lives in
  environment variables, loaded from a gitignored `.env` locally via `django-environ`.
- Why: same code runs in dev/CI/prod by swapping env vars; secrets never enter git history.
- Resource: https://django-environ.readthedocs.io/en/latest/ ("Getting started")
- Studied on: 2026-11-22

## Tailwind CSS (build step)
- What: utility classes in HTML, compiled by a CLI (`tailwindcss`) into one CSS file
  (`static/css/output.css`) scanned from your templates — no CSS written by hand.
- Why: fast, consistent styling without maintaining a separate stylesheet per component.
- Resource: https://tailwindcss.com/docs/styling-with-utility-classes
- Studied on: 2026-11-22

## HTMX
- What: HTML attributes (`hx-get`, `hx-target`, `hx-swap`) that trigger AJAX requests and
  swap in server-rendered HTML fragments, no custom JS or JSON API required.
- Why: matches our "Django renders everything" architecture — AI job status updates,
  CV analysis progress, etc. can all be partial-page swaps instead of a SPA.
- Resource: https://htmx.org/docs/ (Introduction + Examples)
- Studied on: 2026-11-22

## Why tests from day 1 (pytest-django)
- What: `pytest-django` gives plain `def test_...():` functions access to Django's test
  database and client, via fixtures like `client` and the `@pytest.mark.django_db` marker.
- Why: catching regressions early is cheap; catching them 10 phases later is expensive.
  It also forces real infrastructure (a working test DB) to exist from the start.
- Resource: https://pytest-django.readthedocs.io/en/latest/tutorial.html
- Studied on: 2026-11-22

<!-- Example entry format:
## Topic
- What:
- Why:
- Resource:
- Studied on:
-->
