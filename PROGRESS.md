# PROGRESS.md

Chronological log of completed work, newest first.

## 2026-12-07 — Task 14 follow-up: security review fixes (email normalization + safe failure)
- **Root cause confirmed directly** (not assumed): Django's `normalize_email()` only
  lowercases the domain part of an email, never the local part - tested live,
  `User.objects.normalize_email('Foo@EXAMPLE.COM')` returns `'Foo@example.com'`, local
  part untouched. Combined with Postgres's case-sensitive default unique index, this
  meant `CaseTest@example.com` and `casetest@example.com` could both be registered as
  separate `User` rows - reproduced directly before fixing (2 rows created)
- `apps/accounts/models.py`: `User.save()` now lowercases `self.email` unconditionally
  before every save - chosen over only fixing `UserManager.create_user` because the
  registration view's actual code path (`form.save(commit=False)` + `user.save()`)
  bypasses the manager entirely; `save()` is the one place every creation path
  (manager, form, admin, future code) funnels through. `UserManager.create_user` also
  explicitly normalizes for clarity, even though `save()` would catch it regardless
- `apps/accounts/forms.py`: `RegistrationForm.clean_email()` normalizes the submitted
  address and explicitly checks `User.objects.filter(email__iexact=...).exists()`
  before save - needed because Django's default ModelForm uniqueness check does an
  exact-match query and would NOT have caught a same-email-different-case duplicate on
  its own, leaving it to surface as a raw, un-user-friendly `IntegrityError` instead
- `apps/accounts/adapters.py`:
  - `pre_social_login` now catches `User.MultipleObjectsReturned` from the
    `email__iexact` lookup - never guesses which account to link; logs the conflict
    internally (`logger.error`, no secrets/internal details) and shows the user a
    generic "account conflict, contact support" message
  - New `save_user` override handles the registration-race case: if two simultaneous
    first-time Google logins for the same brand-new email both pass
    `pre_social_login`'s "nothing exists yet" check, the second one's `user.save()`
    hits the email uniqueness constraint - caught, wrapped in `transaction.atomic()`
    (needed: without it, the follow-up lookup query fails against Postgres's broken-
    transaction state after a caught `IntegrityError`, confirmed by a real test
    failure before adding this), and links to the winning request's user instead of
    crashing or duplicating. If *that* lookup is itself ambiguous (the race and a
    legacy case-duplicate colliding), fails safely the same way as above
- **Inspected the actual dev database for existing case-insensitive duplicates**
  (read-only query, `Lower('email')` grouped with `Count`): **none found**. This
  check is safe to re-run anytime against any database (including the one that would
  eventually be used in production) without modifying anything - documented in case
  it's needed later
- 9 new tests: model/manager normalize correctly, registration via the view bypasses
  the manager but still normalizes (proving the real fix point), a mixed-case
  duplicate registration gets a clean form error, existing accounts/passwords
  unaffected, `pre_social_login` and `save_user` both fail safely (not guess, not
  crash, not leak internals) on ambiguous accounts and on the registration race -
  full suite 127/127 passing, `manage.py check` clean, no migration needed (no schema
  change, pure Python behavior)
- Live-verified again end-to-end: registered with a mixed-case email → confirmed
  stored lowercase → logged out → password reset still generates a real link
  correctly
- **Not committed, pushed, or deployed** - held per explicit instruction

## 2026-12-07 — Task 14 Part 2: Google OAuth via django-allauth
- Installed `django-allauth` + `requests`, wired only its `sites`/`socialaccount`/
  Google-provider pieces - never `allauth.urls` (which would have collided with our
  own `/accounts/login/`, `/accounts/register/`, etc.)
- Google provider urls mounted at `/accounts/google/...` (own prefix, no collision);
  also had to include `allauth.socialaccount.urls` (mounted separately at
  `/accounts/social/`) purely for 2 named URLs its own error-handling code calls
  `reverse()` on internally - found this by reading allauth's source, not by luck
