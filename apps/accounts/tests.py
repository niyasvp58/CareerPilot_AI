import pytest
from django.contrib.auth import get_user_model
from django.db.utils import IntegrityError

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
def test_register_creates_user_and_logs_in(client):
    response = client.post("/accounts/register/", {
        "email": "newuser@example.com",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    })
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"
    user = User.objects.get(email="newuser@example.com")
    assert user.check_password("StrongPass123!")

    # session should now be authenticated
    protected = client.get("/applications/")
    assert protected.status_code == 200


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
