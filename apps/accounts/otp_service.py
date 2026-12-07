"""
Orchestrates sending/verifying/resending registration OTPs. Views call this,
never EmailOTP directly - keeps rate-limit/cooldown rules in one place.
"""

from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailOTP


class OTPError(Exception):
    """Base class for anything that stops an OTP action from proceeding."""


class ResendCooldownError(OTPError):
    def __init__(self, seconds_remaining: int):
        self.seconds_remaining = seconds_remaining
        super().__init__(f"Please wait {seconds_remaining}s before requesting another code.")


class ResendLimitExceeded(OTPError):
    pass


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
    send_mail(
        subject="Your CareerPilot AI verification code",
        message=body,
        from_email=None,  # uses DEFAULT_FROM_EMAIL
        recipient_list=[user.email],
    )
