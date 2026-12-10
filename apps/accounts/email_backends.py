import logging
import re

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

SENDGRID_API_URL = "https://api.sendgrid.com/v3/mail/send"

_LOG_BODY_MAX_LENGTH = 500

# SendGrid's own error body normally just names which field/check failed
# (e.g. field "from" + "verified Sender Identity" wording) and never echoes
# the API key or Authorization header - but some SendGrid validation errors
# (e.g. malformed recipient syntax) do echo the offending address back in
# the message text. Redacting any email-shaped substring before logging is
# defense in depth so a recipient address can never end up in the log
# regardless of which error SendGrid happens to return.
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _redact_sendgrid_body(body: str) -> str:
    """Redacts email-shaped substrings, then truncates, for safe logging."""
    redacted = _EMAIL_PATTERN.sub("[redacted-email]", body)
    return redacted[:_LOG_BODY_MAX_LENGTH]


class SendGridAPIEmailBackend(BaseEmailBackend):
    """
    Sends email via SendGrid's HTTPS Web API (port 443) instead of SMTP.

    Render's free plan blocks outbound traffic on SMTP ports (25/465/587)
    but not HTTPS - the SMTP backend used to hang until Gunicorn's worker
    timeout killed the process with SystemExit, which bypasses every
    try/except Exception in the call stack (see BUG_LOG.md). Using the API
    over HTTPS means a real failure raises a normal exception instead,
    which the existing error handling in forms.py/otp_service.py already
    catches correctly.
    """

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = settings.SENDGRID_API_KEY
        timeout = getattr(settings, "EMAIL_TIMEOUT", 10)
        sent_count = 0

        for message in email_messages:
            content = [{"type": "text/plain", "value": message.body}]
            for alt_body, mimetype in getattr(message, "alternatives", []):
                if mimetype == "text/html":
                    content.append({"type": "text/html", "value": alt_body})

            personalization = {"to": [{"email": addr} for addr in message.to]}
            if message.cc:
                personalization["cc"] = [{"email": addr} for addr in message.cc]
            if message.bcc:
                personalization["bcc"] = [{"email": addr} for addr in message.bcc]

            payload = {
                "personalizations": [personalization],
                "from": {"email": message.from_email},
                "subject": message.subject,
                "content": content,
            }

            try:
                response = requests.post(
                    SENDGRID_API_URL,
                    json=payload,
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=timeout,
                )
                response.raise_for_status()
                sent_count += 1
            except requests.RequestException as exc:
                # The response body (status + text) is what actually
                # distinguishes sender-verification failures, API key
                # permission issues, and account-level restrictions - the
                # exception's own short string alone doesn't. `exc.response`
                # is None for a connection-level failure (no response was
                # ever received), handled safely below. Never logs the API
                # key, Authorization header, recipient address, message
                # content, or any password-reset token - only SendGrid's
                # own (redacted, truncated) description of what it rejected.
                response_obj = getattr(exc, "response", None)
                status_code = getattr(response_obj, "status_code", None)
                body = _redact_sendgrid_body(getattr(response_obj, "text", "") or "")
                logger.error(
                    "SendGrid API email send failed: %s: %s (status=%s, body=%s)",
                    type(exc).__name__, exc, status_code, body,
                )
                if not self.fail_silently:
                    raise

        return sent_count
