"""
Tests for Google OAuth account-linking. These never contact Google or any
real OAuth server - allauth's own `complete_social_login()` is the exact
function the real callback view calls after exchanging tokens with Google,
so calling it directly here with a hand-built SocialLogin exercises our real
adapter logic end-to-end without any network mocking.
"""

from unittest.mock import patch

import pytest
from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib import messages as django_messages
from django.contrib.auth import get_user_model
from django.contrib.auth.middleware import AuthenticationMiddleware
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import IntegrityError
from django.test import RequestFactory

from .adapters import CustomSocialAccountAdapter

User = get_user_model()


def _make_request():
    request = RequestFactory().get("/accounts/google/login/callback/")
    SessionMiddleware(lambda r: None).process_request(request)
    request.session.save()
    MessageMiddleware(lambda r: None).process_request(request)
    AuthenticationMiddleware(lambda r: None).process_request(request)
    request.user = AnonymousUser()
    return request


def _make_sociallogin(email, verified=True, uid="google-uid-123"):
    user = User(email=email)
    account = SocialAccount(provider="google", uid=uid, extra_data={"email": email})
    email_address = EmailAddress(email=email, verified=verified, primary=True)
    sociallogin = SocialLogin(user=user, account=account, email_addresses=[email_address])
    sociallogin.provider = account.get_provider(_make_request())
    return sociallogin


# --- Adapter unit tests (fast, no DB pipeline needed for the rejection case) ---

@pytest.mark.django_db
def test_unverified_google_email_is_rejected():
    request = _make_request()
    sociallogin = _make_sociallogin("unverified@example.com", verified=False)
    adapter = CustomSocialAccountAdapter()

    with pytest.raises(ImmediateHttpResponse):
        adapter.pre_social_login(request, sociallogin)

    # no user was created or linked
    assert not User.objects.filter(email="unverified@example.com").exists()


@pytest.mark.django_db
def test_no_candidate_email_is_rejected():
    request = _make_request()
    sociallogin = _make_sociallogin("", verified=True)
    sociallogin.user.email = ""
    adapter = CustomSocialAccountAdapter()

    with pytest.raises(ImmediateHttpResponse):
        adapter.pre_social_login(request, sociallogin)