- `apps/accounts/adapters.py::CustomSocialAccountAdapter.pre_social_login`: the one
  place all account-linking decisions are made -
  (1) rejects any Google email not marked verified by Google itself,
  (2) if an existing user has that email, links the Google identity to it instead
  of creating a duplicate (`sociallogin.connect`), and activates it if it was still
  pending OTP verification (Google's own verified email is treated as equally
  strong proof of ownership),
  (3) if no existing user, does nothing and lets allauth's normal new-user flow
  proceed (already gives Google-only accounts an unusable password automatically)
- "Continue with Google" button added to login/register templates (plain `<a>` to
  the `google_login` URL name - no new JS, no React)
- Found and fixed 2 real bugs during testing (not just added tests around them):
  1. `auth_login()` in the OTP-verify view started raising `ValueError` once a
     second `AUTHENTICATION_BACKENDS` entry was configured - needed an explicit
     `backend=` argument since this is always a normal password-account login,
     never a social one
  2. Google's real "user cancelled" callback (`?error=access_denied`) maps to a
     code path that calls `reverse("socialaccount_login_cancelled")` - a URL name
     that didn't exist yet in our urlconf and would have raised `NoReverseMatch`
     (crashed) on a genuine cancellation. Fixed by including allauth's socialaccount
     urls (just the 4 generic error/signup/connections paths, not wired to
     anything we actually use for signup/connections)
- 9 new tests, all exercising `CustomSocialAccountAdapter.pre_social_login`
  directly (unverified email rejected, no candidate email rejected, brand-new
  Google user not blocked, existing active user linked not duplicated, existing
  inactive user activated on link, already-linked account left alone) plus
  template/URL wiring checks - no real Google credentials needed to run any of
  them. A "full pipeline through allauth's complete_social_login()" test was
  attempted but dropped: it required reproducing allauth's internal multi-stage
  login controller state, which needs a real HTTP response cycle, not a bare
  request object - decided this would be testing allauth's own framework
  internals rather than our code, and the adapter-level tests already directly
  cover every security decision we actually wrote
- `.env.example` and `README.md` updated (Google Cloud Console setup steps,
  redirect URI requirement, account-linking behavior explained)
- Full suite: 118/118 passing (109 before this + 9 new), `manage.py check` clean,
  no missing migrations
- **Not committed, pushed, or deployed** - held per explicit instruction

## 2026-12-07 — Task 14 Part 1: Email OTP verification
- `EmailOTP` model (`apps/accounts/models.py`): hashed codes (never plaintext),
  5-minute expiry, max 5 verification attempts (locks out further tries, even the
  correct code, once exceeded), max 5 resends with a 60-second cooldown between
  them, invalidates any previous unused OTP when a new one is issued - all
  enforced in the model/service layer directly, no new dependency
- Registration now creates the `User` with `is_active=False` and emails an OTP
  instead of logging the user straight in; login works again only after OTP
  verification sets `is_active=True` - reuses Django's own `is_active` check
  rather than inventing a separate "email_verified" flag, so unverified accounts
  are blocked by Django's existing login machinery itself, not a new permission
  check that could be bypassed
- New verify/resend views guarded by a session key set only at registration time
  - there is no URL parameter carrying a user id, so the verify page can't be
    reached by guessing a URL
- 17 new tests (model behavior, service behavior, full view flow) + 1 existing
  test updated (registration no longer auto-logs-in) - full suite 109/109 passing
- Live-verified the entire flow with real `curl` requests: registered a real
  account → read the real generated OTP email (console backend) → wrong code
  correctly rejected → correct code activated the account and logged it in →
  confirmed an unverified account genuinely cannot log in even with the right
  password

