# ARCHITECTURE.md

## 1. Project layout (Django "apps" convention)
One Django project (`config/`), multiple small apps — each app owns one domain concept.
This is the standard Django pattern: a "project" is the glue (settings/urls/wsgi), an
"app" is a reusable chunk of functionality.

```
career_platform/
├── config/                 # project settings, root urls, celery.py (later)
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   └── prod.py
│   ├── urls.py
│   └── wsgi.py / asgi.py
├── apps/
│   ├── accounts/           # custom User model, profile, auth views
│   ├── jobs/                # Job model (tracked postings)
│   ├── applications/        # Application model (pipeline/status over a Job)
│   ├── cv/                   # CV model, file upload, versions, text extraction
│   ├── ai_core/              # Claude API client wrapper, AI call logging/monitoring,
│   │                          shared prompt templates — used by other apps, not a
│   │                          user-facing feature itself
│   ├── analysis/              # CV analysis + job matching features (uses ai_core)
│   ├── interview_prep/         # interview prep feature (uses ai_core)
│   ├── rag/                    # document upload + embeddings + pgvector search (Phase 8)
│   ├── analytics/               # dashboards/aggregation queries
│   └── core/                      # shared utils, base templates, mixins
├── templates/                     # base.html, shared partials
├── static/                        # tailwind input/output, htmx vendor file
├── manage.py
├── requirements/
│   ├── base.txt
│   ├── dev.txt
│   └── prod.txt
├── docker-compose.yml   (Phase 12)
├── Dockerfile           (Phase 12)
└── .github/workflows/   (Phase 13)
```

**Why this split?** Each app is small and testable in isolation. `ai_core` isolates all
Claude API plumbing (auth, retries, logging, cost tracking) so `analysis` and
`interview_prep` just call a clean service function — they don't know or care how the
Claude call is made. That's the Django/clean-architecture idea of "thin views, services
do the work, apps stay decoupled."

## 2. Core data model (grows per phase — this is the target shape, not built all at once)

```
User (accounts.User, custom AUTH_USER_MODEL)
 └── Profile (1:1)  — full_name, target_role, location, bio, links

CV (cv.CV)
 ├── user FK
 ├── file (upload)
 ├── extracted_text
 ├── is_active (bool)
 └── created_at

Job (jobs.Job)
 ├── user FK
 ├── title, company, location, url, description, source
 └── created_at

Application (applications.Application)
 ├── job FK (1:1 or 1:many depending on re-applies — start 1:1)
 ├── status (choices: SAVED, APPLIED, PHONE_SCREEN, INTERVIEW, OFFER, REJECTED, WITHDRAWN)
 ├── applied_at, updated_at
 └── ApplicationStatusHistory (FK to Application) — one row per status change, for timeline

AIInteraction (ai_core.AIInteraction)      — logs every Claude API call
 ├── user FK
 ├── feature (choices: CV_ANALYSIS, JOB_MATCH, INTERVIEW_PREP, RAG_QUERY)
 ├── prompt_tokens, completion_tokens, cost_estimate
 ├── status (success/error), error_message
 └── created_at

CVAnalysis (analysis.CVAnalysis)
 ├── cv FK, ai_interaction FK
 └── result (JSON: strengths, gaps, ats_issues, suggestions)

JobMatch (analysis.JobMatch)
 ├── cv FK, job FK, ai_interaction FK
 └── score, matched_keywords, missing_keywords, summary

InterviewPrep (interview_prep.InterviewPrep)
 ├── job FK, cv FK, ai_interaction FK
 └── questions (JSON: [{question, suggested_answer}])

Document (rag.Document)  — Phase 8
 ├── user FK, file, extracted_text
 └── chunks → DocumentChunk(embedding: vector, text, document FK)
```

## 3. Key design decisions
- **Custom User model from day 1** (`apps.accounts.User`), even though we start with
  just email+password. Swapping `AUTH_USER_MODEL` after the first migration is painful
  in Django — so we set this up correctly before any other app depends on `User`.
- **Service layer for AI calls.** Views never call the Claude SDK directly. They call
  a function in `ai_core/services.py` (e.g. `analyze_cv(cv) -> CVAnalysis`), which
  handles the API call, logs an `AIInteraction`, and returns a typed result. This makes
  the AI calls testable (mock the service) and keeps cost/monitoring centralized.
- **HTMX over a JS framework.** Most interactions (status change, adding a job, polling
  AI job completion) are small server-rendered partial swaps. No API/JSON contract needed
  for the UI itself — DRF is reserved for places an API genuinely helps (e.g. a future
  endpoint, or returning JSON for an async AI job's polling).
- **Celery introduced only when a Claude call needs to not block the request** — likely
  Phase 5 (CV analysis) if calls are slow, or deferred until it's actually a problem.
  Until then, Phase 5 can start fully synchronous for simplicity, and we add Celery when
  we feel the pain — this is a deliberate "introduce complexity only when it earns its
  place" decision, not an oversight.
- **pgvector only in Phase 8.** Earlier phases use plain Postgres columns.
- **AI monitoring is architecture, not an afterthought.** Every AI feature app depends on
  `ai_core` logging so Phase 10 (admin/monitoring tools) has real data to show.

## 4. Security notes we'll keep enforcing
- `SECRET_KEY`, `CLAUDE_API_KEY`, DB creds — always from environment (`.env`, never
  committed; `.env.example` committed instead)
- File uploads (CVs) validated by type/size; served via signed/controlled access, not a
  public static path
- Claude API responses are treated as untrusted text when rendered back into templates
  (escape by default — Django templates already do this unless we use `|safe`)
- Rate-limit AI-triggering endpoints per user to control cost/abuse (added when we build
  those views)
