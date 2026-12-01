import pytest
from django.contrib.auth import get_user_model

from .models import Application

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="seeker@example.com", password="pass12345")


@pytest.mark.django_db
def test_create_application_defaults_to_saved_status(user):
    app = Application.objects.create(
        user=user, company="Acme", job_title="Backend Engineer"
    )
    assert app.status == Application.Status.SAVED
    assert str(app) == "Backend Engineer @ Acme"


@pytest.mark.django_db
def test_applications_ordered_newest_first(user):
    first = Application.objects.create(user=user, company="A", job_title="Role A")
    second = Application.objects.create(user=user, company="B", job_title="Role B")
    assert list(Application.objects.all()) == [second, first]


@pytest.mark.django_db
def test_application_deleted_when_user_deleted(user):
    Application.objects.create(user=user, company="Acme", job_title="Role")
    user.delete()
    assert Application.objects.count() == 0


@pytest.mark.django_db
def test_status_choices_are_restricted(user):
    valid_values = {choice.value for choice in Application.Status}
    assert valid_values == {"SAVED", "APPLIED", "INTERVIEW", "OFFER", "REJECTED"}


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="pass12345")


@pytest.mark.django_db
def test_list_view_requires_login(client):
    response = client.get("/applications/")
    assert response.status_code == 302  # redirected to login


@pytest.mark.django_db
def test_list_view_only_shows_own_applications(client, user, other_user):
    Application.objects.create(user=user, company="Mine", job_title="A")
    Application.objects.create(user=other_user, company="Theirs", job_title="B")

    client.force_login(user)
    response = client.get("/applications/")

    assert response.status_code == 200
    assert b"Mine" in response.content
    assert b"Theirs" not in response.content


@pytest.mark.django_db
def test_create_application_via_post(client, user):
    client.force_login(user)
    response = client.post(
        "/applications/new/",
        {
            "company": "Acme",
            "job_title": "Engineer",
            "job_description": "Build things",
            "application_date": "",
            "status": "SAVED",
        },
    )
    assert response.status_code == 302
    app = Application.objects.get(company="Acme")
    assert app.user == user


@pytest.mark.django_db
def test_create_application_ignores_submitted_user_field(client, user, other_user):
    client.force_login(user)
    response = client.post(
        "/applications/new/",
        {
            "company": "Acme",
            "job_title": "Engineer",
            "job_description": "",
            "application_date": "",
            "status": "SAVED",
            "user": other_user.pk,  # attempted spoof - form doesn't expose this field
        },
    )
    assert response.status_code == 302
    app = Application.objects.get(company="Acme")
    assert app.user == user  # not other_user