## 2026-12-03 — Task 13: Password reset via email
- Also fixed: `apps/core/views.py::home` no longer renders the old Phase 0 demo
  page - redirects anonymous visitors to login and authenticated users straight
  to the dashboard (2 tests updated, 1 removed demo-content assertion)
- Chose SendGrid (user's preference) for production email; `EMAIL_BACKEND`
  defaults to Django's console backend so dev/tests never need a real SendGrid
  account - identical philosophy to `AI_MOCK_MODE`
- `config/settings/base.py`: `EMAIL_BACKEND`/`EMAIL_HOST`/`EMAIL_PORT`/
  `EMAIL_HOST_USER` (SendGrid's required literal `"apikey"`)/`EMAIL_HOST_PASSWORD`
  (from `SENDGRID_API_KEY`)/`DEFAULT_FROM_EMAIL`
- `apps/accounts/urls.py`: wired Django's built-in password-reset view chain with
  our own Tailwind-styled templates (`password_reset.html`, `_done.html`,
  `_confirm.html`, `_complete.html`, plus the email's subject/body templates)
- Added "Forgot your password?" link to the login page
- 6 new tests: reset email sent for an existing user, response identical whether
  or not the email exists (no account enumeration - Django's own built-in
  behavior, verified not just assumed), valid token lets you set a new password,
  invalid token is rejected and the password stays unchanged - full suite 93/93
  passing
- Live-verified the entire flow with real `curl` requests: requested a reset →
  read the real generated email (console backend) → followed its actual link →
  set a new password → logged in with it successfully
- `.env.example` and `README.md` updated (new env vars documented, password reset
  moved from "limitations" to "implemented")

## 2026-12-01 — Deployment prep (Render)
- Discussed platform choice with the user: Render chosen over Fly.io/Railway for
  free-tier outbound internet access (needed for the Claude API) and beginner-
  friendly Django docs; PythonAnywhere ruled out (its free tier's outbound allowlist
  doesn't include Anthropic's API). Ephemeral media storage on Render's free tier
  was explicitly flagged and accepted (not silently assumed) before building anything
- `config/settings/prod.py`: added `STATIC_ROOT`, `CSRF_TRUSTED_ORIGINS` (from env,
  no default - a wrong default is worse than a required explicit setting), WhiteNoise
  middleware inserted right after `SecurityMiddleware`, `STORAGES["staticfiles"]` set
  to WhiteNoise's compressed manifest storage, `SECURE_PROXY_SSL_HEADER` (Render
  terminates TLS at a proxy) + secure cookie flags
- Installed and pinned `gunicorn`/`whitenoise` in `requirements/prod.txt`
- Found and fixed a real bug while testing `collectstatic` against prod settings
  (not assumed to work): `STATICFILES_DIRS` pointed at the whole `static/` tree,
  sweeping up `static/src/input.css` (Tailwind's raw build input, containing
  `@import "tailwindcss"`) into collectstatic, which WhiteNoise's CSS
  post-processor misread as a broken file reference and crashed on. Fixed by
  switching to prefixed-tuple `STATICFILES_DIRS` entries pointing only at
  `static/css` and `static/js` - verified this preserves every existing
  `{% static 'css/...' %}`/`{% static 'js/...' %}` template reference (dev server
  re-tested, still 200 on both assets) and makes `collectstatic` succeed
- Verified via web search (Render staff confirmation, not assumed) that Render's
  native Python runtime includes Node.js - added `node -v && npm -v` as the first
  build command step regardless, so a missing Node would fail fast and clearly
  rather than deep in an `npm: not found` error
- `render.yaml` blueprint: free web service + free Postgres, build command (install
  deps, npm build, collectstatic, migrate), start command (`gunicorn`), env vars
  wired including `DATABASE_URL` auto-linked from the database resource;
  `CLAUDE_API_KEY` deliberately left unset with a comment, never auto-generated
  or guessed
- `README.md`: added a "Deployment (Render)" section with an exact step-by-step
  runbook, plus honest notes on the free tier's ephemeral storage, sleep-on-idle,
  and 90-day database expiry
- Full suite re-confirmed after every settings change: 87/87 passing,
  `manage.py check` clean
- **Not done in this session, by necessity**: creating the actual Render account
  and clicking deploy - that requires the user's own account and cannot be done
  from this session. This task prepared the codebase; the user performs the
  account-level steps using the README runbook

## 2026-12-01 — MVP Task 11: Final polish & documentation
- Wrote `README.md`: overview, implemented vs. not-implemented features (explicit,
  honest split), tech stack with what was deliberately *not* used and why,
  architecture overview, Mermaid ER diagram, CV-analysis data flow walkthrough,
  full setup instructions (Postgres, venv, `.env`, npm/Tailwind, migrate, tests),
  mock-vs-real Claude API instructions (including the Claude Pro-subscription-is-not-
  an-API-key clarification), and an honest limitations/future-improvements section
- Restructured `ARCHITECTURE.md`: Section 1 now describes the actual MVP as built
  (real app list, real data model, real security notes with what's been verified);
  the original Phase 0 full-roadmap architecture moved to Section 5, clearly labeled
  "reference for future phases, not yet built" rather than deleted
- Added a status note to the top of `PROJECT_PLAN.md` pointing to `TASKS.md`'s MVP
  scope as the current source of truth, without rewriting the original plan
- Fixed a real, previously-unnoticed issue: the test suite had been writing real PDF
  files to the actual `media/` directory on every run (file writes aren't rolled
  back like DB transactions), leaving ~90 orphaned files accumulated across all
  prior tasks' test runs. Added `conftest.py` with an autouse fixture pointing
  `MEDIA_ROOT` at pytest's `tmp_path` during tests, confirmed it stops new pollution
  (file count unchanged after a full test run), then cleaned up the existing clutter
- Verified: `.env` excluded from git, `.env.example` contains only placeholder
  values, `.gitignore` already covered everything needed (no changes required),
  `requirements/base.txt`/`dev.txt`/`prod.txt` match what's actually installed
  (`pip freeze` diffed against pinned versions), `makemigrations --check` clean,
  every documented setup command actually runs as written (verified directly, not
  assumed)
- Full suite re-confirmed: 87/87 passing, `manage.py check` clean
- Did **not** claim real Claude API testing in any doc — explicitly noted that the
  real API path is implemented and unit-tested (via SDK-level mocking) but not
  integration-tested against the live Claude service, since no real API key has
  been used in this project

## 2026-12-01 — MVP Task 10: Security & code review
- Reviewed every view/model/service/form across accounts, applications, cv, ai_core,
  analysis, plus all 8 POST forms in templates and the full URL config
- Confirmed correct, no changes needed: ownership checks (`get_object_or_404(...,
  user=request.user)`) consistent on every single-object view across all 4 apps;
  every POST form has `{% csrf_token %}`; all destructive actions (delete,
  status-update) require POST; CV upload/download/storage still correct per Task 5;
  `CLAUDE_API_KEY` confirmed absent from every template
- Found and fixed: race condition in `apps/analysis/services.py::get_or_create_analysis`
  - two near-simultaneous requests for the same (user, cv, application) could both
  pass the "already exists?" check and create duplicate analyses + duplicate Claude
  API calls. Added `UniqueConstraint(user, cv, application)` on `CVAnalysis` (new
  migration, confirmed present in the live PostgreSQL schema via `\d
  analysis_cvanalysis`) and wrapped the create in `try/except IntegrityError`,
  returning the winning row on a race instead of erroring or duplicating
- Found and fixed: `isinstance(match_score, int)` passed for `True`/`False` (bool is
  an int subclass in Python) - a malformed `{"match_score": true}` would have slipped
  through validation. Added an explicit `isinstance(score, bool)` rejection
- 3 new tests: constraint enforced at the DB level (direct IntegrityError), the race
  path recovers by returning the existing row rather than crashing or duplicating,
  boolean match_score rejected - full suite 87/87 passing, `manage.py check` clean
- No deployment-level hardening (SECURE_* settings etc.) proposed here - that's
  explicitly Phase 14 (Deployment) scope per PROJECT_PLAN.md, not this task

## 2026-11-29 — MVP Task 8/9: CV vs Job AI Analysis
- `apps/analysis/models.py`: `CVAnalysis` (user/cv/application/ai_interaction FKs,
  match_score + 4 JSONField lists for strengths/missing_skills/relevant_experience/
  suggestions)
- `apps/analysis/services.py`: `get_or_create_analysis()` - returns an existing
  analysis for the same (cv, application, user) instead of calling Claude again;
  `_build_prompt()` asks for a single JSON object with an explicit schema;
  `_parse_and_validate()` rejects non-JSON, non-dict, missing fields, wrong types,
  and out-of-range scores before anything is saved
  `apps/analysis/forms.py`: `RunAnalysisForm` scopes CV/application dropdowns to the
  user (UX only); `apps/analysis/views.py` re-verifies ownership of both objects via
  `get_object_or_404(..., user=request.user)` regardless - the actual security
  boundary, tested directly with a crafted cross-user POST
- Refined `apps/ai_core/services.py::call_claude_and_log` to return
  `(response, interaction)` instead of just `response`, so callers needing to link
  back to the logged AIInteraction (like CVAnalysis) can - updated Task 7's own tests
  to match
- Extended `apps/ai_core/client.py`'s mock to recognize an `"Example shape: {...}"`
  convention in any prompt and echo it back, so this (and any future) structured-JSON
  feature works end-to-end in default `AI_MOCK_MODE=True` with no real key
- Views/templates: run (form), detail (score + 4 result sections), list (past
  analyses) - all under `/analysis/`, added to nav
- 15 new tests: successful mocked analysis saved correctly, retrieval after saving,
  revisiting doesn't call the API again (AIInteraction count unchanged), missing CV
  text/job description raise before any API call, ClaudeAPIError -> AnalysisError
  (logged), malformed JSON/missing field/out-of-range score all rejected, views
  require login and block another user's CV/application/analysis - full suite 84/84
  passing
- Live-verified against the running dev server: real CV upload + real application
  with a job description -> ran analysis via real POST -> 72% match score and result
  lists rendered on the real page -> CVAnalysis correctly linked to an AIInteraction
  with real token counts -> resubmitting the same pair reused the saved result (no
  new AIInteraction) -> a second real user got 404 on that analysis

## 2026-11-29 — MVP Task 7: Claude API client + AI interaction logging
- `apps/ai_core/models.py`: `AIInteraction` (user FK, feature/status TextChoices,
  prompt_tokens/completion_tokens, error_message, created_at) - logs every AI call
  attempt, success or failure
- `apps/ai_core/client.py`: `ClaudeClient.send_prompt()` - mock path (default,
  deterministic, no network) and real path (`anthropic` SDK), both returning the same
  `ClaudeResponse` shape; SDK exceptions caught and converted to
  `ClaudeTimeoutError`/`ClaudeAPIError`/`ClaudeInvalidResponseError`
- `apps/ai_core/services.py`: `call_claude_and_log()` - the one function future
  features (CV analysis, job match, interview prep) will call; logs an
  `AIInteraction` on both success and failure paths, re-raises after logging an error
- `config/settings/base.py`: `CLAUDE_API_KEY` (from `.env`, default empty),
  `CLAUDE_MODEL`, `AI_MOCK_MODE` (default `True`); `.env.example` updated
- Installed `anthropic` SDK (real-path dependency, not exercised without a real key)
- 11 new tests: mocked response has content + positive token counts, real-path
  timeout/API-error/malformed-response/missing-key all handled via SDK-level mocking
  (`unittest.mock.patch("anthropic.Anthropic")` + `override_settings`), successful and
  failed calls both correctly logged to `AIInteraction` with right status/tokens,
  interactions ordered newest-first and scoped per user — full suite 69/69 passing
- Confirmed: `CLAUDE_API_KEY` never appears in any template, no context processor
  exposes settings to templates

## 2026-11-29 — MVP Task 5/6: CV upload, validation, PDF text extraction
- `apps/cv/models.py`: `CV` model (`user` FK, `file` via `cv_upload_path` - UUID-based
  filename, never the original; `original_filename`, `file_size`, `extracted_text`,
  `extraction_status` TextChoices: SUCCESS/EMPTY/ENCRYPTED/ERROR)
- `apps/cv/forms.py`: `CVUploadForm` - rejects files over 5MB and anything whose first
  5 bytes aren't `%PDF-` (checked directly, not inferred from extension/content-type)
- `apps/cv/services.py`: `extract_text_from_pdf()` using `pypdf` - isolated from views,
  never raises, always returns a status even for encrypted/corrupt input
- `apps/cv/views.py`: list/upload/download/delete, all ownership-scoped; delete is
  GET-confirms/POST-deletes like Task 2's applications
- `config/settings/base.py`: `MEDIA_ROOT`/`MEDIA_URL` added, but `MEDIA_URL`
  deliberately never wired into `urls.py` - no public, guessable file path exists;
  `cv_download` is the only way to read a file, and it's ownership-checked
- Built an in-memory PDF generator (`pypdf.PdfWriter`) for tests - no binary fixture
  files committed to the repo
- 16 new tests: valid PDF extraction, blank/encrypted/corrupt PDFs all handled
  gracefully (no exceptions), non-PDF content rejected despite `.pdf` extension,
  oversized file rejected, multiple CVs per user, list/download/delete all 404 for
  another user's CV, delete requires POST — full suite 58/58 passing
- Live-verified against the running dev server: real multipart PDF upload → text
  extracted correctly → stored filename is a random UUID, not the original → download
  returns the real file with the original name in `Content-Disposition` → a second
  real user gets 404 trying to download it

## 2026-11-29 — MVP Task 4: Dashboard & statistics
- `apps/applications/views.py`: `dashboard` view — one grouped-aggregation query
  (`values("status").annotate(count=Count("id"))`) for all 6 stats instead of 5
  separate `.count()` calls; 5 most recent applications via a simple slice (relies on
  `Meta.ordering`)
- `apps/applications/urls.py`: new `dashboard/` route, kept `/applications/` (list)
  unchanged from Task 2
- `templates/applications/dashboard.html`: stat tiles (Tailwind grid, no chart
  library) + recent-applications list reusing the Task 2 `_status_badge.html` partial
- `config/settings/base.py`: `LOGIN_REDIRECT_URL` → `applications:dashboard`;
  `apps/accounts/views.py`: register success + `EmailLoginView.get_success_url()` →
  dashboard too
- Updated 4 existing accounts tests whose hardcoded `/applications/` redirect
  assertions were now `/applications/dashboard/` — confirmed via a full test run these
  were the *only* tests affected by the redirect change
- 9 new tests (login required, empty state, per-status counts correct, 5-most-recent
  ordering, cross-user isolation) — full suite 42/42 passing
- Live-verified against the running dev server: login → empty dashboard → created 4
  real applications across different statuses via real POSTs → dashboard immediately
  reflected correct counts and recent list, newest-first → a second real user's
  dashboard stayed empty/isolated

## 2026-11-29 — MVP Task 3: Registration, login, logout
- `apps/accounts/forms.py`: `RegistrationForm` (subclasses `UserCreationForm`, targets
  our custom `User`, field = `email`); `EmailLoginForm` (subclasses `AuthenticationForm`,
  relabels the field "Email" for UX — underlying field name stays `username`)
- `apps/accounts/views.py`: `register` (redirects authenticated users away, auto-logs-in
  on success); `EmailLoginView` (Django's `LoginView`, `redirect_authenticated_user=True`,
  success URL → `applications:list`)
- `apps/accounts/urls.py`: register/login/logout, logout uses Django's built-in
  `LogoutView` directly (POST-only — confirmed live, GET returns 405)
- `config/settings/base.py`: `LOGIN_URL`, `LOGIN_REDIRECT_URL`, `LOGOUT_REDIRECT_URL`
- `templates/accounts/register.html`, `login.html`; `base.html` nav shows
  email + logout (POST form) when authenticated, login/register links otherwise
- 14 new tests (registration success/validation, login success/failure, logout
  POST-only + session termination, protected pages redirect anonymous users) — full
  suite 37/37 passing
- Live-verified against the running dev server: register → auto-login → dashboard →
  GET logout blocked (405) → POST logout → protected page redirects to
  `/accounts/login/?next=...` → fresh login succeeds

## 2026-11-27 — MVP Task 2: Application CRUD + HTMX
- `apps/applications/forms.py`: `ApplicationForm` (ModelForm, `user` field excluded —
  can't be spoofed via POST)
- `apps/applications/views.py`: `application_list/create/detail/update/delete/
  status_update`, every lookup scoped with `get_object_or_404(Application, pk=pk,
  user=request.user)`; delete only acts on POST
- `apps/applications/urls.py` + wired into `config/urls.py` under `/applications/`
- Templates: `list.html`, `form.html`, `detail.html`, `confirm_delete.html`,
  `_status_badge.html` (HTMX fragment, `hx-post` + `hx-headers` CSRF token)
- Rebuilt Tailwind CSS for new template classes
- 12 new tests (ownership enforcement, spoofed-field rejection, GET-vs-POST delete,
  HTMX status update, invalid status rejected) — full suite 23/23 passing
- Live-verified against the running dev server with `curl`: two real users, real
  cookies/CSRF, full create → view → HTMX status update → cross-user 404 flow

## 2026-11-27 — Scope change: 20–25hr portfolio MVP approved
Narrowed from the 14-phase roadmap to a focused MVP: auth, Application CRUD (Job+Application
merged into one model), dashboard, multi-CV upload + text extraction, Claude-based
CV-vs-job analysis (mocked API first, saved results). RAG, interview prep, advanced
analytics, notifications postponed — scaffolding kept, not deleted.

## 2026-11-27 — MVP Task 1: Application model
- `apps/applications/models.py`: `Application` model with `Status` TextChoices
  (SAVED/APPLIED/INTERVIEW/OFFER/REJECTED), FK to `settings.AUTH_USER_MODEL`
  (`on_delete=CASCADE`), `Meta.ordering = ["-created_at"]`
- `apps/applications/admin.py`: registered with list/filter/search
- Migration created and applied; verified via `psql \d applications_application` that
  the FK correctly targets `accounts_user`
- 4 new tests (default status, ordering, cascade delete, restricted status choices);
  full suite 11/11 passing

## 2026-11-22 — Phase 1: custom User model
- Implemented `apps.accounts.User` (`AbstractUser` subclass, `username` removed,
  `email` as `USERNAME_FIELD`, unique) + custom `UserManager` with
  `create_user`/`create_superuser` taking email instead of username
- Set `AUTH_USER_MODEL = "accounts.User"` in `config/settings/base.py`
- Registered a custom `UserAdmin` (email-based fieldsets/forms)
- Reset the empty dev database and ran a fresh `migrate` — confirmed via `psql \d
  accounts_user` that the table has no `username` column and `email` is UNIQUE, and
  that `django_admin_log` FKs correctly to `accounts_user`
- Added 5 pytest tests (user creation, superuser flags, email uniqueness, no username
  field, `__str__`); full suite: 7/7 passing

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
