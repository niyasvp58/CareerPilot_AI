import pytest


@pytest.mark.django_db
def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Phase 0 is wired up" in response.content


@pytest.mark.django_db
def test_ping_endpoint_returns_fragment(client):
    response = client.get("/ping/")
    assert response.status_code == 200
    assert b"Postgres + Django + HTMX" in response.content
