"""
Settings shared by every environment. dev.py / prod.py import * from here and
override only what genuinely differs.
"""

from pathlib import Path

import environ

# apps/ and config/ both live at the repo root (BASE_DIR)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Read .env from the project root if present (local dev). In CI/prod the real
# environment variables are already set, so a missing .env file is fine.
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

SECRET_KEY = env("SECRET_KEY")

DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # django-allauth: only its "sites" + "socialaccount" + google provider
    # pieces are used - we keep our own login/register/password-reset views
    # and templates untouched; allauth only handles the Google OAuth redirect/
    # callback and account-linking logic (see apps/accounts/adapters.py).
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    # project apps
    "apps.accounts",
    "apps.jobs",
    "apps.applications",
    "apps.cv",
    "apps.ai_core",
    "apps.analysis",
    "apps.interview_prep",
    "apps.analytics",
    "apps.core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",  # required by django-allauth
]

SITE_ID = 1

# Used only by the accounts.0003_set_site_domain data migration, to keep the
# Sites-framework row (consumed by get_current_site() for password-reset
# links) in sync with the actual deployed host. Read from env like
# ALLOWED_HOSTS, so dev needs no .env entry (falls back to the local
# runserver address) and production sets it explicitly in render.yaml - no
# hardcoded production hostname in code.
SITE_DOMAIN = env.str("SITE_DOMAIN", default="localhost:8000")

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # our normal email/password login
    "allauth.account.auth_backends.AuthenticationBackend",  # needed for social login
]

# Our User model has no username field at all - tell allauth that explicitly,
# and override its login/signup field defaults (which otherwise assume a
# "username" field exists) to use only email instead.
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_UNIQUE_EMAIL = True
# We never use allauth's own login/signup/email-confirmation views or emails -
# only its Google OAuth redirect/callback and account-linking machinery.
ACCOUNT_EMAIL_VERIFICATION = "none"

SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.CustomSocialAccountAdapter"
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": env("GOOGLE_OAUTH_CLIENT_ID", default=""),
            "secret": env("GOOGLE_OAUTH_CLIENT_SECRET", default=""),
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
    }
}

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

AUTH_USER_MODEL = "accounts.User"

# Email (password reset). Defaults to printing emails to the console - no real
# email sent, no SendGrid account needed for local dev/tests. In production,
# set EMAIL_BACKEND to apps.accounts.email_backends.SendGridAPIEmailBackend
# and SENDGRID_API_KEY to send real emails via SendGrid's HTTPS API.
#
# This uses SendGrid's HTTPS Web API (port 443), not SMTP (port 587): Render's
# free plan blocks outbound SMTP ports entirely, which made the SMTP backend
# hang until Gunicorn's worker timeout killed the request with SystemExit -
# an exception type that bypasses every try/except Exception in the call
# stack, including Django's own and ours (see BUG_LOG.md). HTTPS isn't
# blocked, and a real failure over HTTPS raises a normal exception that the
# existing error handling in forms.py/otp_service.py already catches.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
SENDGRID_API_KEY = env("SENDGRID_API_KEY", default="")
# Without a timeout, a hung/slow request would block the web request that
# triggered it (OTP/password-reset emails are sent synchronously, in-request)
# indefinitely. 10s is enough for a normal API call and short enough not to
# tie up a request for long if SendGrid is unreachable.
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=10)
# IMPORTANT, not enforceable in code: setting SENDGRID_API_KEY alone does
# NOT make email delivery work. SendGrid will also reject/bounce mail unless
# DEFAULT_FROM_EMAIL below is an address that has completed SendGrid's own
# Single Sender Verification (or belongs to a domain that's completed full
# Domain Authentication) in the SendGrid dashboard - this is an account-level
# setup step outside Django entirely. The API key itself also needs at least
# "Mail Send" permission when created in SendGrid.
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@careerpilot.example")

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "applications:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

DATABASES = {
    "default": env.db("DATABASE_URL"),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# Only the compiled/vendored assets are servable static files - static/src/
# holds Tailwind's raw build *input* (input.css, with an `@import "tailwindcss"`
# line resolved by the Tailwind CLI, not by Django/WhiteNoise) and must never
# be swept up by collectstatic. The (prefix, path) tuple form keeps the same
# {% static 'css/...' %} / {% static 'js/...' %} URLs templates already use.
STATICFILES_DIRS = [
    ("css", BASE_DIR / "static" / "css"),
    ("js", BASE_DIR / "static" / "js"),
]

# MEDIA_ROOT is where uploaded CVs are written. MEDIA_URL is intentionally never
# wired into urls.py (no django.conf.urls.static.static() helper) - files are only
# ever served through the ownership-checked cv.views.cv_download view, never a
# public, guessable path.
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Claude API (apps.ai_core) ---
# CLAUDE_API_KEY is read from the environment only - never hard-coded, never sent
# to a template. AI_MOCK_MODE defaults to True so the app is fully usable and
# testable with no real key; flip it to False in .env once a real key is added -
# no calling code changes when that happens, only this setting.
CLAUDE_API_KEY = env("CLAUDE_API_KEY", default="")
CLAUDE_MODEL = env("CLAUDE_MODEL", default="claude-sonnet-4-5")
AI_MOCK_MODE = env.bool("AI_MOCK_MODE", default=True)

# --- Gemini API (apps.ai_core) ---
# Same pattern as the Claude settings above: GEMINI_API_KEY is read from the
# environment only, AI_PROVIDER picks which client apps.ai_core.services
# dispatches to, and defaults to "claude" so nothing changes for existing
# deployments until this is explicitly opted into.
GEMINI_API_KEY = env("GEMINI_API_KEY", default="")
GEMINI_MODEL = env("GEMINI_MODEL", default="gemini-2.5-flash")
AI_PROVIDER = env("AI_PROVIDER", default="claude")

# --- Error logging ---
# Django's own default logging config only sends django.request errors (any
# uncaught 500) to two handlers: "console" (filtered to DEBUG=True only - so
# silent in production) and "mail_admins" (requires ADMINS to be set, which
# this project doesn't do). Net effect: with no override, a production 500
# leaves no trace anywhere - not a bug in the view, a gap in logging config.
# This adds one plain stdout/stderr handler, active regardless of DEBUG, so
# Render's Runtime Logs actually capture the full traceback. It does NOT
# change what end users see (Django's generic 500 page in production is
# untouched - this only affects what's written to the server's own log
# stream) and does NOT touch DEBUG, which stays False in production.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}
