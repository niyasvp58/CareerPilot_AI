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
# like CSRF/secure-cookie checks behave as if every request were plain HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# File storage note: media/ (uploaded CVs) uses local disk, same as dev.
# On Render's free tier this is NOT persistent across redeploys/restarts -
# a deliberate, documented trade-off for this project's current scope (see
# README.md "Current limitations"). Durable storage (e.g. S3) is a known
# future improvement, not a bug.
