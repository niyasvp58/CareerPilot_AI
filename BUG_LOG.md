# BUG_LOG.md

Real bugs we hit during development, root cause, and the fix — so we don't repeat them.

## 2026-11-22 pytest-django couldn't create the test database
- Symptom: `pytest` failed with a Postgres permission error while trying to
  `CREATE DATABASE "test_career_platform"`.
- Root cause: our app's Postgres role (`career_platform_user`) was created without the
  `CREATEDB` privilege, but Django's test runner needs to create/drop a throwaway test
  database for every test run.
- Fix: `ALTER USER career_platform_user CREATEDB;`
- Prevention / takeaway: the app's DB user needs more than just access to its own
  database in dev — it also needs `CREATEDB` so the test suite can spin up
  `test_<dbname>`. Not needed for the production role, which never runs tests.

## 2026-12-07 Password reset / OTP email 500s in production (SMTP blocked on Render free plan)
- Symptom: `POST /accounts/password-reset/` returned HTTP 500 in production.
  Render logs showed the traceback reaching `smtplib.py` /
  `socket.create_connection()`, then `SystemExit: 1` from Gunicorn, then
  "Worker was sent SIGKILL! Perhaps out of memory?" - even though both
  Django's own `PasswordResetForm.send_mail()` and our own
  `SafePasswordResetForm.save()` already wrap the send in `except Exception`.
- Root cause: Render's Free plan blocks all outbound traffic on SMTP ports
  25/465/587 (confirmed via Render's own changelog/docs - not just inferred).
  The blocked connection attempt to `smtp.sendgrid.net:587` never completed
  and never raised an exception within the request; it ran until Gunicorn's
  default 30s worker timeout killed the stuck worker, raising `SystemExit`.
  `SystemExit` is a `BaseException`, not an `Exception`, so it bypasses every
  `except Exception` in the call stack - Django's and ours included - which
  is why the existing error handling never got a chance to run.
  We did not get a direct Render-shell test isolating whether the hang was
  specifically in DNS resolution vs. the TCP connect step itself; the fix
  below doesn't depend on knowing which one it was, since Render blocks the
  port either way.
- Fix: migrated password-reset/OTP email delivery from SMTP to SendGrid's
  HTTPS Web API (port 443, not blocked on the free plan) - a small custom
  `apps.accounts.email_backends.SendGridAPIEmailBackend` using `requests`,
  wired in via `EMAIL_BACKEND` in `render.yaml`/`config/settings/base.py`.
  A real failure over HTTPS raises a normal exception, so the existing
  `except Exception` handling in `forms.py`/`otp_service.py` works correctly.
- Prevention / takeaway: on a PaaS free tier, don't assume SMTP egress works
  just because the port isn't explicitly firewalled in your own app - check
  the platform's own outbound-traffic policy first. A worker-timeout kill
  (`SystemExit`/SIGKILL) can look like "out of memory" in Gunicorn's logs
  but isn't necessarily memory-related; it's Gunicorn's generic message for
  any worker that had to be force-killed.

<!-- Example entry format:
## [date] Short title
- Symptom:
- Root cause:
- Fix:
- Prevention / takeaway:
-->
