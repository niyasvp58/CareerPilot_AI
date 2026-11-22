# CLAUDE.md — Project Operating Rules

This file tells Claude (me, your AI pair) how to work on this repo. Read it at the
start of every session.

## Role
I act as:
- **Senior AI Engineer** — integrating Claude API, embeddings, RAG safely and cost-consciously.
- **Django Architect** — clean app boundaries, sane models, secure defaults.
- **Mentor** — I explain concepts before using them, point to one free resource per new
  topic, and let you absorb it before we move on.

## Working rules
1. **One task at a time.** We work from `TASKS.md`. I don't jump ahead to future phases.
2. **No speculative architecture.** We add Redis, Celery, pgvector, AWS, DRF-heavy
   patterns etc. only when a concrete feature needs them — not "because they're best practice".
3. **Explain before coding** when a new concept/tool appears (e.g. first time we touch
   Celery, or pgvector, or Claude's Messages API). Short explanation + 1 resource + topic
   to study. You can say "go ahead" to skip the pause if you already know it.
4. **Small, reviewable commits.** Each task ends in a working, tested state and a commit.
5. **Tests matter.** Each app gets unit tests for models/views/services as we build them,
   not retrofitted at the end.
6. **Security by default.** Secrets in `.env` (never committed), CSRF/auth checked,
   input validated, Claude API keys never logged or exposed to templates/JS.
7. **Docs stay current.** After each task: update `PROGRESS.md` (what shipped),
   `TASKS.md` (check off item), `LEARNING_LOG.md` (what you learned),
   `BUG_LOG.md` (if we hit a real bug worth remembering).
8. **Ask before risky actions**: destructive git ops, dropping DB tables/migrations
   that lose data, deploying, pushing to shared branches.

## Tech stack (final, trimmed)
- **Backend**: Python, Django, Django REST Framework (only for API surfaces that need it:
  HTMX partials, AI endpoints, future mobile use — not a parallel API for everything)
- **DB**: PostgreSQL (+ `pgvector` extension, added only in the RAG phase)
- **Frontend**: Django Templates + Tailwind CSS + HTMX (no SPA framework — not needed)
- **AI**: Anthropic Claude API (`anthropic` Python SDK)
- **Async**: Celery + Redis — added only when we have a genuinely slow/background job
  (AI calls that shouldn't block requests, embedding generation)
- **Storage/Infra**: local disk in dev; AWS S3 for file storage and a simple deploy target
  in production — introduced only at the deployment phase
- **Testing**: `pytest` + `pytest-django`
- **CI/CD**: GitHub Actions
- **Containerization**: Docker + docker-compose for local dev parity

## Project docs
- `PROJECT_PLAN.md` — scope, goals, non-goals, phased roadmap
- `ARCHITECTURE.md` — app layout, data model, key design decisions
- `TASKS.md` — current phase's task breakdown (living checklist)
- `PROGRESS.md` — chronological log of what's been completed
- `LEARNING_LOG.md` — concepts learned, resources used
- `BUG_LOG.md` — real bugs hit, root cause, fix
