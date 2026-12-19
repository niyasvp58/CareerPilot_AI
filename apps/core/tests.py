import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import Client, override_settings
from django.urls import path

User = get_user_model()


def _raise_403(request):
    raise PermissionDenied("test forced 403")


def _raise_500(request):
    raise Exception("test forced 500")


def _ok(request):
    return HttpResponse("ok")


# A throwaway urlconf used only by the error-page tests below, so they can
# exercise Django's real 403/500 handlers without adding any such view to
# the actual application. Includes the real app URLs too, since base.html
# itself links to accounts:login/register - the same URLs any real 403/500
# triggered from within the real app would have available.
from config.urls import urlpatterns as _real_urlpatterns  # noqa: E402

urlpatterns = [
    path("force-403/", _raise_403),
    path("force-500/", _raise_500),
    path("force-200/", _ok),
    *_real_urlpatterns,
]


@pytest.mark.django_db
def test_home_page_renders_landing_page_for_anonymous_user(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.content.count(b"<h1") == 1
    assert b'href="/accounts/register/"' in response.content
    assert b'href="/accounts/login/"' in response.content


# --- Logo navigation (shared header, every page) ---

@pytest.mark.django_db
def test_logo_links_to_home_on_anonymous_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b'<a href="/"' in response.content
    assert b'>CareerPilot AI</a>' in response.content


@pytest.mark.django_db
def test_logo_links_to_home_on_authenticated_dashboard_page(client):
    user = User.objects.create_user(email="seeker@example.com", password="pass12345")
    client.force_login(user)
    response = client.get("/applications/dashboard/")
    assert response.status_code == 200
    assert b'<a href="/"' in response.content
    assert b'>CareerPilot AI</a>' in response.content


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


# --- Health-check endpoint ---

@pytest.mark.django_db
def test_health_endpoint_returns_200_when_database_is_reachable(client):
    response = client.get("/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_health_endpoint_returns_503_when_database_check_fails(client, monkeypatch):
    from django.db import connection

    def _broken_cursor(*args, **kwargs):
        raise Exception("super secret connection string leaked here")

    monkeypatch.setattr(connection, "cursor", _broken_cursor)

    response = client.get("/health/")

    assert response.status_code == 503
    assert response.json() == {"status": "error"}


@pytest.mark.django_db
def test_health_endpoint_error_response_does_not_expose_exception_details(client, monkeypatch):
    from django.db import connection

    def _broken_cursor(*args, **kwargs):
        raise Exception("super secret connection string leaked here")

    monkeypatch.setattr(connection, "cursor", _broken_cursor)

    response = client.get("/health/")

    assert b"super secret connection string" not in response.content


@pytest.mark.django_db
def test_ping_endpoint_unaffected_by_health_endpoint(client):
    response = client.get("/ping/")
    assert response.status_code == 200
    assert b"Postgres + Django + HTMX" in response.content


# --- Custom error pages (403/404/500) ---

@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_404_response_renders_custom_404_page(client):
    response = client.get("/this-page-does-not-exist/")
    assert response.status_code == 404
    assert b"Page not found" in response.content
    assert b"Error 404" in response.content


@pytest.mark.django_db
@override_settings(DEBUG=False, ROOT_URLCONF="apps.core.tests")
def test_403_response_renders_custom_403_page(client):
    response = client.get("/force-403/")
    assert response.status_code == 403
    assert b"Access denied" in response.content
    assert b"Error 403" in response.content


@pytest.mark.django_db
@override_settings(DEBUG=False, ROOT_URLCONF="apps.core.tests")
def test_500_response_renders_custom_500_page(client):
    error_client = Client(raise_request_exception=False)
    response = error_client.get("/force-500/")
    assert response.status_code == 500
    assert b"Something went wrong" in response.content
    assert b"Error 500" in response.content


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_404_page_renders_without_authenticated_user_context(client):
    # Confirms the error page doesn't assume request.user is set to a real
    # user - anonymous is the default for every error path.
    response = client.get("/this-page-does-not-exist/")
    assert response.status_code == 404
    assert b"Log in" in response.content


def test_500_template_renders_with_no_context_at_all():
    # Mirrors exactly how Django's server_error() view calls it: no
    # context, no request - this is what the 500 handler actually does.
    from django.template import loader

    template = loader.get_template("500.html")
    html = template.render()
    assert "Something went wrong" in html
