import re

import pytest
from django.contrib.auth import get_user_model
from django.db.utils import IntegrityError
from django.utils import timezone

User = get_user_model()


@pytest.mark.django_db
def test_create_user_with_email_and_password():
    user = User.objects.create_user(email="jane@example.com", password="s3cret-pass")
    assert user.email == "jane@example.com"
    assert user.check_password("s3cret-pass")
    assert user.is_staff is False
    assert user.is_active is True


@pytest.mark.django_db
def test_create_superuser_sets_staff_and_superuser_flags():
    admin = User.objects.create_superuser(email="admin@example.com", password="adminpass")
    assert admin.is_staff is True
    assert admin.is_superuser is True


@pytest.mark.django_db
def test_email_is_unique():
    User.objects.create_user(email="dup@example.com", password="pass12345")
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="dup@example.com", password="otherpass")


@pytest.mark.django_db
def test_user_has_no_username_field():
    user = User.objects.create_user(email="no-username@example.com", password="pass12345")
    assert "username" not in [f.name for f in user._meta.get_fields()]


@pytest.mark.django_db
def test_user_string_representation_is_email():
    user = User.objects.create_user(email="display@example.com", password="pass12345")
    assert str(user) == "display@example.com"


# --- Registration view ---

@pytest.mark.django_db
def test_registration_page_loads(client):
    response = client.get("/accounts/register/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_register_creates_inactive_user_and_redirects_to_otp(client, mailoutbox):
    response = client.post("/accounts/register/", {
        "email": "newuser@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    assert response.status_code == 302
    assert response.url == "/accounts/verify-otp/"

    user = User.objects.get(email="newuser@example.com")
    assert user.check_password("StrongPass123!")
    assert user.is_active is False  # not usable until OTP-verified

    # not logged in yet
    protected = client.get("/applications/")
    assert protected.status_code == 302

    # a verification email was sent
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["newuser@example.com"]


@pytest.mark.django_db
def test_register_rejects_mismatched_passwords(client):
    response = client.post("/accounts/register/", {
        "email": "mismatch@example.com",
        "password1": "StrongPass123!",
        "password2": "DifferentPass456!",
    })
    assert response.status_code == 200  # redisplays form with errors
    assert not User.objects.filter(email="mismatch@example.com").exists()


@pytest.mark.django_db
def test_register_rejects_duplicate_email(client):
    User.objects.create_user(email="exists@example.com", password="pass12345")
    response = client.post("/accounts/register/", {
        "email": "exists@example.com",
        "password1": "AnotherPass123!",
        "password2": "AnotherPass123!",
    })
    assert response.status_code == 200
    assert User.objects.filter(email="exists@example.com").count() == 1


# --- Email normalization / case-insensitive duplicate prevention ---

@pytest.mark.django_db
def test_user_save_lowercases_email():
    user = User.objects.create_user(email="MixedCase@Example.COM", password="pass12345")
    assert user.email == "mixedcase@example.com"


@pytest.mark.django_db
def test_model_level_save_lowercases_email_even_bypassing_manager():
    # Mirrors how the registration VIEW actually creates users: via
    # form.save(commit=False) + user.save() - never through
    # UserManager.create_user at all. This proves the real safety net
    # (User.save()) works even when the manager is bypassed entirely.
    user = User(email="Bypassed@EXAMPLE.com")
    user.set_password("pass12345")
    user.save()
    user.refresh_from_db()
    assert user.email == "bypassed@example.com"


@pytest.mark.django_db
def test_registration_normalizes_submitted_email_casing(client):
    response = client.post("/accounts/register/", {
        "email": "NewUser@EXAMPLE.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    assert response.status_code == 302
    assert User.objects.filter(email="newuser@example.com").exists()
    assert not User.objects.filter(email="NewUser@EXAMPLE.com").exists()


@pytest.mark.django_db
def test_registration_rejects_case_insensitive_duplicate(client):
    User.objects.create_user(email="duplicate@example.com", password="pass12345")
    response = client.post("/accounts/register/", {
        "email": "DUPLICATE@EXAMPLE.com",
        "password1": "AnotherPass123!",
        "password2": "AnotherPass123!",
    })
    assert response.status_code == 200  # redisplays form with a clean error, no 500/crash
    assert b"already exists" in response.content.lower()
    assert User.objects.filter(email__iexact="duplicate@example.com").count() == 1


@pytest.mark.django_db
def test_existing_users_and_passwords_unaffected_by_normalization_fix():
    # An account created before this fix existed would already have been
    # stored lowercase too (create_user already normalized the domain and,
    # after this fix, the whole address) - this test just confirms a
    # perfectly ordinary account still behaves normally: login works, the
    # password is intact. Nothing about this fix touches existing rows.
    user = User.objects.create_user(email="untouched@example.com", password="RealPass123!")
    assert user.check_password("RealPass123!")
    assert User.objects.get(pk=user.pk).email == "untouched@example.com"


@pytest.mark.django_db
def test_authenticated_user_redirected_away_from_register(client):
    user = User.objects.create_user(email="already@example.com", password="pass12345")
    client.force_login(user)
    response = client.get("/accounts/register/")
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"


# --- Login view ---

@pytest.mark.django_db
def test_login_page_loads(client):
    response = client.get("/accounts/login/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_login_with_correct_credentials(client):
    User.objects.create_user(email="login@example.com", password="pass12345")
    response = client.post("/accounts/login/", {
        "username": "login@example.com",  # AuthenticationForm field is still "username"
        "password": "pass12345",
    })
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"


@pytest.mark.django_db
def test_login_with_wrong_password_shows_error(client):
    User.objects.create_user(email="login2@example.com", password="pass12345")
    response = client.post("/accounts/login/", {
        "username": "login2@example.com",
        "password": "wrongpassword",
    })
    assert response.status_code == 200  # redisplays form, not redirected
    assert b"correct" in response.content.lower() or response.context["form"].errors


@pytest.mark.django_db
def test_login_with_nonexistent_email_shows_error(client):
    response = client.post("/accounts/login/", {
        "username": "nobody@example.com",
        "password": "whatever123",
    })
    assert response.status_code == 200
    assert response.context["form"].errors


@pytest.mark.django_db
def test_authenticated_user_redirected_away_from_login(client):
    user = User.objects.create_user(email="already2@example.com", password="pass12345")
    client.force_login(user)
    response = client.get("/accounts/login/")
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"


# --- Logout ---

@pytest.mark.django_db
def test_logout_requires_post(client):
    user = User.objects.create_user(email="logout@example.com", password="pass12345")
    client.force_login(user)

    get_response = client.get("/accounts/logout/")
    assert get_response.status_code == 405  # method not allowed


@pytest.mark.django_db
def test_logout_via_post_ends_session(client):
    user = User.objects.create_user(email="logout2@example.com", password="pass12345")
    client.force_login(user)

    response = client.post("/accounts/logout/")
    assert response.status_code == 302

    protected = client.get("/applications/")
    assert protected.status_code == 302  # no longer authenticated


# --- Protected pages ---

@pytest.mark.django_db
def test_applications_list_redirects_anonymous_to_login(client):
    response = client.get("/applications/")
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_applications_create_redirects_anonymous_to_login(client):
    response = client.get("/applications/new/")
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


# --- Password reset ---

@pytest.mark.django_db
def test_password_reset_page_loads(client):
    response = client.get("/accounts/password-reset/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_password_reset_sends_email_for_existing_user(client, mailoutbox):
    User.objects.create_user(email="forgetful@example.com", password="oldpass123")
    response = client.post("/accounts/password-reset/", {"email": "forgetful@example.com"})
    assert response.status_code == 302
    assert response.url == "/accounts/password-reset/done/"

    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["forgetful@example.com"]
    assert "/accounts/reset/" in mailoutbox[0].body


@pytest.mark.django_db
def test_password_reset_does_not_reveal_whether_email_exists(client, mailoutbox):
    # Same response whether or not the email is registered - doesn't leak
    # which emails have accounts.
    response = client.post("/accounts/password-reset/", {"email": "nobody-at-all@example.com"})
    assert response.status_code == 302
    assert response.url == "/accounts/password-reset/done/"
    assert len(mailoutbox) == 0  # no user to email, but response looks identical


@pytest.mark.django_db
def test_password_reset_confirm_with_valid_link_changes_password(client):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    user = User.objects.create_user(email="resetme@example.com", password="oldpass123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    # Django's PasswordResetConfirmView requires visiting the link once (GET)
    # first, which swaps the token for a session-stored one-time-use token -
    # this is Django's own protection against the token leaking via Referer
    # headers/browser history.
    initial_url = f"/accounts/reset/{uid}/{token}/"
    get_response = client.get(initial_url, follow=True)
    assert get_response.status_code == 200

    post_response = client.post(get_response.redirect_chain[-1][0], {
        "new_password1": "BrandNewPass456!",
        "new_password2": "BrandNewPass456!",
    })
    assert post_response.status_code == 302
    assert post_response.url == "/accounts/reset/done/"

    user.refresh_from_db()
    assert user.check_password("BrandNewPass456!")
    assert not user.check_password("oldpass123")


@pytest.mark.django_db
def test_password_reset_confirm_with_invalid_token_rejected(client):
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    user = User.objects.create_user(email="resetme2@example.com", password="oldpass123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))

    response = client.get(f"/accounts/reset/{uid}/not-a-real-token/", follow=True)
    assert b"Link expired" in response.content

    user.refresh_from_db()
    assert user.check_password("oldpass123")  # unchanged


# --- EmailOTP model ---

from apps.accounts.models import EmailOTP  # noqa: E402
from apps.accounts.otp_service import (  # noqa: E402
    ResendCooldownError,
    ResendLimitExceeded,
    resend_registration_otp,
    send_registration_otp,
    verify_registration_otp,
)


@pytest.fixture
def inactive_user(db):
    return User.objects.create_user(
        email="pending@example.com", password="pass12345", is_active=False
    )


@pytest.mark.django_db
def test_otp_code_is_six_digits_and_not_stored_in_plain_text(inactive_user):
    otp, code = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    assert len(code) == 6
    assert code.isdigit()
    assert otp.hashed_code != code


@pytest.mark.django_db
def test_otp_correct_code_verifies_once_then_rejects_reuse(inactive_user):
    otp, code = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    assert otp.verify(code) is True
    assert otp.verify(code) is False  # already used


@pytest.mark.django_db
def test_otp_wrong_code_is_rejected_and_counted(inactive_user):
    otp, code = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    assert otp.verify("000000") is False
    otp.refresh_from_db()
    assert otp.attempts == 1
    assert otp.is_used is False


@pytest.mark.django_db
def test_otp_locks_out_after_max_attempts(inactive_user):
    otp, code = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    for _ in range(EmailOTP.MAX_ATTEMPTS):
        otp.verify("000000")
    assert otp.is_locked is True
    # even the correct code is now rejected - prevents unlimited brute force
    assert otp.verify(code) is False


@pytest.mark.django_db
def test_otp_expired_code_is_rejected(inactive_user):
    otp, code = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    otp.expires_at = timezone.now() - timezone.timedelta(seconds=1)
    otp.save(update_fields=["expires_at"])
    assert otp.verify(code) is False


@pytest.mark.django_db
def test_issuing_new_otp_invalidates_previous_unused_one(inactive_user):
    otp1, code1 = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    otp2, code2 = EmailOTP.issue(inactive_user, EmailOTP.Purpose.REGISTRATION)
    otp1.refresh_from_db()
    assert otp1.is_used is True
    assert otp1.verify(code1) is False
    assert otp2.verify(code2) is True


# --- otp_service ---

@pytest.mark.django_db
def test_send_registration_otp_emails_the_code(inactive_user, mailoutbox):
    send_registration_otp(inactive_user)
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [inactive_user.email]


@pytest.mark.django_db
def test_verify_registration_otp_activates_user(inactive_user, mailoutbox):
    otp = send_registration_otp(inactive_user)
    code = re.search(r"\d{6}", mailoutbox[0].body).group()

    assert verify_registration_otp(inactive_user, code) is True
    inactive_user.refresh_from_db()
    assert inactive_user.is_active is True


@pytest.mark.django_db
def test_verify_registration_otp_with_wrong_code_does_not_activate(inactive_user):
    send_registration_otp(inactive_user)
    assert verify_registration_otp(inactive_user, "000000") is False
    inactive_user.refresh_from_db()
    assert inactive_user.is_active is False


@pytest.mark.django_db
def test_resend_otp_respects_cooldown(inactive_user):
    send_registration_otp(inactive_user)
    with pytest.raises(ResendCooldownError):
        resend_registration_otp(inactive_user)


@pytest.mark.django_db
def test_resend_otp_enforces_max_resends(inactive_user):
    otp = send_registration_otp(inactive_user)
    for i in range(EmailOTP.MAX_RESENDS):
        otp.created_at = timezone.now() - timezone.timedelta(seconds=EmailOTP.RESEND_COOLDOWN_SECONDS + 1)
        otp.save(update_fields=["created_at"])
        otp = resend_registration_otp(inactive_user)
    otp.created_at = timezone.now() - timezone.timedelta(seconds=EmailOTP.RESEND_COOLDOWN_SECONDS + 1)
    otp.save(update_fields=["created_at"])
    with pytest.raises(ResendLimitExceeded):
        resend_registration_otp(inactive_user)


# --- OTP views ---

@pytest.mark.django_db
def test_verify_otp_page_requires_pending_registration_session(client):
    # Directly visiting the verify page without having just registered
    # (no session key set) redirects away rather than showing a form.
    response = client.get("/accounts/verify-otp/")
    assert response.status_code == 302
    assert response.url == "/accounts/register/"


@pytest.mark.django_db
def test_full_registration_and_verification_flow_logs_user_in(client, mailoutbox):
    client.post("/accounts/register/", {
        "email": "flowtest@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    code = re.search(r"\d{6}", mailoutbox[0].body).group()

    response = client.post("/accounts/verify-otp/", {"code": code})
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"

    # now logged in
    dashboard = client.get("/applications/dashboard/")
    assert dashboard.status_code == 200

    user = User.objects.get(email="flowtest@example.com")
    assert user.is_active is True


@pytest.mark.django_db
def test_verify_otp_view_rejects_wrong_code(client, mailoutbox):
    client.post("/accounts/register/", {
        "email": "wrongcode@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    response = client.post("/accounts/verify-otp/", {"code": "000000"})
    assert response.status_code == 200  # redisplays form with an error
    assert b"incorrect" in response.content.lower()

    user = User.objects.get(email="wrongcode@example.com")
    assert user.is_active is False


@pytest.mark.django_db
def test_resend_otp_view_sends_another_email(client, mailoutbox):
    client.post("/accounts/register/", {
        "email": "resendtest@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    assert len(mailoutbox) == 1

    user = User.objects.get(email="resendtest@example.com")
    otp = EmailOTP.objects.get(user=user, is_used=False)
    otp.created_at = timezone.now() - timezone.timedelta(seconds=EmailOTP.RESEND_COOLDOWN_SECONDS + 1)
    otp.save(update_fields=["created_at"])

    response = client.post("/accounts/resend-otp/")
    assert response.status_code == 200
    assert len(mailoutbox) == 2


@pytest.mark.django_db
def test_inactive_user_cannot_log_in_with_correct_password(client, inactive_user):
    response = client.post("/accounts/login/", {
        "username": inactive_user.email,
        "password": "pass12345",
    })
    assert response.status_code == 200  # redisplays form, not logged in
    protected = client.get("/applications/")
    assert protected.status_code == 302  # still not authenticated


# --- Email failure handling (OTP) ---

from unittest.mock import patch  # noqa: E402

from apps.accounts.otp_service import OTPEmailDeliveryError  # noqa: E402


@pytest.mark.django_db
def test_registration_rolls_back_user_if_otp_email_fails(client):
    with patch("apps.accounts.otp_service.send_mail", side_effect=OSError("smtp down")):
        response = client.post("/accounts/register/", {
            "email": "emailwillfail@example.com",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })
    assert response.status_code == 200  # redisplays the form, no redirect
    assert b"try again shortly" in response.content
    # no orphaned/half-registered account left behind
    assert not User.objects.filter(email="emailwillfail@example.com").exists()


@pytest.mark.django_db
def test_registration_does_not_falsely_claim_success_on_email_failure(client):
    with patch("apps.accounts.otp_service.send_mail", side_effect=OSError("smtp down")):
        response = client.post("/accounts/register/", {
            "email": "nofalseclaim@example.com",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })
    # never redirected to the verify-otp page, which would imply a code was sent
    assert response.status_code == 200
    assert response.wsgi_request.path == "/accounts/register/"


@pytest.mark.django_db
def test_resend_otp_shows_error_without_claiming_success_on_email_failure(client):
    client.post("/accounts/register/", {
        "email": "resendwillfail@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    user = User.objects.get(email="resendwillfail@example.com")
    otp = EmailOTP.objects.get(user=user, is_used=False)
    otp.created_at = timezone.now() - timezone.timedelta(seconds=EmailOTP.RESEND_COOLDOWN_SECONDS + 1)
    otp.save(update_fields=["created_at"])

    with patch("apps.accounts.otp_service.send_mail", side_effect=OSError("smtp down")):
        response = client.post("/accounts/resend-otp/")

    assert response.status_code == 200
    assert b"try again shortly" in response.content
    assert b"new code has been sent" not in response.content.lower()


@pytest.mark.django_db
def test_otp_email_failure_is_logged_without_exposing_the_code(client, caplog):
    import logging
    caplog.set_level(logging.ERROR, logger="apps.accounts.otp_service")

    with patch("apps.accounts.otp_service.send_mail", side_effect=OSError("smtp down")):
        client.post("/accounts/register/", {
            "email": "loggingcheck@example.com",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })

    assert len(caplog.records) == 1
    log_text = caplog.records[0].getMessage()
    assert "smtp down" in log_text  # the technical exception is logged
    assert "loggingcheck@example.com" not in log_text  # but not the user's email
    # and definitely never a 6-digit code anywhere in the log line
    assert not re.search(r"\b\d{6}\b", log_text)


@pytest.mark.django_db
def test_otp_security_controls_unaffected_by_email_error_handling(client):
    # Expiry, attempts, and resend limits still work exactly as before -
    # this change only adds a new failure path, it doesn't touch any of
    # the existing EmailOTP security logic.
    client.post("/accounts/register/", {
        "email": "stillsecure@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    user = User.objects.get(email="stillsecure@example.com")
    otp = EmailOTP.objects.get(user=user, is_used=False)

    for _ in range(EmailOTP.MAX_ATTEMPTS):
        client.post("/accounts/verify-otp/", {"code": "000000"})
    otp.refresh_from_db()
    assert otp.is_locked is True
    user.refresh_from_db()
    assert user.is_active is False


# --- Email failure handling (password reset) ---

from apps.accounts.forms import PasswordResetDeliveryError  # noqa: E402


@pytest.mark.django_db
def test_password_reset_still_succeeds_even_with_a_broken_site_id(client, settings, mailoutbox):
    """
    EmailPasswordResetView now builds the reset link's domain from
    settings.SITE_DOMAIN directly (domain_override), never calling
    get_current_site() - so a misconfigured SITE_ID (no matching Site row)
    can no longer break this flow at all. This replaces the old
    test_password_reset_shows_error_when_site_lookup_fails, which asserted
    the opposite (that a bad SITE_ID produced a safe error) because that
    failure mode existed before this fix and no longer can.
    """
    User.objects.create_user(email="resetsitefail@example.com", password="pass12345")
    settings.SITE_ID = 999999  # no matching Site row - would have broken get_current_site()

    response = client.post("/accounts/password-reset/", {"email": "resetsitefail@example.com"})

    assert response.status_code == 302
    assert response.url == "/accounts/password-reset/done/"
    assert len(mailoutbox) == 1


@pytest.mark.django_db
def test_password_reset_behavior_consistent_for_real_and_fake_email_with_broken_site_id(client, settings):
    # Must still behave identically whether or not the submitted email
    # matches a real account, even with a broken SITE_ID - otherwise this
    # would become an account-enumeration side channel.
    User.objects.create_user(email="realaccount@example.com", password="pass12345")
    settings.SITE_ID = 999999

    resp_real = client.post("/accounts/password-reset/", {"email": "realaccount@example.com"})
    resp_fake = client.post("/accounts/password-reset/", {"email": "doesnotexist@example.com"})

    assert resp_real.status_code == resp_fake.status_code == 302
    assert resp_real.url == resp_fake.url == "/accounts/password-reset/done/"


@pytest.mark.django_db
def test_password_reset_per_recipient_smtp_failure_still_shows_success_page(client, mailoutbox):
    """
    Deliberately NOT changed by this fix: Django's own PasswordResetForm
    already catches a per-recipient SMTP failure internally and still shows
    the normal "check your email" page - changing this would create a real
    account-enumeration side channel (an attacker could tell a real account
    from a fake one by whether an error appears). We only fixed the
    non-user-specific failure path (Site lookup) above.
    """
    User.objects.create_user(email="smtpfailstillok@example.com", password="pass12345")

    with patch(
        "django.core.mail.message.EmailMessage.send",
        side_effect=OSError("smtp down"),
    ):
        response = client.post("/accounts/password-reset/", {"email": "smtpfailstillok@example.com"})

    assert response.status_code == 302
    assert response.url == "/accounts/password-reset/done/"
    assert len(mailoutbox) == 0  # nothing actually delivered, but the page looks identical to success


@pytest.mark.django_db
def test_password_reset_still_works_normally_after_fix(client, mailoutbox):
    User.objects.create_user(email="stillworks@example.com", password="pass12345")
    response = client.post("/accounts/password-reset/", {"email": "stillworks@example.com"})
    assert response.status_code == 302
    assert response.url == "/accounts/password-reset/done/"
    assert len(mailoutbox) == 1


# --- SendGridAPIEmailBackend (HTTPS API instead of SMTP) ---

from unittest.mock import MagicMock  # noqa: E402

from django.core.mail import EmailMessage  # noqa: E402

from apps.accounts.email_backends import SendGridAPIEmailBackend  # noqa: E402


def _make_message(**kwargs):
    defaults = {
        "subject": "Test subject",
        "body": "Test body",
        "from_email": "no-reply@careerpilot.example",
        "to": ["someone@example.com"],
    }
    defaults.update(kwargs)
    return EmailMessage(**defaults)


def test_sendgrid_backend_sends_via_https_api_not_smtp(settings):
    settings.SENDGRID_API_KEY = "fake-key-for-test"
    backend = SendGridAPIEmailBackend()

    with patch("apps.accounts.email_backends.requests.post") as mock_post:
        mock_post.return_value = MagicMock(status_code=202)
        sent = backend.send_messages([_make_message()])

    assert sent == 1
    mock_post.assert_called_once()
    call = mock_post.call_args
    assert call.args[0] == "https://api.sendgrid.com/v3/mail/send"
    assert call.kwargs["json"]["subject"] == "Test subject"
    assert call.kwargs["json"]["personalizations"][0]["to"] == [{"email": "someone@example.com"}]
    assert call.kwargs["headers"]["Authorization"] == "Bearer fake-key-for-test"
    assert call.kwargs["timeout"] == settings.EMAIL_TIMEOUT


def test_sendgrid_backend_raises_on_http_failure_so_existing_handling_catches_it(settings):
    """
    A real SendGrid API failure (bad key, rejected sender, etc.) must raise
    a normal exception - this is exactly what makes the existing
    OTPEmailDeliveryError / PasswordResetDeliveryError handling (which
    wraps "except Exception") work correctly with this backend, unlike the
    SMTP hang this backend replaces.
    """
    import requests

    settings.SENDGRID_API_KEY = "fake-key-for-test"
    backend = SendGridAPIEmailBackend()

    response = MagicMock(status_code=401)
    response.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")

    with patch("apps.accounts.email_backends.requests.post", return_value=response):
        with pytest.raises(requests.HTTPError):
            backend.send_messages([_make_message()])


def test_sendgrid_backend_fail_silently_suppresses_the_exception(settings):
    import requests

    settings.SENDGRID_API_KEY = "fake-key-for-test"
    backend = SendGridAPIEmailBackend(fail_silently=True)

    response = MagicMock(status_code=401)
    response.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")

    with patch("apps.accounts.email_backends.requests.post", return_value=response):
        sent = backend.send_messages([_make_message()])

    assert sent == 0


def test_sendgrid_backend_never_logs_the_api_key(settings, caplog):
    import requests

    settings.SENDGRID_API_KEY = "super-secret-key-value"
    backend = SendGridAPIEmailBackend()

    response = MagicMock(status_code=401)
    response.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")

    with patch("apps.accounts.email_backends.requests.post", return_value=response):
        with pytest.raises(requests.HTTPError):
            backend.send_messages([_make_message()])

    assert "super-secret-key-value" not in caplog.text


def test_sendgrid_backend_logs_status_and_redacted_body(settings, caplog):
    """
    The diagnostic logging must capture enough to distinguish sender-
    verification failures from other 403/401 causes (status + body), while
    never leaking an email address that happens to appear in SendGrid's own
    error text (e.g. a malformed-recipient validation message).
    """
    import logging

    import requests

    settings.SENDGRID_API_KEY = "fake-key-for-test"
    backend = SendGridAPIEmailBackend()

    response = MagicMock(status_code=403)
    response.text = (
        '{"errors": [{"message": "does not match a verified Sender Identity. '
        'The attempted sender was leaked@example.com", "field": "from"}]}'
    )
    response.raise_for_status.side_effect = requests.HTTPError(
        "403 Client Error: Forbidden", response=response
    )

    with caplog.at_level(logging.ERROR):
        with patch("apps.accounts.email_backends.requests.post", return_value=response):
            with pytest.raises(requests.HTTPError):
                backend.send_messages([_make_message()])

    assert "status=403" in caplog.text
    assert "verified Sender Identity" in caplog.text  # the diagnostic signal we need
    assert "leaked@example.com" not in caplog.text  # redacted despite being in SendGrid's own body
    assert "[redacted-email]" in caplog.text
    assert "fake-key-for-test" not in caplog.text


def test_sendgrid_backend_logging_handles_connection_error_with_no_response():
    """A connection-level failure (no HTTP response at all) must not crash
    the error-logging path itself - exc.response is None in that case."""
    import requests

    backend = SendGridAPIEmailBackend()

    with patch(
        "apps.accounts.email_backends.requests.post",
        side_effect=requests.ConnectionError("connection refused"),
    ):
        with pytest.raises(requests.ConnectionError):
            backend.send_messages([_make_message()])


def test_sendgrid_backend_redacts_body_truncates_to_500_chars():
    from apps.accounts.email_backends import _redact_sendgrid_body

    long_body = "x" * 600
    assert len(_redact_sendgrid_body(long_body)) == 500

    redacted = _redact_sendgrid_body("contact someone@example.com for help")
    assert "someone@example.com" not in redacted
    assert "[redacted-email]" in redacted


# --- Site domain (password-reset link domain) ---

def test_site_domain_env_var_defaults_to_localhost_when_unset(monkeypatch):
    """
    Confirms SITE_DOMAIN's default - used for local dev when no env var is
    set - independently of whatever `django.conf.settings.SITE_DOMAIN` was
    already resolved to at process start (which would wrongly reflect this
    sandbox's own real environment if it happened to have SITE_DOMAIN set).
    """
    import environ

    monkeypatch.delenv("SITE_DOMAIN", raising=False)
    env = environ.Env()
    assert env.str("SITE_DOMAIN", default="localhost:8000") == "localhost:8000"


@pytest.mark.django_db(transaction=True)
def test_0003_migration_applies_and_reverses_site_domain(settings):
    """
    Runs the actual accounts.0003_set_site_domain migration forward, then
    reverses it, through Django's MigrationExecutor - not by calling its
    RunPython functions directly - so this proves the migration framework
    itself invokes it correctly (correct app state, correct dependency
    ordering), not just that the function's own logic works in isolation.
    The reverse operation is RunPython.noop, so reversing must leave the
    domain set by the forward operation untouched.
    """
    from django.contrib.sites.models import Site
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    settings.SITE_DOMAIN = "careerpilot-ai-m4d2.onrender.com"

    executor = MigrationExecutor(connection)
    # Snapshot the full target state (every app's leaf migration) before
    # moving anything, so cleanup can restore the complete original graph -
    # not just this one app - regardless of what other apps' migrations
    # already did or didn't apply in this test run.
    original_targets = executor.loader.graph.leaf_nodes()

    before = [("accounts", "0002_emailotp")]
    after = [("accounts", "0003_set_site_domain")]

    try:
        executor.migrate(before)
        executor.loader.build_graph()
        executor.migrate(after)

        site = Site.objects.get(pk=settings.SITE_ID)
        assert site.domain == "careerpilot-ai-m4d2.onrender.com"
        assert site.name == "CareerPilot AI"

        # Reversing is a no-op: it must leave the configured domain in
        # place rather than guessing a prior value (see the migration's
        # own comment on why - production's actual prior Site row was
        # never directly verified).
        executor.loader.build_graph()
        executor.migrate(before)
        site.refresh_from_db()
        assert site.domain == "careerpilot-ai-m4d2.onrender.com"
        assert site.name == "CareerPilot AI"
    finally:
        # Restore the complete original migration graph state (all apps),
        # not just accounts, so later tests see the normal fully-migrated
        # database regardless of what this test moved.
        executor.loader.build_graph()
        executor.migrate(original_targets)


@pytest.mark.django_db
def test_password_reset_email_uses_configured_site_domain(settings, client, mailoutbox):
    """
    End-to-end: once SITE_DOMAIN is applied to the Site row (as the real
    migration does), a password-reset email's link domain matches it -
    not example.com. Calls the migration's own forward function directly
    here (not via MigrationExecutor) since this test isn't verifying the
    migration framework's wiring - it's verifying that the rest of the
    password-reset flow (token generation, email template) correctly
    reflects whatever the Site row says, unchanged.
    """
    settings.SITE_DOMAIN = "careerpilot-ai-m4d2.onrender.com"
    _apply_site_domain_migration(settings.SITE_DOMAIN)

    User.objects.create_user(email="sitecheck@example.com", password="pass12345")
    client.post("/accounts/password-reset/", {"email": "sitecheck@example.com"})

    assert len(mailoutbox) == 1
    assert "careerpilot-ai-m4d2.onrender.com" in mailoutbox[0].body
    assert "example.com" not in mailoutbox[0].body


@pytest.mark.django_db
def test_password_reset_email_uses_production_domain_even_when_site_row_is_stale(
    settings, client, mailoutbox
):
    """
    This is the actual regression test for the reported production bug:
    a real user requested a password reset from the live site and received
    a reset link pointing at localhost:8000. Root cause: the reset link's
    domain previously came from the Sites-framework database row, which is
    only ever written by a one-time data migration
    (accounts/migrations/0003_set_site_domain.py) - if that migration first
    ran before SITE_DOMAIN was correctly set in the environment (or the
    production database was recreated at such a moment), the row is stuck
    with the wrong domain forever, since migrations don't re-run.

    Here SITE_DOMAIN is set correctly (as it is in production, per
    render.yaml), but the Site row is deliberately left pointing at
    "localhost:8000" - simulating exactly that stale-migration scenario.
    The fix (EmailPasswordResetView passing domain_override=settings.
    SITE_DOMAIN) must produce the correct domain regardless of what the
    Site row says.
    """
    settings.SITE_DOMAIN = "careerpilot-ai-m4d2.onrender.com"
    _apply_site_domain_migration("localhost:8000")  # stale/never-fixed row

    User.objects.create_user(email="stalerow@example.com", password="pass12345")
    client.post("/accounts/password-reset/", {"email": "stalerow@example.com"})

    assert len(mailoutbox) == 1
    assert "careerpilot-ai-m4d2.onrender.com" in mailoutbox[0].body
    assert "localhost:8000" not in mailoutbox[0].body


@pytest.mark.django_db
def test_password_reset_email_uses_localhost_in_local_dev(settings, client, mailoutbox):
    """
    Confirms local development is unaffected by the fix: with SITE_DOMAIN
    left at its local-dev default (no env var set - see
    config/settings/base.py), the reset link still points at
    localhost:8000, exactly as before.
    """
    settings.SITE_DOMAIN = "localhost:8000"

    User.objects.create_user(email="localdev@example.com", password="pass12345")
    client.post("/accounts/password-reset/", {"email": "localdev@example.com"})

    assert len(mailoutbox) == 1
    assert "localhost:8000" in mailoutbox[0].body


def _apply_site_domain_migration(domain):
    """Mirrors accounts.0003_set_site_domain's forward operation, using the
    real (non-historical) Site model - fine here since this test isn't
    exercising the migration framework itself (see the MigrationExecutor
    test above for that)."""
    from django.contrib.sites.models import Site

    Site.objects.update_or_create(
        pk=1, defaults={"domain": domain, "name": "CareerPilot AI"},
    )