@pytest.mark.django_db
def test_detail_view_blocks_other_users_application(client, user, other_user):
    app = Application.objects.create(user=other_user, company="Theirs", job_title="B")
    client.force_login(user)
    response = client.get(f"/applications/{app.pk}/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_update_view_blocks_other_users_application(client, user, other_user):
    app = Application.objects.create(user=other_user, company="Theirs", job_title="B")
    client.force_login(user)
    response = client.post(
        f"/applications/{app.pk}/edit/",
        {"company": "Hacked", "job_title": "B", "job_description": "", "application_date": "", "status": "SAVED"},
    )
    assert response.status_code == 404
    app.refresh_from_db()
    assert app.company == "Theirs"  # unchanged


@pytest.mark.django_db
def test_update_view_edits_own_application(client, user):
    app = Application.objects.create(user=user, company="Old", job_title="Role")
    client.force_login(user)
    response = client.post(
        f"/applications/{app.pk}/edit/",
        {"company": "New", "job_title": "Role", "job_description": "", "application_date": "", "status": "APPLIED"},
    )
    assert response.status_code == 302
    app.refresh_from_db()
    assert app.company == "New"
    assert app.status == "APPLIED"


@pytest.mark.django_db
def test_delete_requires_post_confirmation(client, user):
    app = Application.objects.create(user=user, company="Acme", job_title="Role")
    client.force_login(user)

    get_response = client.get(f"/applications/{app.pk}/delete/")
    assert get_response.status_code == 200
    assert Application.objects.filter(pk=app.pk).exists()  # GET does not delete

    post_response = client.post(f"/applications/{app.pk}/delete/")
    assert post_response.status_code == 302
    assert not Application.objects.filter(pk=app.pk).exists()


@pytest.mark.django_db
def test_delete_view_blocks_other_users_application(client, user, other_user):
    app = Application.objects.create(user=other_user, company="Theirs", job_title="B")
    client.force_login(user)
    response = client.post(f"/applications/{app.pk}/delete/")
    assert response.status_code == 404
    assert Application.objects.filter(pk=app.pk).exists()


@pytest.mark.django_db
def test_status_update_via_htmx(client, user):
    app = Application.objects.create(user=user, company="Acme", job_title="Role")
    client.force_login(user)
    response = client.post(f"/applications/{app.pk}/status/", {"status": "INTERVIEW"})
    assert response.status_code == 200
    app.refresh_from_db()
    assert app.status == "INTERVIEW"
    assert b"status-badge" in response.content


@pytest.mark.django_db
def test_status_update_rejects_invalid_value(client, user):
    app = Application.objects.create(user=user, company="Acme", job_title="Role")
    client.force_login(user)
    client.post(f"/applications/{app.pk}/status/", {"status": "NOT_A_REAL_STATUS"})
    app.refresh_from_db()
    assert app.status == "SAVED"  # unchanged, invalid value ignored


@pytest.mark.django_db
def test_status_update_blocks_other_users_application(client, user, other_user):
    app = Application.objects.create(user=other_user, company="Theirs", job_title="B")
    client.force_login(user)
    response = client.post(f"/applications/{app.pk}/status/", {"status": "APPLIED"})
    assert response.status_code == 404
    app.refresh_from_db()
    assert app.status == "SAVED"


# --- Dashboard ---

@pytest.mark.django_db
def test_dashboard_requires_login(client):
    response = client.get("/applications/dashboard/")
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_empty_dashboard_shows_zero_counts(client, user):
    client.force_login(user)
    response = client.get("/applications/dashboard/")
    assert response.status_code == 200
    stats = response.context["stats"]
    assert stats == {
        "total": 0, "saved": 0, "applied": 0,
        "interview": 0, "offer": 0, "rejected": 0,
    }
    assert list(response.context["recent_applications"]) == []
    assert b"No applications yet" in response.content


@pytest.mark.django_db
def test_dashboard_counts_are_correct_per_status(client, user):
    Application.objects.create(user=user, company="A", job_title="1", status="SAVED")
    Application.objects.create(user=user, company="B", job_title="2", status="SAVED")
    Application.objects.create(user=user, company="C", job_title="3", status="APPLIED")
    Application.objects.create(user=user, company="D", job_title="4", status="INTERVIEW")
    Application.objects.create(user=user, company="E", job_title="5", status="OFFER")
    Application.objects.create(user=user, company="F", job_title="6", status="REJECTED")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    stats = response.context["stats"]
    assert stats["total"] == 6
    assert stats["saved"] == 2
    assert stats["applied"] == 1
    assert stats["interview"] == 1
    assert stats["offer"] == 1
    assert stats["rejected"] == 1


@pytest.mark.django_db
def test_dashboard_shows_five_most_recent_applications(client, user):
    for i in range(7):
        Application.objects.create(user=user, company=f"Co{i}", job_title=f"Role{i}")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    recent = list(response.context["recent_applications"])
    assert len(recent) == 5
    # newest first (Meta.ordering), so the 2 oldest (Role0, Role1) are excluded
    titles = [app.job_title for app in recent]
    assert titles == ["Role6", "Role5", "Role4", "Role3", "Role2"]


@pytest.mark.django_db
def test_dashboard_only_counts_own_applications(client, user, other_user):
    Application.objects.create(user=user, company="Mine", job_title="A", status="OFFER")
    Application.objects.create(user=other_user, company="Theirs", job_title="B", status="OFFER")
    Application.objects.create(user=other_user, company="Theirs2", job_title="C", status="OFFER")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    stats = response.context["stats"]
    assert stats["total"] == 1
    assert stats["offer"] == 1
    recent_companies = [app.company for app in response.context["recent_applications"]]
    assert recent_companies == ["Mine"]
