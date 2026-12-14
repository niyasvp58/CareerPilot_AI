# CareerPilot AI

An AI-assisted job application tracker built with Django and the Claude API. Track
job applications through a pipeline, upload CVs with automatic text extraction, and
get an AI-generated comparison of how well a CV matches a specific job description —
with every result saved so you never pay for the same analysis twice.

This project was built as a learning/portfolio project, with a deliberate focus on
clean Django architecture, tested ownership/security boundaries, and a service-layer
design that keeps external API integration isolated and swappable.

## Features (implemented)

- **Authentication** — email + password registration (with 6-digit email OTP
  verification before the account can log in), login, logout, a full email-based
  password reset flow, and "Continue with Google" OAuth login (custom
  email-based `User` model, no `username` field)
- **Application tracking** — CRUD for job applications (company, title, description,
  date, status), with an HTMX-powered status dropdown that updates instantly with no
  page reload
- **Dashboard** — live counts by status (Saved/Applied/Interview/Offer/Rejected) and
  the 5 most recent applications, computed with a single grouped database query
- **CV management** — upload multiple PDF CVs per account, with server-side
  validation (file size limit, actual PDF content check, not just the file
  extension) and automatic text extraction
- **AI CV-vs-Job analysis** — compares a CV's extracted text against a specific
  application's job description via the Claude API, returning a match score,
  strengths, missing skills, relevant experience, and improvement suggestions as a
  saved, revisitable result
- **AI interaction logging** — every Claude API call (success or failure) is logged
  with token usage, for cost visibility and debugging
- **Mock AI mode** — the entire AI analysis feature works end-to-end with zero API
  key and zero cost, for development, testing, and demos (see below)

## Features (not implemented — explicitly out of scope for this MVP)

- Interview preparation AI feature (`interview_prep` app scaffolded, not built)
- Document-based RAG / Q&A over uploaded documents (`rag` app, not built)
- Advanced analytics beyond the dashboard (`analytics` app, not built)
- Notifications, admin AI-monitoring UI, Celery/Redis background jobs, Docker,
  CI/CD, cloud deployment

These were deliberately scoped out to keep this a focused, working MVP rather than a
half-built version of everything. See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the
original full roadmap these were drawn from.

## Technology stack

| Layer | Choice |
|---|---|
| Backend | Python, Django 5.1 |
| Database | PostgreSQL |
| Frontend | Django Templates, Tailwind CSS v4, HTMX |
| AI | Anthropic Claude API (`anthropic` SDK), with a built-in mock mode |
| PDF handling | `pypdf` for text extraction |
| Testing | `pytest` + `pytest-django` |
| Config | `django-environ` (`.env`-based settings) |

Deliberately **not** used (yet): Django REST Framework, Celery/Redis, pgvector,
Docker, AWS. These are all genuinely useful additions, but none of them were needed
to build what's actually implemented — see "Architecture decisions" below.

## Screenshots

| Dashboard | CV manager |
|---|---|
| ![Dashboard with applications and stats](docs/screenshots/dashboard.jpg) | ![CV manager with uploaded CVs](docs/screenshots/cv-manager.jpg) |

| Run AI analysis | Analysis history |
|---|---|
| ![Run analysis form](docs/screenshots/run-analysis.jpg) | ![List of past analyses with match scores](docs/screenshots/analysis-list.jpg) |

## Architecture overview

One Django project (`config/`) split into small, single-purpose apps:

```
apps/
├── accounts/      # custom email-based User model, registration/login/logout
├── applications/  # Application model (CRUD + dashboard) - Job and Application
│                    were deliberately merged into one model for this MVP
├── cv/            # CV upload, PDF validation, text extraction
├── ai_core/       # Claude API client (mock + real), AIInteraction logging -
│                    isolated here so no other app imports the anthropic SDK directly
├── analysis/      # CV-vs-job comparison feature, built on top of ai_core
├── core/          # shared base template, landing page
├── jobs/          # scaffolded, unused (merged into applications for this MVP)
├── analytics/     # scaffolded, unused (dashboard lives in applications instead)
├── interview_prep/# scaffolded, unused (future feature)
└── rag/           # not created (future feature - document Q&A)
```

