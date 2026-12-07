"""
Orchestrates sending/verifying/resending registration OTPs. Views call this,
never EmailOTP directly - keeps rate-limit/cooldown rules in one place.
"""

import logging

from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailOTP

logger = logging.getLogger(__name__)


class OTPError(Exception):
    """Base class for anything that stops an OTP action from proceeding."""


class ResendCooldownError(OTPError):
    def __init__(self, seconds_remaining: int):
        self.seconds_remaining = seconds_remaining
        super().__init__(f"Please wait {seconds_remaining}s before requesting another code.")


class ResendLimitExceeded(OTPError):
    pass


class OTPEmailDeliveryError(OTPError):
    """
    Raised when the OTP was generated/saved but the actual email could not
    be sent (SMTP auth failure, unverified sender, network issue, etc.).
    Callers must treat this as "nothing was delivered" - never report
    success when this is raised.
    """


def send_registration_otp(user) -> EmailOTP:
    otp, code = EmailOTP.issue(user, EmailOTP.Purpose.REGISTRATION)
    _send_otp_email(user, code)
    return otp


def resend_registration_otp(user) -> EmailOTP:
    latest = (
        EmailOTP.objects.filter(user=user, purpose=EmailOTP.Purpose.REGISTRATION)
        .order_by("-created_at")
        .first()
    )
    if latest:
        if latest.resend_count >= EmailOTP.MAX_RESENDS:
            raise ResendLimitExceeded(
                "Too many resend requests. Please contact support or try again later."
            )
        seconds_since_last = (timezone.now() - latest.created_at).total_seconds()
        if seconds_since_last < EmailOTP.RESEND_COOLDOWN_SECONDS:
            raise ResendCooldownError(
                int(EmailOTP.RESEND_COOLDOWN_SECONDS - seconds_since_last)
            )
        resend_count = latest.resend_count + 1
    else:
        resend_count = 0

    otp = send_registration_otp(user)
    otp.resend_count = resend_count
    otp.save(update_fields=["resend_count"])
    return otp


def verify_registration_otp(user, submitted_code: str) -> bool:
    """
    Checks the submitted code against the user's latest, still-valid
    REGISTRATION OTP. On success, activates the user (is_active=True) -
    this is what actually unblocks login, per our decision to reuse
    is_active rather than add a separate email_verified flag.
    """
    latest = (
        EmailOTP.objects.filter(user=user, purpose=EmailOTP.Purpose.REGISTRATION, is_used=False)
        .order_by("-created_at")
        .first()
    )
    if not latest:
        return False

    if latest.verify(submitted_code):
        user.is_active = True
        user.save(update_fields=["is_active"])
        return True
    return False


def _send_otp_email(user, code: str) -> None:
    body = render_to_string("accounts/otp_email.txt", {"code": code, "user": user})
    try:
        send_mail(
            subject="Your CareerPilot AI verification code",
            message=body,
            from_email=None,  # uses DEFAULT_FROM_EMAIL
            recipient_list=[user.email],
        )
    except Exception as exc:
        # Broad on purpose: SMTP auth failures, an unverified sender, DNS/
        # network issues, and timeouts all raise different exception types,
        # and every one of them means "nothing was delivered." Log the
        # exception type/message and the user's pk (not their email, and
        # never the OTP code itself) for debugging, then convert to our own
        # exception so callers never mistake this for success.
        logger.error(
            "Failed to send OTP email for user pk=%s: %s: %s",
            user.pk, type(exc).__name__, exc,
        )
        raise OTPEmailDeliveryError(
            "We couldn't send your verification code right now. Please try again shortly."
        ) from exc
