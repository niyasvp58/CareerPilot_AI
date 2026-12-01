# ARCHITECTURE.md

> **Note:** this document was written during initial planning (Phase 0) for the full
> 14-phase roadmap. The project scope was later narrowed to a 20–25 hour MVP (see
> `TASKS.md`'s "MVP Scope" section and `PROJECT_PLAN.md`'s update note). Section 1
> below reflects what is **actually implemented today**; Section 5 preserves the
> original full-roadmap architecture as a reference for future phases.

## 1. Project layout (as implemented)

```
career_platform/
├── config/
│   ├── settings/
│   │   ├── base.py      # shared settings, incl. CLAUDE_API_KEY/AI_MOCK_MODE
│   │   ├── dev.py
│   │   └── prod.py
│   ├── urls.py
│   └── wsgi.py / asgi.py
├── apps/
│   ├── accounts/        # custom email-based User model, auth views
│   ├── applications/    # Application model (CRUD + dashboard)
│   ├── cv/               # CV model, upload, PDF validation, text extraction
│   ├── ai_core/           # ClaudeClient (mock + real), AIInteraction logging
│   ├── analysis/           # CV-vs-job comparison feature, built on ai_core
│   ├── core/                # base template, landing page
│   ├── jobs/                  # scaffolded, unused (merged into applications)
│   ├── analytics/               # scaffolded, unused (dashboard lives in applications)
│   └── interview_prep/            # scaffolded, unused (future feature)
├── templates/
├── static/
├── conftest.py            # pytest fixture: isolates test file uploads to tmp_path
├── manage.py
└── requirements/
    ├── base.txt
    ├── dev.txt
    └── prod.txt
```

`apps/rag/` was never created — it remains a future-phase idea only (see Section 5).

**Why this split?** Each app owns one concern and is tested in isolation. The single
most important boundary: **only `ai_core` imports the `anthropic` SDK or reads
`CLAUDE_API_KEY`**. Every other app calls `apps.ai_core.services.call_claude_and_log()`
and has no idea whether it's talking to the mock or the real API — this is what
makes "mock mode" a single settings flag (`AI_MOCK_MODE`) rather than scattered
if/else branches across the codebase.

## 2. Data model (as implemented)

```
User (accounts.User, custom AUTH_USER_MODEL)
 ├── email (unique, USERNAME_FIELD) — no username field at all
 └── (standard AbstractUser fields: password, is_staff, is_active, ...)

Application (applications.Application)        — Job + Application merged into one
 ├── user FK (CASCADE)
 ├── company, job_title, job_description, application_date
 ├── status (TextChoices: SAVED/APPLIED/INTERVIEW/OFFER/REJECTED)
 └── created_at, updated_at

CV (cv.CV)
 ├── user FK (CASCADE)
 ├── file (FileField, UUID-based storage path - never the original filename)
 ├── original_filename, file_size
 ├── extracted_text, extraction_status (SUCCESS/EMPTY/ENCRYPTED/ERROR)
 └── uploaded_at

AIInteraction (ai_core.AIInteraction)          — logs every Claude API call attempt
 ├── user FK (CASCADE)
 ├── feature (TextChoices: CV_ANALYSIS/JOB_MATCH/INTERVIEW_PREP — only CV_ANALYSIS
 │   is used by any implemented feature today)
 ├── status (SUCCESS/ERROR), prompt_tokens, completion_tokens, error_message
 └── created_at

CVAnalysis (analysis.CVAnalysis)
 ├── user FK, cv FK, application FK, ai_interaction FK (all CASCADE)
 ├── UniqueConstraint(user, cv, application) — one analysis per CV/job pair per user
 ├── match_score (0-100)
 ├── strengths, missing_skills, relevant_experience, suggestions (JSONField lists)
 └── created_at
```

See the Mermaid ER diagram in `README.md` for the same relationships visually.

## 3. Key design decisions (as implemented)

- **Custom User model from day 1** (`apps.accounts.User`, email as `USERNAME_FIELD`,
  no `username` field) — set up before any other app's migrations, since swapping
  `AUTH_USER_MODEL` after the fact requires a database reset.
