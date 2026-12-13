import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_home_page_renders_landing_page_for_anonymous_user(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.content.count(b"<h1") == 1
    assert b'href="/accounts/register/"' in response.content
    assert b'href="/accounts/login/"' in response.content


@pytest.mark.django_db
def test_home_page_redirects_authenticated_user_to_dashboard(client):
    user = User.objects.create_user(email="seeker@example.com", password="pass12345")
    client.force_login(user)
    response = client.get("/")
    assert response.status_code == 302
    assert response.url == "/applications/dashboard/"


@pytest.mark.django_db
def test_ping_endpoint_returns_fragment(client):
    response = client.get("/ping/")
    assert response.status_code == 200
    assert b"Postgres + Django + HTMX" in response.content
