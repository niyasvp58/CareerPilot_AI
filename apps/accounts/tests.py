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
