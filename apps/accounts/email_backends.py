import logging

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

SENDGRID_API_URL = "https://api.sendgrid.com/v3/mail/send"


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
                logger.error(
                    "SendGrid API email send failed: %s: %s",
                    type(exc).__name__, exc,
                )
                if not self.fail_silently:
                    raise

        return sent_count
