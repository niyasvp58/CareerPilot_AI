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

## Custom User model: AbstractUser & AUTH_USER_MODEL
- What: `AbstractUser` is a base class with all of Django's built-in auth behavior
  (password hashing, permissions, `is_staff`/`is_active`, `last_login`) that you
  subclass to adjust fields. `AUTH_USER_MODEL` is the setting that points Django's
  whole auth system at that subclass instead of the default `auth.User`.
- Why: Django can only swap `AUTH_USER_MODEL` cleanly *before* the first migration
  that creates the users table — every other app's `ForeignKey(User)` points at a
  specific DB table, so changing it later means rebuilding migrations/data. We removed
  `username` and made `email` the `USERNAME_FIELD` because this platform logs users in
  by email, and needed a custom `UserManager` because the default manager's
  `create_user()` assumes a username argument.
- Resource: https://docs.djangoproject.com/en/5.1/topics/auth/customizing/#using-a-custom-user-model-when-starting-a-project
- Studied on: 2026-11-22

## TextChoices, FK via settings.AUTH_USER_MODEL, auto_now_add vs auto_now
- What: `models.TextChoices` defines a restricted set of valid string values for a field
  (rendered as a dropdown, validated on save). Referencing the user model via
  `settings.AUTH_USER_MODEL` (not a direct import) keeps apps decoupled from exactly how
  `accounts` defines `User`. `auto_now_add` sets a datetime once at creation;
  `auto_now` updates it on every save.
- Why: prevents invalid status strings from ever reaching the database; avoids circular
  imports between apps; gets correct created/updated timestamps without manual code.
- Resource: https://docs.djangoproject.com/en/5.1/ref/models/fields/#choices (TextChoices)
  and https://docs.djangoproject.com/en/5.1/ref/models/fields/#foreignkey (recommends
  settings.AUTH_USER_MODEL for ForeignKey targets)
- Studied on: 2026-11-27

## Django URL/view/form/template flow, HTMX + CSRF, IDOR prevention
- What: a request flows `urls.py` → `views.py` (uses `forms.py` for validation,
  `models.py`/ORM for data) → a `template`. HTMX attributes (`hx-post`, `hx-target`,
  `hx-swap`) trigger background requests and swap in server-rendered fragments; since
  they bypass a normal `<form>` submit, the CSRF token must be sent manually via
  `hx-headers`. "IDOR" (Insecure Direct Object Reference) is the bug class where
  changing an ID in a URL lets you access someone else's data — prevented here by
  always filtering `get_object_or_404(Model, pk=pk, user=request.user)` instead of
  just `pk=pk`.
- Why: this is the core request-handling pattern for the whole project, and the
  ownership check is the single most important line security-wise in every
  authenticated view we'll write from here on.
- Resource: https://docs.djangoproject.com/en/5.1/topics/http/views/ (views) +
  https://htmx.org/docs/#csrf (HTMX CSRF handling)
- Studied on: 2026-11-27

## authenticate()/login()/logout(), UserCreationForm with a custom user, LogoutView
- What: `authenticate()` checks credentials and returns a user or `None` (no session
  side effect); `login()` is the separate step that actually starts the session;
  `logout()` clears it. `UserCreationForm`/`AuthenticationForm` are generic enough to
  work with a custom `AUTH_USER_MODEL` as long as `Meta.model`/`USERNAME_FIELD` are
  set correctly — Django's `authenticate(username=..., password=...)` keyword is
  always called `username` even when the real field is `email` (it's mapped
  internally via `USERNAME_FIELD`). Django's `LogoutView` only accepts POST.
- Why: separating "check credentials" from "start session" avoids accidentally logging
  someone in on a failed check; reusing Django's built-in views/forms instead of
  hand-rolling them avoids re-implementing password hashing, CSRF handling, and error
  messaging ourselves. POST-only logout prevents a stray link/image from silently
  logging a user out (a CSRF-adjacent risk).