**Why this split:** each app owns one concern and can be tested in isolation. The
most important boundary is `ai_core` — it is the *only* app that imports the
`anthropic` SDK or reads `CLAUDE_API_KEY`. Every other app (like `analysis`) calls a
plain function (`call_claude_and_log`) and has no idea whether it's talking to a
mock or the real API. This is what makes swapping mock → real a one-setting change
with zero code changes elsewhere.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design rationale.

## Database relationships

```mermaid
erDiagram
    USER ||--o{ APPLICATION : owns
    USER ||--o{ CV : owns
    USER ||--o{ AIINTERACTION : triggers
    USER ||--o{ CVANALYSIS : owns
    CV ||--o{ CVANALYSIS : "analyzed in"
    APPLICATION ||--o{ CVANALYSIS : "analyzed against"
    AIINTERACTION ||--|| CVANALYSIS : "produced"

    USER {
        int id PK
        string email UK
        string password
        bool is_staff
        bool is_active
    }
    APPLICATION {
        int id PK
        int user_id FK
        string company
        string job_title
        text job_description
        date application_date
        string status
        datetime created_at
        datetime updated_at
    }
    CV {
        int id PK
        int user_id FK
        string file
        string original_filename
        int file_size
        text extracted_text
        string extraction_status
        datetime uploaded_at
    }
    AIINTERACTION {
        int id PK
        int user_id FK
        string feature
        string status
        int prompt_tokens
        int completion_tokens
        text error_message
        datetime created_at
    }
    CVANALYSIS {
        int id PK
        int user_id FK
        int cv_id FK
        int application_id FK
        int ai_interaction_id FK
        int match_score
        json strengths
        json missing_skills
        json relevant_experience
        json suggestions
        datetime created_at
    }
```

