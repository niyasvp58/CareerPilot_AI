# TASKS.md — Current Phase

> We only detail the *current* phase here. Finished phases move their summary to
> `PROGRESS.md`; this file resets to the next phase's task list when a phase completes.

## MVP Scope (approved — supersedes the original 14-phase roadmap for now)

20–25 hour portfolio MVP. Kept apps: `accounts`, `applications` (merged Job+Application),
`cv`, `ai_core`, `analysis`. Postponed (scaffolding kept, not deleted, not wired up):
`jobs` (merged away), `analytics` (dashboard lives in `applications` instead),
`interview_prep`, `rag`. Claude API starts mocked; real key swapped in later without
changing calling code.

- [x] Task 1 — `Application` model (merged Job+Application), migration, admin
      registration, 4 passing tests — **learning checkpoint: TextChoices, FK via
      settings.AUTH_USER_MODEL, auto_now_add vs auto_now**
- [x] Task 2 — Application CRUD views (list/create/detail/update/delete) + HTMX status
      update, `apps/applications/forms.py` (ModelForm excludes `user` field), ownership
      enforced via `get_object_or_404(Application, pk=pk, user=request.user)` on every
      view, delete requires POST, 12 new tests (23/23 total) + live `curl` verification
      against the running dev server with two real users — **learning checkpoint:
      Django URL/view/form/template flow, HTMX partial swaps + CSRF header, IDOR
      prevention via scoped queries**
