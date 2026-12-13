import pytest
from django.contrib.auth import get_user_model

from apps.ai_core.models import AIInteraction
from apps.analysis.models import CVAnalysis
from apps.cv.models import CV

from .models import Application

User = get_user_model()


def _make_cv(user, filename="resume.pdf"):
    return CV.objects.create(
        user=user, file="cvs/test.pdf", original_filename=filename,
        file_size=1024, extraction_status=CV.ExtractionStatus.SUCCESS,
    )


def _make_analysis(user, cv, application, match_score=75):
    interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS,
        status=AIInteraction.Status.SUCCESS,
    )
    return CVAnalysis.objects.create(
        user=user, cv=cv, application=application, ai_interaction=interaction,
        match_score=match_score,
    )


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


# --- List filtering ---

@pytest.mark.django_db
def test_list_view_filters_by_status(client, user):
    Application.objects.create(user=user, company="A", job_title="Saved role", status="SAVED")
    Application.objects.create(user=user, company="B", job_title="Applied role", status="APPLIED")
    client.force_login(user)

    response = client.get("/applications/?status=APPLIED")

    assert response.status_code == 200
    assert b"Applied role" in response.content
    assert b"Saved role" not in response.content


@pytest.mark.django_db
def test_list_view_all_applications_option_shows_everything(client, user):
    Application.objects.create(user=user, company="A", job_title="Saved role", status="SAVED")
    Application.objects.create(user=user, company="B", job_title="Applied role", status="APPLIED")
    client.force_login(user)

    response = client.get("/applications/")

    assert response.status_code == 200
    assert b"Saved role" in response.content
    assert b"Applied role" in response.content


@pytest.mark.django_db
def test_list_view_invalid_status_filter_shows_all(client, user):
    Application.objects.create(user=user, company="A", job_title="Saved role", status="SAVED")
    client.force_login(user)

    response = client.get("/applications/?status=NOT_A_REAL_STATUS")

    assert response.status_code == 200
    assert b"Saved role" in response.content


@pytest.mark.django_db
def test_list_view_filter_respects_user_isolation(client, user, other_user):
    Application.objects.create(user=user, company="Mine", job_title="Mine role", status="APPLIED")
    Application.objects.create(user=other_user, company="Theirs", job_title="Theirs role", status="APPLIED")
    client.force_login(user)

    response = client.get("/applications/?status=APPLIED")

    assert response.status_code == 200
    assert b"Mine role" in response.content
    assert b"Theirs role" not in response.content


@pytest.mark.django_db
def test_list_view_shows_empty_state_when_no_applications_match_filter(client, user):
    Application.objects.create(user=user, company="A", job_title="Saved role", status="SAVED")
    client.force_login(user)

    response = client.get("/applications/?status=OFFER")

    assert response.status_code == 200
    assert b"Saved role" not in response.content
    assert b"no applications" in response.content.lower()


@pytest.mark.django_db
def test_status_badge_preserves_htmx_attributes(client, user):
    app = Application.objects.create(user=user, company="Acme", job_title="Role")
    client.force_login(user)

    response = client.get("/applications/")
    content = response.content.decode()

    assert f'hx-post="/applications/{app.pk}/status/"' in content
    assert 'hx-trigger="change"' in content
    assert f'hx-target="#status-badge-{app.pk}"' in content
    assert 'hx-swap="outerHTML"' in content
    assert "X-CSRFToken" in content
    assert f'id="status-badge-{app.pk}"' in content


@pytest.mark.django_db
def test_detail_view_shows_updated_at(client, user):
    app = Application.objects.create(user=user, company="Acme", job_title="Role")
    client.force_login(user)

    response = client.get(f"/applications/{app.pk}/")

    assert response.status_code == 200
    assert str(app.updated_at.year).encode() in response.content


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


@pytest.mark.django_db
def test_dashboard_cv_and_analysis_sections_are_empty_for_new_user(client, user):
    client.force_login(user)
    response = client.get("/applications/dashboard/")

    assert response.context["cv_stats"]["count"] == 0
    assert response.context["cv_stats"]["latest"] is None
    assert response.context["analysis_stats"]["count"] == 0
    assert response.context["analysis_stats"]["recent"] == []
    assert response.context["status_breakdown"] == []
    assert response.context["applications_by_month"] is None