`CVAnalysis` has a database-level `UniqueConstraint` on `(user, cv, application)` —
only one analysis can exist per CV/job pair per user. Requesting an analysis that
already exists returns the saved result instantly with no new API call; this is also
what prevents duplicate rows/API calls if two requests for the same pair happen at
the same time (see `BUG_LOG.md`-style note in `PROGRESS.md`'s Task 10 entry).

## Data flow: running a CV analysis

1. User uploads a PDF CV → `pypdf` extracts its text, stored on the `CV` row
2. User has (or creates) an `Application` with a job description filled in
3. User picks that CV + that application on the "Run analysis" page
4. The view re-verifies both belong to `request.user` (never trusts the submitted
   IDs, even though the form's own dropdowns are already scoped to the user)
5. The service checks for an existing `CVAnalysis` for this exact pair — if found,
   it's returned immediately, no API call
6. Otherwise: a prompt is built from the CV text + job description, sent to Claude
   (or the mock) via `ai_core`, which logs an `AIInteraction` regardless of outcome
7. The JSON reply is parsed and validated (right shape, right types, score in
   range) before anything is saved — a malformed reply raises an error instead of
   corrupting data
8. A new `CVAnalysis` row is saved, linked to the CV, the application, and the
   `AIInteraction` that produced it
9. The result page renders the saved `CVAnalysis` — revisiting it later just reads
   this same row, no new AI call

## Getting started

### Prerequisites
- Python 3.11+
- PostgreSQL 14+
- Node.js 18+ (for the Tailwind CSS build)

### 1. Clone and set up PostgreSQL

```bash
psql -U postgres
```
```sql
CREATE USER career_platform_user WITH PASSWORD 'your_password';
CREATE DATABASE career_platform OWNER career_platform_user;
ALTER USER career_platform_user CREATEDB;  -- needed so pytest can create a test DB
```

### 2. Python environment

```bash
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements/dev.txt
```

### 3. Environment variables

Copy `.env.example` to `.env` and fill in real values:

```bash
cp .env.example .env
```

| Variable | Purpose | Default / example |
|---|---|---|
| `SECRET_KEY` | Django's cryptographic signing key | any long random string |
| `DEBUG` | Django debug mode | `True` for local dev, `False` in production |
| `ALLOWED_HOSTS` | comma-separated allowed hostnames | `localhost,127.0.0.1` |
| `DATABASE_URL` | PostgreSQL connection string | `postgres://USER:PASSWORD@localhost:5432/career_platform` |
| `AI_MOCK_MODE` | use the built-in mock instead of calling Claude | `True` (recommended until you have a key) |
| `CLAUDE_API_KEY` | your Anthropic API key | leave unset while `AI_MOCK_MODE=True` |
| `CLAUDE_MODEL` | which Claude model to call | `claude-sonnet-4-5` |
| `EMAIL_BACKEND` | how password-reset emails are sent | unset = printed to console (dev); `apps.accounts.email_backends.SendGridAPIEmailBackend` for real emails |
| `SENDGRID_API_KEY` | SendGrid API key, sent as a bearer token to SendGrid's HTTPS API (not an SMTP password - SMTP isn't used) | leave unset while using the console backend |
| `DEFAULT_FROM_EMAIL` | "From" address on password-reset/OTP emails | `no-reply@careerpilot.example` |
| `GOOGLE_OAUTH_CLIENT_ID` | Google OAuth 2.0 client ID | leave unset to disable Google login |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google OAuth 2.0 client secret | leave unset to disable Google login |

**Never commit `.env`** — it's gitignored. Only `.env.example` (placeholders only)
is committed.

### 4. Database and static assets

```bash
python manage.py migrate
npm install
npm run build:css
```

### 5. Run it

```bash
python manage.py runserver
```
Visit `http://127.0.0.1:8000/`.

### Running tests

```bash
pytest
```
Runs the full suite (87 tests at the time of writing) against a disposable test
database that pytest-django creates and destroys automatically. `manage.py check`
is also worth running after any change:
```bash
python manage.py check
```

## Using mock AI mode vs. the real Claude API

By default (`AI_MOCK_MODE=True`), every AI feature works with **no API key and no
cost** — the mock client recognizes prompts that ask for structured JSON and echoes
back a realistic example, so the full upload → analyze → save → revisit flow is
genuinely clickable end-to-end.

To use the real Claude API:
1. Get an API key from [console.anthropic.com](https://console.anthropic.com) (this
   is a **separate product and billing** from a claude.ai chat subscription — a
   Claude Pro/Max subscription does not include API access)
2. In `.env`, set `CLAUDE_API_KEY=<your key>` and `AI_MOCK_MODE=False`
3. No code changes needed — `apps/ai_core/client.py` reads these settings directly

**Note on testing status:** the real API code path (`ClaudeClient._real_request`)
has been exercised with mocked `anthropic.Anthropic` calls at the unit-test level
(simulating timeouts, API errors, and malformed responses) — it has **not** been
tested against the live Claude API with a real key, since this project was built
and verified entirely in mock mode. Treat the real-API path as implemented and
unit-tested, not yet integration-tested against the live service.

**Gemini as an alternative provider:** `apps.ai_core` also implements a Gemini
client (`apps/ai_core/gemini_client.py`), dispatched the same way as Claude.
Claude is the active provider by default (`AI_PROVIDER=claude`, including in
`render.yaml`) — to switch, set `GEMINI_API_KEY`, `AI_MOCK_MODE=False`, and
`AI_PROVIDER=gemini`. No code changes are needed either way.

## Authentication setup: email OTP and Google OAuth

**Email OTP (registration verification)** — works out of the box in dev/tests: a
6-digit code is printed to the console (same `EMAIL_BACKEND` setting as password
reset, see above) instead of being emailed for real. No extra setup needed unless
you want real emails in production (see the password-reset SendGrid instructions
above — the same email settings cover both features).

**Google OAuth ("Continue with Google")** — requires a real Google Cloud project,
even for local development, since Google needs to know your redirect URL in advance:
1. Go to [Google Cloud Console](https://console.cloud.google.com) → create a project
   (or use an existing one) → **APIs & Services → Credentials**
2. Create an **OAuth 2.0 Client ID**, application type **Web application**
3. Under **Authorized redirect URIs**, add:
   - `http://127.0.0.1:8000/accounts/google/login/callback/` (local dev)
   - `https://<your-render-url>/accounts/google/login/callback/` (production)
4. Copy the generated **Client ID** and **Client Secret** into `.env`:
   ```
   GOOGLE_OAUTH_CLIENT_ID=your-client-id
   GOOGLE_OAUTH_CLIENT_SECRET=your-client-secret
   ```
5. No code changes needed — `config/settings/base.py` reads these directly. The
   "Continue with Google" button is visible on login/register even without these
   set; clicking it will just fail until real credentials are added.

**Account linking behavior** (`apps/accounts/adapters.py`): if someone logs in with
Google using an email that already has a password-based account, that Google
identity is linked to the *existing* account — never a second, duplicate user.
Only an email Google itself marks as verified is trusted for this; an unverified
Google email is rejected outright, redirected back to login with an error message.

## Deployment (Render)

This repo includes `render.yaml` — a blueprint Render reads automatically to
provision both the web service and a free PostgreSQL database with the right
settings already filled in.

1. Push this repo to GitHub (already done if you're reading this on GitHub).
2. On [render.com](https://render.com), create an account, then **New → Blueprint**
   and point it at this repository. Render reads `render.yaml` and proposes both
   services (web + database) together.
3. Review the proposed env vars, then deploy. `SECRET_KEY` is auto-generated by
   Render; `DATABASE_URL` is wired automatically from the database it creates.
4. Once deployed, go to the web service's **Environment** tab and update
   `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` to match the actual `*.onrender.com`
   URL Render assigned you (it may differ slightly from the name in `render.yaml`
   if that name was already taken).
5. (Optional, later) To use the real Claude API instead of mock mode: add
   `CLAUDE_API_KEY` in the Environment tab and set `AI_MOCK_MODE=False`, then
   redeploy. Never commit a real key to `render.yaml` or anywhere in the repo.

**Known limitation of Render's free tier:** local disk (including uploaded CVs
under `media/`) is **not persistent** — it's wiped on every redeploy or restart.
The database rows for a CV (filename, upload date, extraction status, and the
already-extracted text used for AI analysis) are unaffected, since they live in
Postgres, not on disk — only the original PDF file itself, and the ability to
re-download it, is at risk. This is an accepted trade-off for
a portfolio deployment, not a bug; a Render Persistent Disk is the planned fix
once the project moves to a paid Render plan (see "Future improvements" below).
The free web service also sleeps after 15 minutes of inactivity (the next
request wakes it, with a short delay), and the free database expires after 90
days.

## Current limitations

- AI calls are fully synchronous — a slow Claude response blocks the request. No
  Celery/Redis background processing yet (deliberately deferred per
  `ARCHITECTURE.md`'s "add complexity only when it earns its place" rule — no real
  pain point has forced this yet).
- No email verification on registration (password reset via email is implemented
  - see "Features (implemented)" above).
- No rate limiting on the AI analysis endpoint (a user could trigger many distinct
  CV/application pairs in quick succession; the uniqueness constraint only prevents
  *duplicate* analyses of the *same* pair, not high-frequency *different* ones).
- No automated deployment, Docker setup, or CI pipeline yet.
- Dashboard statistics and analysis results are English-only, no i18n.
- File storage is local disk (`MEDIA_ROOT`), ephemeral on Render's free tier
  (see "Known limitation" above). A Render Persistent Disk is the planned fix
  once the project upgrades to a paid plan; object storage (S3 etc.) is not
  currently planned, since a disk is sufficient at this scale.

## Future improvements

- Interview preparation AI feature, built on the same `ai_core` foundation
- Document-based RAG (upload supporting docs, ask questions grounded in them) —
  would introduce `pgvector` for embedding similarity search
- Background job queue (Celery + Redis) once AI response times become a real UX
  problem, or to support batch/async analysis
- Dockerized local dev + CI/CD (GitHub Actions) + a real deployment target
- Rate limiting and cost caps on AI endpoints
- Admin-facing AI usage/cost monitoring dashboard built on the existing
  `AIInteraction` log data