- **Service layer for AI calls.** `apps/ai_core/client.py` (`ClaudeClient`) and
  `apps/ai_core/services.py` (`call_claude_and_log`) are the only code that knows
  how to talk to Claude. `apps/analysis/services.py` calls `call_claude_and_log` and
  never imports `anthropic` or `ClaudeClient` directly.
- **Mock mode via one setting, not scattered branches.** `AI_MOCK_MODE` (default
  `True`) is read once inside `ClaudeClient`. The mock recognizes an `"Example
  shape: {...}"` convention in any prompt and echoes it back — any future
  JSON-requesting feature gets a working mock for free, without `ai_core` needing
  to know anything about that feature.
- **Ownership checked at the view, not trusted from the form.** Every single-object
  view (`application_detail`, `cv_download`, `analysis_detail`, etc.) uses
  `get_object_or_404(Model, pk=pk, user=request.user)`. Forms that offer a
  CV/Application dropdown scope their querysets to the user too, but that's
  defense-in-depth, not the actual security boundary — verified directly with
  tests that submit another user's ID.
- **HTMX over a JS framework** for the one place it's genuinely useful so far
  (the application status dropdown) — no SPA, no separate JSON API surface for the
  UI itself.
- **Database-level uniqueness, not just an application-level check, for
  `CVAnalysis`.** A `.filter().first()` check followed by `.create()` is a
  classic time-of-check-time-of-use race; the actual guarantee against duplicate
  analyses (and duplicate Claude API calls) is the `UniqueConstraint`, with
  `IntegrityError` handled gracefully in the service (see `PROGRESS.md`'s Task 10
  entry).
- **Celery/Redis, pgvector, DRF, Docker, AWS — none of these are used.** Every one
  of them is a reasonable future addition but none was required to build what's
  actually implemented; adding them speculatively was deliberately avoided.

## 4. Security notes (as implemented and verified)

- `SECRET_KEY`, `CLAUDE_API_KEY`, DB credentials — read from `.env` via
  `django-environ`, never hard-coded, never committed (`.env.example` holds only
  placeholders).
- `CLAUDE_API_KEY` confirmed absent from every template; no context processor
  exposes raw settings to templates.
- CVs are validated by actual file content (the `%PDF-` magic bytes), not just the
  `.pdf` extension or the browser's claimed content-type — both are spoofable and
  only the extension check alone would not catch a renamed non-PDF file.
- Stored CV filenames are UUID-based, never derived from the user-supplied original
  filename; `MEDIA_URL` is configured but never wired into `urls.py`, so there is no
  public, guessable path to any uploaded file — the only access point is the
  ownership-checked `cv_download` view.
- Every POST form includes `{% csrf_token %}`; the one HTMX POST (status update)
  sends the CSRF token via an explicit header since it bypasses a normal form submit.
- All destructive actions (delete, status change) require POST; GET only renders a
  confirmation page.

## 5. Original full-roadmap architecture (reference for future phases, not yet built)

The sections below describe the original Phase 0 vision for the complete 14-phase
roadmap. They are preserved for when/if those phases are picked up again, but do
**not** describe the current MVP.

### Full future app layout
```
├── apps/
│   ├── rag/          # document upload + embeddings + pgvector search
│   ├── analytics/     # richer dashboards/aggregation beyond the current one
│   └── interview_prep/# AI-generated interview questions + model answers
```

### Future data model additions
```
Profile (accounts.Profile, 1:1 with User)
 └── full_name, target_role, location, bio, links

ApplicationStatusHistory (FK to Application)
 └── one row per status change, for a timeline view

JobMatch (analysis.JobMatch)
 └── cv FK, job FK, ai_interaction FK, score, matched/missing keywords, summary

InterviewPrep (interview_prep.InterviewPrep)
 └── job FK, cv FK, ai_interaction FK, questions (JSON: [{question, suggested_answer}])

Document (rag.Document) + DocumentChunk(embedding: vector, text, document FK)
```

### Future technology additions
- **Celery + Redis** — once a Claude call genuinely needs to not block a request
  (e.g. batch analysis, or response times become a real UX problem)
- **pgvector** — only when the RAG feature is actually built
- **AWS S3** — durable file storage once deploying to production
- **Docker + GitHub Actions** — dev/prod parity and automated testing on push
