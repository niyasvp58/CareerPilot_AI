from .base import *  # noqa: F403

DEBUG = False

# Where `collectstatic` gathers every app's static files into one place for
# WhiteNoise to serve - not needed in dev, where runserver serves files
# directly from STATICFILES_DIRS.
STATIC_ROOT = BASE_DIR / "staticfiles"  # noqa: F405

# ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS must be set via env vars in production
# (e.g. ALLOWED_HOSTS=yourapp.onrender.com, CSRF_TRUSTED_ORIGINS=https://yourapp.onrender.com)
# - no default here, since a wrong default is worse than an explicit required setting.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# WhiteNoise serves static files directly from the single web process - no
# separate static file server/CDN needed for a project this size.
MIDDLEWARE = MIDDLEWARE[:1] + ["whitenoise.middleware.WhiteNoiseMiddleware"] + MIDDLEWARE[1:]  # noqa: F405
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Render (and most PaaS hosts) terminate TLS at a proxy in front of the app;
# without this, Django can't tell the original request was HTTPS and things
# like CSRF/secure-cookie checks (and the redirect below) behave as if every
# request were plain HTTP. This MUST be set before SECURE_SSL_REDIRECT is
# enabled, or Django would see every proxied request as "already HTTP" and
# redirect it again - an infinite redirect loop.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Force HTTP -> HTTPS. Safe to enable now that SECURE_PROXY_SSL_HEADER above
# lets Django correctly recognize a request that arrived as HTTPS at Render's
# edge, even though it reaches this process as plain HTTP internally - without
# that header, this setting would redirect every single request forever.
SECURE_SSL_REDIRECT = True

# HSTS tells browsers to refuse plain HTTP for this domain entirely, for the
# given number of seconds, even if a user types "http://" by hand - but it's
# effectively a one-way switch (browsers remember it, and it's very hard to
# undo quickly if something's wrong). Starting cautiously at 1 hour, not
# Django's full-year example value: once HTTPS has been confirmed solid in
# production for a while, this can be safely raised (e.g. to 1 day, then
# longer). Deliberately NOT enabling SECURE_HSTS_INCLUDE_SUBDOMAINS or
# SECURE_HSTS_PRELOAD yet - both are much harder to reverse than this value.
SECURE_HSTS_SECONDS = 3600

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# File storage note: media/ (uploaded CVs) uses local disk, same as dev.
# On Render's free tier this is NOT persistent across redeploys/restarts -
# a deliberate, documented trade-off for this project's current scope (see
# README.md "Current limitations"). Durable storage (e.g. S3) is a known
# future improvement, not a bug.