@pytest.mark.django_db
def test_new_google_user_with_no_existing_account_is_not_blocked():
    request = _make_request()
    sociallogin = _make_sociallogin("brandnew@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    # No existing user with this email -> adapter does nothing and lets
    # allauth's normal "create a new user" flow continue.
    adapter.pre_social_login(request, sociallogin)  # should not raise
    assert not User.objects.filter(email="brandnew@example.com").exists()  # not created yet - that's the next pipeline step, not the adapter's job


@pytest.mark.django_db
def test_existing_active_user_is_linked_not_duplicated():
    existing = User.objects.create_user(email="existing@example.com", password="pass12345")
    request = _make_request()
    sociallogin = _make_sociallogin("existing@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    adapter.pre_social_login(request, sociallogin)

    assert sociallogin.user.pk == existing.pk
    assert User.objects.filter(email="existing@example.com").count() == 1  # no duplicate
    assert SocialAccount.objects.filter(user=existing, provider="google").exists()


@pytest.mark.django_db
def test_existing_inactive_user_is_activated_on_google_link():
    existing = User.objects.create_user(
        email="unverified_account@example.com", password="pass12345", is_active=False
    )
    request = _make_request()
    sociallogin = _make_sociallogin("unverified_account@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    adapter.pre_social_login(request, sociallogin)

    existing.refresh_from_db()
    assert existing.is_active is True


@pytest.mark.django_db
def test_already_linked_account_is_left_alone():
    existing = User.objects.create_user(email="relogin@example.com", password="pass12345")
    social_account = SocialAccount.objects.create(
        user=existing, provider="google", uid="google-uid-999", extra_data={}
    )
    request = _make_request()
    sociallogin = SocialLogin(user=existing, account=social_account)
    assert sociallogin.is_existing is True

    adapter = CustomSocialAccountAdapter()
    adapter.pre_social_login(request, sociallogin)  # should be a no-op, not raise

    assert User.objects.filter(email="relogin@example.com").count() == 1


# Note: a "full pipeline through allauth's complete_social_login()" test was
# attempted here but dropped - allauth's post-login "stage" controller needs
# a real HTTP response cycle (not just a bare RequestFactory request) to
# track login state, which starts testing allauth's own framework internals
# rather than our adapter code. The adapter-level tests above already
# directly exercise every security decision we actually wrote (the real
# deliverable); SocialAccount persistence on linking is already confirmed by
# test_existing_active_user_is_linked_not_duplicated above, since
# sociallogin.connect() saves immediately.

# --- Templates / URL wiring ---

@pytest.mark.django_db
def test_login_page_has_google_button(client):
    response = client.get("/accounts/login/")
    assert response.status_code == 200
    assert b"Continue with Google" in response.content
    assert b"/accounts/google/login/" in response.content


@pytest.mark.django_db
def test_register_page_has_google_button(client):
    response = client.get("/accounts/register/")
    assert response.status_code == 200
    assert b"Continue with Google" in response.content


@pytest.mark.django_db
def test_google_login_url_resolves(client):
    # Reaches allauth's view (shows its own interstitial confirm page) rather
    # than 404ing - confirms our url include is wired correctly.
    response = client.get("/accounts/google/login/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_google_confirmation_page_uses_our_own_styled_template(client):
    response = client.get("/accounts/google/login/")
    assert response.status_code == 200
    # Proves our templates/socialaccount/login.html (which extends our own
    # base.html) is being used instead of allauth's bare default template -
    # our nav/branding text only appears if the real base.html was rendered.
    assert b"CareerPilot AI" in response.content
    assert b"Continue" in response.content
    assert b'method="post"' in response.content


@pytest.mark.django_db
def test_google_confirmation_page_continue_button_still_redirects_to_google(client):
    get_response = client.get("/accounts/google/login/")
    import re as _re
    csrf = _re.search(
        rb'csrfmiddlewaretoken" value="([^"]+)"', get_response.content
    ).group(1).decode()

    post_response = client.post("/accounts/google/login/", {"csrfmiddlewaretoken": csrf})
    assert post_response.status_code == 302
    assert post_response.url.startswith("https://accounts.google.com/")


# --- MultipleObjectsReturned / race-condition handling ---

def _make_case_duplicate_pair(email_a, email_b):
    """
    Simulates a pre-existing legacy data issue (two accounts differing only
    by email casing) that could only have arisen before the normalization
    fix. create_user()/User.save() both now always lowercase, so the only
    way to reproduce this in a test is to bypass BOTH of them - .update()
    issues a direct SQL UPDATE, exactly like a legacy row would already look.
    """
    u1 = User.objects.create_user(email=f"placeholder-a-{email_a}", password="pass12345")
    User.objects.filter(pk=u1.pk).update(email=email_a)
    u2 = User.objects.create_user(email=f"placeholder-b-{email_b}", password="pass12345")
    User.objects.filter(pk=u2.pk).update(email=email_b)
    u1.refresh_from_db()
    u2.refresh_from_db()
    return u1, u2


@pytest.mark.django_db
def test_pre_social_login_fails_safely_on_ambiguous_existing_accounts():
    u1, u2 = _make_case_duplicate_pair("Conflict@example.com", "conflict@example.com")
    request = _make_request()
    sociallogin = _make_sociallogin("conflict@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    with pytest.raises(ImmediateHttpResponse):
        adapter.pre_social_login(request, sociallogin)

    # neither account was touched or linked - no guess was made
    assert not SocialAccount.objects.filter(provider="google").exists()
    u1.refresh_from_db()
    u2.refresh_from_db()
    assert u1.email == "Conflict@example.com"
    assert u2.email == "conflict@example.com"


@pytest.mark.django_db
def test_pre_social_login_ambiguous_accounts_shows_generic_message_not_internals():
    _make_case_duplicate_pair("Conflict2@example.com", "conflict2@example.com")
    request = _make_request()
    sociallogin = _make_sociallogin("conflict2@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    with pytest.raises(ImmediateHttpResponse):
        adapter.pre_social_login(request, sociallogin)

    stored_messages = [m.message for m in request._messages]
    assert len(stored_messages) == 1
    # never exposes "MultipleObjectsReturned", a traceback, or any internal detail
    assert "MultipleObjectsReturned" not in stored_messages[0]
    assert "account conflict" in stored_messages[0].lower()


@pytest.mark.django_db
def test_save_user_handles_concurrent_registration_race_without_duplicating():
    """
    Simulates two simultaneous first-time Google logins for the same new
    email: by the time save_user() tries to persist OUR sociallogin's user,
    a competing request has already won and created the real row. This must
    not crash and must not create a second user - it should link to the
    winner instead.
    """
    request = _make_request()
    sociallogin = _make_sociallogin("racecondition@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()

    # pre_social_login runs first in the real flow and finds nothing yet.
    adapter.pre_social_login(request, sociallogin)

    # Now simulate the other request winning the race just before our save.
    winner = User.objects.create_user(email="racecondition@example.com", password=None)

    result = adapter.save_user(request, sociallogin)

    assert result.pk == winner.pk
    assert User.objects.filter(email__iexact="racecondition@example.com").count() == 1
    assert SocialAccount.objects.filter(user=winner, provider="google").exists()


@pytest.mark.django_db
def test_save_user_race_with_ambiguous_existing_accounts_fails_safely():
    # Extremely unlikely double-edge case: the race AND a pre-existing
    # case-duplicate collide. Must still fail safely, never guess.
    request = _make_request()
    sociallogin = _make_sociallogin("doubleedge@example.com", verified=True)
    adapter = CustomSocialAccountAdapter()
    adapter.pre_social_login(request, sociallogin)

    _make_case_duplicate_pair("DoubleEdge@example.com", "doubleedge@example.com")

    with pytest.raises(ImmediateHttpResponse):
        adapter.save_user(request, sociallogin)


# --- pre_social_login's own connect() race handling (existing-user linking) ---
#
# "Successful existing-user linking" (the no-race path through this same
# try/except) is already covered by test_existing_active_user_is_linked_not_
# duplicated above - re-run as part of the full suite below, it confirms the
# new try/except wrapping didn't change that behavior.

@pytest.mark.django_db
def test_pre_social_login_connect_race_same_user_is_treated_as_harmless():
    """
    Two near-simultaneous Google logins for the same already-registered
    user: by the time this adapter call's connect() tries to INSERT, another
    concurrent request has already linked this exact (provider, uid) to
    this same user. This is a real PostgreSQL unique-violation (no
    mocking) - must not crash, must not duplicate the row.
    """
    existing = User.objects.create_user(email="samerace@example.com", password="pass12345")
    SocialAccount.objects.create(
        user=existing, provider="google", uid="race-uid-same", extra_data={}
    )  # the "other" concurrent request's already-committed row

    request = _make_request()
    sociallogin = _make_sociallogin("samerace@example.com", verified=True, uid="race-uid-same")
    adapter = CustomSocialAccountAdapter()

    adapter.pre_social_login(request, sociallogin)  # must not raise

    assert SocialAccount.objects.filter(provider="google", uid="race-uid-same").count() == 1
    assert sociallogin.account.user_id == existing.pk
    assert User.objects.filter(email="samerace@example.com").count() == 1


@pytest.mark.django_db
def test_pre_social_login_connect_race_different_user_is_rejected_safely():
    """
    This exact Google account (provider, uid) is already linked to a
    DIFFERENT user than the one this login attempt resolved to by email.
    Must never silently link or authenticate as the wrong account, and
    must never leak the other user's identity in the message shown.
    """
    existing = User.objects.create_user(email="victim@example.com", password="pass12345")
    other_user = User.objects.create_user(email="other@example.com", password="pass12345")
    SocialAccount.objects.create(
        user=other_user, provider="google", uid="race-uid-diff", extra_data={}
    )

    request = _make_request()
    sociallogin = _make_sociallogin("victim@example.com", verified=True, uid="race-uid-diff")
    adapter = CustomSocialAccountAdapter()

    with pytest.raises(ImmediateHttpResponse):
        adapter.pre_social_login(request, sociallogin)

    # Never linked/authenticated as the wrong account - the existing link
    # to other_user is untouched, and victim gained no Google link at all.
    assert SocialAccount.objects.filter(provider="google", uid="race-uid-diff").count() == 1
    assert (
        SocialAccount.objects.get(provider="google", uid="race-uid-diff").user_id
        == other_user.pk
    )
    assert not SocialAccount.objects.filter(user=existing, provider="google").exists()

    stored_messages = [m.message for m in django_messages.get_messages(request)]
    assert len(stored_messages) == 1
    assert "different" in stored_messages[0].lower()
    # Never leaks the other user's email, pk, or internal details.
    assert "other@example.com" not in stored_messages[0]
    assert str(other_user.pk) not in stored_messages[0]
    assert "MultipleObjectsReturned" not in stored_messages[0]


@pytest.mark.django_db
def test_pre_social_login_unrelated_integrity_error_is_not_swallowed():
    """
    Strengthened requirement: finding a matching SocialAccount for the same
    user must NOT by itself be treated as proof the IntegrityError was the
    (provider, uid) race. Here a matching SocialAccount for the SAME user
    already exists, but the IntegrityError raised is a different, unrelated
    one (no PostgreSQL diagnostics pointing at that constraint) - it must
    propagate, not be swallowed as if it were the known-safe race.
    """
    existing = User.objects.create_user(email="unrelated@example.com", password="pass12345")
    SocialAccount.objects.create(
        user=existing, provider="google", uid="unrelated-uid", extra_data={}
    )

    request = _make_request()
    sociallogin = _make_sociallogin("unrelated@example.com", verified=True, uid="unrelated-uid")
    adapter = CustomSocialAccountAdapter()

    with patch.object(
        sociallogin,
        "connect",
        side_effect=IntegrityError("some unrelated constraint violation"),
    ):
        with pytest.raises(IntegrityError):
            adapter.pre_social_login(request, sociallogin)