- [x] Task 3 — Registration (`RegistrationForm` from `UserCreationForm`, auto-login on
      success), login (Django's `LoginView` + `EmailLoginForm`, redirects authenticated
      users away), logout (Django's `LogoutView`, POST-only), `LOGIN_URL`/
      `LOGIN_REDIRECT_URL`/`LOGOUT_REDIRECT_URL` wired in settings, nav updated in
      `base.html`, 14 new tests (37/37 total) + live `curl` verification of the full
      register→dashboard→logout→login flow — **learning checkpoint:
      authenticate()/login()/logout(), UserCreationForm with a custom user model,
      LogoutView POST-only requirement**
- [x] Task 4 — Dashboard view (`applications:dashboard`) with per-status counts via
      `values("status").annotate(Count("id"))` (one query, not 5), 5 most recent
      applications, reuses `_status_badge.html`; `LOGIN_REDIRECT_URL` + register/login
      success URLs updated to point here (4 existing tests' redirect assertions updated
      accordingly, confirmed as the only ones affected); 9 new tests (42/42 total) +
      live `curl` verification of stats updating in real time across 2 real users —
      **learning checkpoint: QuerySet laziness, values()+annotate(Count()) for
      grouped aggregation vs. per-row queries, template context**
- [x] Task 5 — `CV` model (multiple per user, UUID-based storage path never derived
      from the original filename), `CVUploadForm` (5MB limit + `%PDF-` magic-byte
      check, not just extension), `apps/cv/services.py::extract_text_from_pdf`
      (pypdf, never raises - returns SUCCESS/EMPTY/ENCRYPTED/ERROR), list/upload/
      download/delete views all ownership-scoped via
      `get_object_or_404(CV, pk=pk, user=request.user)`, `MEDIA_URL` configured but
      never wired into `urls.py` (no public file path), 16 new tests (58/58 total) +
      live `curl` verification of a real multipart PDF upload, extraction, download,
      and cross-user 404 — **learning checkpoint: FileField/MEDIA_ROOT/MEDIA_URL,
      content-based file validation vs. extension, pypdf text extraction, graceful
      handling of encrypted/corrupt files**
- [x] Task 6 — folded into Task 5 (text extraction was built together with upload,
      since the view needs both to be useful)
- [x] Task 7 — `apps/ai_core/client.py::ClaudeClient` (mock mode on by default via
      `AI_MOCK_MODE` setting, real path uses the `anthropic` SDK with
      ClaudeTimeoutError/ClaudeAPIError/ClaudeInvalidResponseError), `AIInteraction`
      model (feature/status/token counts/error message), `services.py::
      call_claude_and_log` logs every attempt on both success and failure, API key
      read from `.env` only and never referenced by any template, 11 new tests
      (69/69 total) — **learning checkpoint: API keys & env vars, service-layer
      isolation of an external API, mocking at the SDK boundary with
      unittest.mock.patch + override_settings**
- [x] Task 8 — `CVAnalysis` model (cv/application/ai_interaction FKs + JSONField
      results), `apps/analysis/services.py::get_or_create_analysis` (returns existing
      result instead of re-calling Claude for the same cv+application pair),
      prompt construction + JSON parsing/validation (missing field / wrong type /
      out-of-range score all rejected), ownership re-verified server-side
      (`get_object_or_404(..., user=request.user)`, never trusting submitted IDs),
      `ClaudeClient` mock extended to echo back an `"Example shape:"` JSON sample so
      the whole feature works end-to-end without a real key, 15 new tests (84/84
      total) + live `curl` verification of the full upload→analyze→revisit→
      cross-user-404 flow — **learning checkpoint: multi-FK relationships, prompt
      engineering for structured output, validating untrusted JSON before saving**
- [x] Task 9 — folded into Task 8 (run/list/detail views + templates built together,
      since the service alone isn't demoable without them)
- [x] Task 10 — Full project security/code review across accounts/applications/cv/
      ai_core/analysis. Found solid: ownership checks consistent everywhere, all POST
      forms have CSRF tokens, all destructive actions POST-only, file validation/
      storage/download all correct, API key never reaches templates. Found and fixed
      2 real issues: (1) race condition in `get_or_create_analysis` - added
      `UniqueConstraint(user, cv, application)` on `CVAnalysis` + `IntegrityError`
      handling so concurrent requests can't create duplicate analyses/API calls;
      (2) `bool` passing Python's `isinstance(x, int)` check let a malformed
      `{"match_score": true}` slip through - now explicitly rejected. 3 new tests
      (87/87 total) — **learning checkpoint: TOCTOU race conditions, DB-level
      constraints as the real guarantee vs. application-level checks, Python's
      bool-is-a-subclass-of-int quirk**
- [x] Task 11 — `README.md` written (overview, features vs. not-implemented, stack,
      Mermaid ER diagram, setup/env-var/test instructions, mock-vs-real AI mode,
      honest limitations/future-improvements); `ARCHITECTURE.md` restructured so
      Section 1 matches the actual MVP implementation (original full-roadmap content
      preserved as Section 5, clearly labeled "not yet built"); `PROJECT_PLAN.md`
      given a status note pointing to `TASKS.md`'s MVP scope as current source of
      truth; added `conftest.py` to stop test file uploads from polluting the real
      `media/` directory (fixed a real ~90-file accumulation from past test runs,
      confirmed root-caused and fixed, not just cleaned up once); verified `.env`
      excluded + `.env.example` placeholder-only + `.gitignore` already correct;
      confirmed `makemigrations --check` clean and all documented setup commands
      actually run as written — **learning checkpoint: docs as a living artifact
      that must track implementation, not just intent; Mermaid ER diagrams**

Exit criteria: register → log in → add applications → upload a CV → run AI analysis →
see saved results → log out, all through the UI, each step tested.

- [x] Task 12 (deployment prep) — production settings (`config/settings/prod.py`:
      `STATIC_ROOT`, `CSRF_TRUSTED_ORIGINS`, WhiteNoise middleware + manifest storage,
      `SECURE_PROXY_SSL_HEADER`/secure cookies), `gunicorn`+`whitenoise` added to
      `requirements/prod.txt`, fixed a real `STATICFILES_DIRS` bug where Tailwind's
      raw build input was being swept into `collectstatic` and breaking WhiteNoise's
      post-processor (switched to prefixed tuples, preserving existing template
      `{% static %}` paths — verified both `collectstatic` and the dev server still
      work), `render.yaml` blueprint for Render.com (free tier), README deployment
      section with an exact runbook. Platform choice (Render) and the ephemeral-
      media-storage trade-off were explicitly discussed and approved before building
      anything. **Actual deployment (creating the Render account, clicking deploy)
      is the user's own action — cannot be performed from this session.** —
      **learning checkpoint: WSGI servers vs. dev server, static file serving in
      production, ALLOWED_HOSTS/CSRF_TRUSTED_ORIGINS, build vs. start commands**

- [x] Task 13 — Password reset via email. Django's built-in
      `PasswordResetView`/`PasswordResetDoneView`/`PasswordResetConfirmView`/
      `PasswordResetCompleteView` wired up with Tailwind-styled templates;
      `EMAIL_BACKEND` defaults to the console backend (no real email, no SendGrid
      account needed for dev/tests - same philosophy as `AI_MOCK_MODE`), SendGrid
      SMTP used in production when `SENDGRID_API_KEY` is set; "Forgot your
      password?" link added to the login page; 6 new tests (93/93 total) + a full
      live `curl` run of request-reset-email → follow real link → set new password
      → log in with it — **learning checkpoint: Django's built-in auth views,
      SMTP vs. console email backends, one-time reset tokens**

- [x] Task 14 — Email OTP verification + Google OAuth login. **Part 1 (OTP):**
      `EmailOTP` model (hashed codes, expiry, attempt/resend limits built in, no
      new dependency), registration now creates an inactive user and requires
      OTP verification before login works, new verify/resend views guarded by a
      session key (can't be reached by direct URL access), 17 new tests.
      **Part 2 (Google OAuth):** `django-allauth`, Google provider only - our own
      login/register/password-reset views and templates are completely untouched;
      custom `SocialAccountAdapter` only trusts Google's own verified-email flag,
      links Google logins to an existing password account by email instead of
      creating a duplicate, and activates a previously-OTP-unverified account on
      link. 9 new tests (adapter-level, no network/real Google credentials
      needed). Found and fixed 2 real bugs while testing: `auth_login()` needed
      an explicit backend once a second AUTHENTICATION_BACKENDS was added;
      Google's real cancellation response path called `reverse()` on a URL name
      we hadn't wired, which would have crashed - fixed by including the 4
      generic allauth urls needed for error handling (not its signup/connections
      UI, which we still don't use). 118/118 tests passing, clean check, clean
      migrations. **Not committed/pushed/deployed, per instruction.** —
      **learning checkpoint: OAuth2 account-linking security decisions, trusting
      only provider-verified identity claims, testing a third-party auth library
      without real credentials**
- [x] Task 14 follow-up — Security review fixes: (1) `User.save()` now
      normalizes the full email to lowercase (previously only
      `normalize_email()`'s domain-lowercasing applied, so e.g.
      `Foo@x.com`/`foo@x.com` could both be created as separate rows -
      confirmed live before fixing); `RegistrationForm.clean_email()` also
      normalizes and explicitly checks for a case-insensitive duplicate,
      giving a clean form error instead of a raw database crash.
      (2) `CustomSocialAccountAdapter` now catches `MultipleObjectsReturned`
      in both `pre_social_login` and a new `save_user` override - never
      guesses which account to link, shows a generic message, logs the
      conflict internally for manual review. (3) Added `save_user` handling
      for the simultaneous-registration race (`IntegrityError`, wrapped in
      `transaction.atomic()` so the lookup afterward doesn't fail against a
      broken Postgres transaction) - links to the winning request's user
      instead of crashing or duplicating. Scanned the real dev database for
      existing case-insensitive duplicates: none found. 9 new tests
      (127/127 total), live-verified mixed-case registration/login/password-
      reset all still work correctly. No migration needed (no schema change).
      **Not committed, pushed, or deployed.**

---

## Phase 0 — Foundations & Planning — COMPLETE
(see `PROGRESS.md` for the full summary; all 9 tasks done, exit criteria met)

## Original Phase 1 (Auth & User Profiles) — superseded by MVP scope above
`accounts.User` (Task 1.1 there) is reused as-is. Registration/login/logout now tracked
as MVP Task 3. The standalone `Profile` model is postponed (not in MVP scope).