@pytest.mark.django_db
def test_dashboard_shows_cv_count_and_latest_cv(client, user):
    _make_cv(user, filename="old.pdf")
    latest = _make_cv(user, filename="new.pdf")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    cv_stats = response.context["cv_stats"]
    assert cv_stats["count"] == 2
    assert cv_stats["latest"].pk == latest.pk
    assert cv_stats["latest"].original_filename == "new.pdf"


@pytest.mark.django_db
def test_dashboard_only_counts_own_cvs(client, user, other_user):
    _make_cv(user, filename="mine.pdf")
    _make_cv(other_user, filename="theirs.pdf")
    _make_cv(other_user, filename="theirs2.pdf")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    cv_stats = response.context["cv_stats"]
    assert cv_stats["count"] == 1
    assert cv_stats["latest"].original_filename == "mine.pdf"


@pytest.mark.django_db
def test_dashboard_shows_analysis_count_and_recent_analyses(client, user):
    cv = _make_cv(user)
    app1 = Application.objects.create(user=user, company="A", job_title="Role A")
    app2 = Application.objects.create(user=user, company="B", job_title="Role B")
    _make_analysis(user, cv, app1, match_score=60)
    _make_analysis(user, cv, app2, match_score=90)

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    analysis_stats = response.context["analysis_stats"]
    assert analysis_stats["count"] == 2
    scores = [a.match_score for a in analysis_stats["recent"]]
    assert scores == [90, 60]  # newest first (Meta.ordering)


@pytest.mark.django_db
def test_dashboard_only_counts_own_analyses(client, user, other_user):
    my_cv = _make_cv(user)
    my_app = Application.objects.create(user=user, company="Mine", job_title="A")
    _make_analysis(user, my_cv, my_app, match_score=80)

    their_cv = _make_cv(other_user)
    their_app = Application.objects.create(user=other_user, company="Theirs", job_title="B")
    _make_analysis(other_user, their_cv, their_app, match_score=50)

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    analysis_stats = response.context["analysis_stats"]
    assert analysis_stats["count"] == 1
    assert [a.match_score for a in analysis_stats["recent"]] == [80]


@pytest.mark.django_db
def test_dashboard_analysis_query_does_not_n_plus_1(client, user, django_assert_num_queries):
    cv = _make_cv(user)
    for i in range(3):
        app = Application.objects.create(user=user, company=f"Co{i}", job_title=f"Role{i}")
        _make_analysis(user, cv, app, match_score=70 + i)

    client.force_login(user)
    response = client.get("/applications/dashboard/")
    # Accessing related cv/application on each recent analysis must not
    # trigger extra queries - select_related() should already have fetched them.
    for analysis in response.context["analysis_stats"]["recent"]:
        _ = analysis.cv.original_filename
        _ = analysis.application.job_title


@pytest.mark.django_db
def test_dashboard_status_breakdown_percentages(client, user):
    Application.objects.create(user=user, company="A", job_title="1", status="SAVED")
    Application.objects.create(user=user, company="B", job_title="2", status="SAVED")
    Application.objects.create(user=user, company="C", job_title="3", status="APPLIED")
    Application.objects.create(user=user, company="D", job_title="4", status="REJECTED")

    client.force_login(user)
    response = client.get("/applications/dashboard/")

    breakdown = {row["label"]: row for row in response.context["status_breakdown"]}
    assert breakdown["Saved"]["count"] == 2
    assert breakdown["Saved"]["percent"] == 50.0
    assert breakdown["Applied"]["count"] == 1
    assert breakdown["Applied"]["percent"] == 25.0
    assert breakdown["Rejected"]["count"] == 1
    assert "Interview" not in breakdown
    assert "Offer" not in breakdown


@pytest.mark.django_db
def test_dashboard_applications_by_month_requires_two_distinct_months(client, user, monkeypatch):
    import datetime

    from django.utils import timezone

    Application.objects.create(user=user, company="A", job_title="1")
    client.force_login(user)
    response = client.get("/applications/dashboard/")
    # Only one month of data exists (today) - chart must be hidden.
    assert response.context["applications_by_month"] is None

    # Backdate a second application into a different month.
    earlier = Application.objects.create(user=user, company="B", job_title="2")
    earlier_date = timezone.now() - datetime.timedelta(days=45)
    Application.objects.filter(pk=earlier.pk).update(created_at=earlier_date)

    response = client.get("/applications/dashboard/")
    months = response.context["applications_by_month"]
    assert months is not None
    assert len(months) == 2
    assert sum(m["count"] for m in months) == 2