- Resource: https://docs.djangoproject.com/en/5.1/topics/auth/default/ (sections on
  "How to log a user in" and "How to log a user out")
- Studied on: 2026-11-29

## QuerySet laziness, values()+annotate(Count()) aggregation, template context
- What: a QuerySet (`Application.objects.filter(...)`) builds a lazy query description
  — no SQL runs until you iterate/count/slice it. `.values("status").annotate(count=
  Count("id"))` asks the database to `GROUP BY` and count server-side in one query,
  instead of looping in Python or running several `.count()` calls. The dict passed to
  `render(request, template, {...})` is the "template context" — its keys become the
  variables (`{{ stats.total }}`) available inside the template.
- Why: database-side aggregation is both faster and simpler to reason about than
  pulling rows into Python to count them; understanding laziness explains why chaining
  `.filter().values().annotate()` doesn't cost extra queries until something actually
  consumes the result.
- Resource: https://docs.djangoproject.com/en/5.1/topics/db/aggregation/ (the
  "Values" + "Aggregation" sections)
- Studied on: 2026-11-29

## FileField/MEDIA_ROOT/MEDIA_URL, content-based validation, PDF text extraction
- What: `FileField` stores an uploaded file on disk under `MEDIA_ROOT` and keeps only
  a path string in the database. `MEDIA_URL` is a prefix Django *can* use to serve
  files publicly - we configured it but never added it to `urls.py`, so there is no
  public URL for any uploaded CV; the only access path is our own authenticated,
  ownership-checked download view. File validation must check actual bytes (the PDF
  "magic number" `%PDF-`) and size, never just the filename extension, since both the
  extension and the browser-sent content-type are trivially spoofable. `pypdf.PdfReader`
  parses a PDF's structure; `page.extract_text()` reads its text layer; encrypted PDFs
  report `reader.is_encrypted`, and corrupt ones raise parse errors - both must be
  caught and turned into a status, never left to crash the request.
- Why: never trusting user-supplied file names/extensions/content-types is a core web
  security habit; keeping extraction failures non-fatal is what "handle gracefully"
  means in practice - the upload still succeeds even if the text layer can't be read.
- Resource: https://docs.djangoproject.com/en/5.1/topics/files/ (file uploads/storage)
  + https://pypdf.readthedocs.io/en/stable/user/extract-text.html
- Studied on: 2026-11-29

## API keys & env vars, service-layer isolation, mocking at the SDK boundary
- What: an API key is a secret credential authorizing a request to an external
  service - stored only in environment variables, read server-side, never sent to a
  template or client-side JS. A "service layer" (`apps/ai_core/client.py` +
  `services.py`) is the one module that knows how to call an external API, so every
  other app/view calls our own function, not the SDK directly - this is what makes
  swapping mock -> real, or changing error handling, a one-file change. Mocking in
  tests means replacing the real SDK call (`unittest.mock.patch("anthropic.Anthropic")`)
  with a fake that returns/raises exactly what we want to test, so tests run
  instantly and deterministically without real network access or a real key.
- Why: this is the standard way to integrate any paid/rate-limited external API
  safely - develop and test the whole feature with zero real calls, then flip one
  setting (`AI_MOCK_MODE=False`) once a real key exists, with no other code changes.
- Resource: https://docs.python.org/3/library/unittest.mock.html (patch) +
  https://docs.djangoproject.com/en/5.1/topics/testing/tools/#overriding-settings
  (override_settings)
- Studied on: 2026-11-29

## Multi-FK relationships, prompt engineering, validating untrusted JSON
- What: a model can reference several other models at once (`CVAnalysis` → cv,
  application, ai_interaction) - this is normal relational design, not something
  special. "Prompt engineering" here means being explicit about the exact output
  shape wanted (naming every JSON key, forbidding markdown fences/commentary) so
  parsing is reliable instead of guesswork. An AI response is still just text from
  an external system - `json.loads()` can fail, and even valid JSON can have the
  wrong keys or types, so every field is checked before anything is saved.
- Why: explicit prompts dramatically reduce how often you need defensive parsing
  code to handle "almost right" output; validating before saving means a bad AI
  response can never silently corrupt saved data, only raise a clear error.
- Resource: https://docs.python.org/3/library/json.html (json.loads/JSONDecodeError)
  + Anthropic's prompting docs on requesting structured output
- Studied on: 2026-11-29

## TOCTOU races, DB constraints as the real guarantee, bool-is-a-subclass-of-int
- What: a "time-of-check-time-of-use" (TOCTOU) race happens when code checks a
  condition ("does this already exist?") and acts on it ("create it") as two
  separate steps - between those steps, another request can slip in and invalidate
  the check. An application-level check (a `.filter().first()` in Python) can never
  fully close this gap on its own; only a database-level constraint
  (`UniqueConstraint`) actually guarantees it, because the database enforces it
  atomically regardless of what any application code does. Separately: in Python,
  `bool` is a subclass of `int`, so `isinstance(True, int)` evaluates to `True` -
  code validating "is this an int" must explicitly exclude bools if it actually means
  "is this a whole number", not "is this true/false".
- Why: this is the standard pattern for "prevent duplicates under concurrent
  requests" - check in the app for a fast/friendly path, but always back it with a
  real DB constraint and handle the resulting IntegrityError gracefully, since the
  app-level check alone is provably not sufficient.
- Resource: https://docs.djangoproject.com/en/5.1/ref/models/constraints/
  (UniqueConstraint) - the "Validators" caveat there explicitly describes why
  model-level uniqueness checks alone don't prevent races.
- Studied on: 2026-12-01

## Docs as a living artifact + Mermaid ER diagrams + test file-write isolation
- What: planning docs written at the start of a project (like `ARCHITECTURE.md`'s
  original Phase 0 content) naturally drift from what gets built once scope changes
  - the fix isn't to delete the history, but to clearly separate "what's actually
  implemented" from "what was originally planned/is still future work" so a reader
  (or you, months later) isn't misled. Mermaid is a text-based diagram syntax that
  GitHub (and most Markdown renderers) draws automatically from a fenced ` ```mermaid `
  code block - no separate image file needed, and the diagram source stays in version
  control and diffable like any other text. Separately: Django test transactions
  roll back *database* writes between tests automatically, but a test that uploads a
  file writes that file to real disk - that write is *not* part of the DB transaction
  and is never rolled back, so file-uploading tests silently accumulate real files on
  disk over time unless `MEDIA_ROOT` is pointed somewhere temporary for the test run.
- Why: documentation that doesn't match reality is actively misleading - worse than
  no documentation. A `conftest.py` fixture overriding `MEDIA_ROOT` to pytest's
  `tmp_path` is the standard fix for the file-write-isolation problem, costing one
  small file for a guarantee that test runs never pollute real application state.
- Resource: https://mermaid.js.org/syntax/entityRelationshipDiagram.html +
  https://pytest-django.readthedocs.io/en/latest/helpers.html#settings (the
  `settings` fixture used to override Django settings per-test)
- Studied on: 2026-12-01

## WSGI servers, production static files, ALLOWED_HOSTS/CSRF_TRUSTED_ORIGINS
- What: `manage.py runserver` is explicitly dev-only (single-threaded, not
  hardened) - production needs a real WSGI server (`gunicorn`). With `DEBUG=False`,
  Django refuses to serve static files itself; `whitenoise` lets the same web
  process serve them efficiently instead of needing a separate static file host.
  `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` must list your real production
  domain, or Django rejects every request as a potential Host-header attack.
  Hosts like Render terminate HTTPS at a proxy in front of your app, so Django
  needs `SECURE_PROXY_SSL_HEADER` to know a request was actually HTTPS.
- Why: these are the standard, necessary differences between "runs on my laptop"
  and "runs on the internet" for any Django project - none of them are optional
  once `DEBUG=False`.
- Resource: https://docs.djangoproject.com/en/5.1/howto/deployment/ (deployment
  checklist) + https://whitenoise.readthedocs.io/en/latest/django.html
- Studied on: 2026-12-01

## Django's built-in auth views, SMTP vs. console email, one-time reset tokens
- What: Django ships complete, already-secure views for the password-reset flow
  (`PasswordResetView` and friends) - we only supply templates and an email
  backend, never reimplement token generation or the "don't reveal whether an
  email is registered" behavior. A "console" email backend prints emails to the
  terminal instead of sending them - useful for dev/tests with zero real email
  provider needed; a real SMTP backend (pointed at a provider like SendGrid)
  sends real mail in production. The reset link encodes a one-time-use token
  (`django.contrib.auth.tokens.default_token_generator`) tied to the user's
  current password hash - using the link once invalidates it, since changing
  the password changes the hash the token was built from.
- Why: hand-rolling password reset (token generation, timing-safe lookups, not
  leaking account existence) is exactly the kind of security-sensitive code
  worth reusing from a framework instead of writing yourself; a swappable email
  backend mirrors the same "mock in dev, real in prod via one setting" pattern
  already used for the Claude API.
- Resource: https://docs.djangoproject.com/en/5.1/topics/auth/default/#module-django.contrib.auth.views
  (built-in auth views) + https://docs.djangoproject.com/en/5.1/topics/email/
  (email backends)
- Studied on: 2026-12-03

## OAuth2 account linking, trusting only provider-verified identity, testing a 3rd-party auth lib
- What: when a user logs in via a social provider (Google), the provider hands
  back identity claims including an `email_verified` flag - this is the only
  thing safe to trust for deciding "does this match an existing account," since
  an *unverified* email claim is not real proof anyone owns that address.
  "Account linking" means connecting a new login method (Google) to an existing
  user record instead of creating a second user with the same email - the
  decision of *when* to link vs. reject vs. create new is the actual
  security-sensitive logic in any social-login feature, not the OAuth protocol
  mechanics themselves (which a library like django-allauth already handles).
  Testing a library like this without real provider credentials means calling
  its own internal extension points (here, our adapter's `pre_social_login`)
  directly with hand-built data, rather than trying to simulate the entire
  network round-trip to Google.
- Why: this is the standard, safe way to add social login to an existing
  password-based auth system without either creating duplicate accounts or
  letting an attacker claim someone else's account via an unverified email.
- Resource: https://docs.allauth.org/en/latest/socialaccount/providers/google.html
  + https://docs.allauth.org/en/latest/socialaccount/advanced.html (adapter hooks)
- Studied on: 2026-12-07

## Email normalization gaps, PostgreSQL transaction state after a caught error
- What: Django's `normalize_email()` only lowercases the domain half of an email
  address, not the local part - a subtlety easy to miss, since the name suggests it
  fully normalizes. Combined with a plain (case-sensitive) unique index, this allows
  silent "duplicate" accounts that differ only by letter case. Separately: once
  PostgreSQL hits an error inside a transaction, that whole transaction is marked
  broken and refuses further queries until a rollback - so catching an `IntegrityError`
  in Python and then immediately running another query in the same `except` block
  will itself fail, unless the risky operation was wrapped in its own
  `transaction.atomic()` block (a "savepoint"), which only rolls back that inner
  piece on failure.
- Why: "normalize" functions should never be trusted to do more than their
  documentation literally says: Django's docs do describe this domain-only behavior,
  but it's the kind of detail that only becomes obvious when you test it directly.
  The transaction-state issue is the standard reason real-world code that
  intentionally catches `IntegrityError` almost always wraps the risky call in
  `transaction.atomic()` first.
- Resource: https://docs.djangoproject.com/en/5.1/ref/models/fields/#django.db.models.EmailField
  (see `normalize_email` behavior notes) + https://docs.djangoproject.com/en/5.1/topics/db/transactions/#django.db.transaction.atomic
- Studied on: 2026-12-07

<!-- Example entry format:
## Topic
- What:
- Why:
- Resource:
- Studied on:
-->
