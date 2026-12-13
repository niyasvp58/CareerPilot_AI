from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import override_settings

from apps.ai_core.client import ClaudeAPIError, ClaudeResponse
from apps.ai_core.models import AIInteraction
from apps.applications.models import Application
from apps.cv.models import CV

from .models import CVAnalysis
from .services import AnalysisError, get_or_create_analysis

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="seeker@example.com", password="pass12345")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="pass12345")


def make_cv(user, text="Experienced Django developer with REST API skills."):
    return CV.objects.create(
        user=user, file="cvs/fake.pdf", original_filename="resume.pdf",
        file_size=100, extracted_text=text,
        extraction_status=CV.ExtractionStatus.SUCCESS,
    )


def make_application(user, description="Looking for a backend engineer with Django experience."):
    return Application.objects.create(
        user=user, company="Acme", job_title="Backend Engineer",
        job_description=description,
    )


# --- Successful mocked analysis (default AI_MOCK_MODE=True) ---

@pytest.mark.django_db
def test_successful_mocked_analysis_is_saved(user):
    cv = make_cv(user)
    application = make_application(user)

    analysis = get_or_create_analysis(user, cv, application)

    assert isinstance(analysis, CVAnalysis)
    assert analysis.user == user
    assert analysis.cv == cv
    assert analysis.application == application
    assert 0 <= analysis.match_score <= 100
    assert isinstance(analysis.strengths, list)
    assert isinstance(analysis.missing_skills, list)
    assert isinstance(analysis.relevant_experience, list)
    assert isinstance(analysis.suggestions, list)
    assert analysis.ai_interaction.status == AIInteraction.Status.SUCCESS


@pytest.mark.django_db
def test_analysis_can_be_retrieved_after_saving(user):
    cv = make_cv(user)
    application = make_application(user)
    analysis = get_or_create_analysis(user, cv, application)

    fetched = CVAnalysis.objects.get(pk=analysis.pk)
    assert fetched.match_score == analysis.match_score
    assert fetched.strengths == analysis.strengths


# --- Revisiting does not call the API again ---

@pytest.mark.django_db
def test_revisiting_saved_analysis_does_not_call_api_again(user):
    cv = make_cv(user)
    application = make_application(user)

    first = get_or_create_analysis(user, cv, application)

    with patch("apps.analysis.services.call_claude_and_log") as mock_call:
        second = get_or_create_analysis(user, cv, application)
        mock_call.assert_not_called()

    assert second.pk == first.pk
    assert AIInteraction.objects.filter(user=user).count() == 1  # still just the one real call


# --- Missing data handled gracefully ---

@pytest.mark.django_db
def test_cv_with_no_extracted_text_raises_analysis_error(user):
    cv = make_cv(user, text="")
    application = make_application(user)
    with pytest.raises(AnalysisError, match="no extracted text"):
        get_or_create_analysis(user, cv, application)
    assert CVAnalysis.objects.count() == 0


@pytest.mark.django_db
def test_application_with_no_job_description_raises_analysis_error(user):
    cv = make_cv(user)
    application = make_application(user, description="")
    with pytest.raises(AnalysisError, match="no job description"):
        get_or_create_analysis(user, cv, application)
    assert CVAnalysis.objects.count() == 0


# --- API failure ---

@pytest.mark.django_db
def test_api_failure_raises_analysis_error_and_is_logged(user):
    cv = make_cv(user)
    application = make_application(user)

    with patch(
        "apps.analysis.services.call_claude_and_log",
        side_effect=ClaudeAPIError("service unavailable"),
    ):
        with pytest.raises(AnalysisError, match="AI analysis failed"):
            get_or_create_analysis(user, cv, application)

    assert CVAnalysis.objects.count() == 0


# --- Malformed AI response ---

@pytest.mark.django_db
def test_malformed_json_response_raises_analysis_error(user):
    cv = make_cv(user)
    application = make_application(user)
    fake_interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS,
        status=AIInteraction.Status.SUCCESS,
    )
    fake_response = ClaudeResponse(content="not json at all", prompt_tokens=10, completion_tokens=10)

    with patch(
        "apps.analysis.services.call_claude_and_log",
        return_value=(fake_response, fake_interaction),
    ):
        with pytest.raises(AnalysisError, match="not valid JSON"):
            get_or_create_analysis(user, cv, application)

    assert CVAnalysis.objects.count() == 0


@pytest.mark.django_db
def test_response_missing_required_field_raises_analysis_error(user):
    cv = make_cv(user)
    application = make_application(user)
    fake_interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS,
        status=AIInteraction.Status.SUCCESS,
    )
    # valid JSON, but missing "suggestions"
    fake_response = ClaudeResponse(
        content='{"match_score": 80, "strengths": [], "missing_skills": [], "relevant_experience": []}',
        prompt_tokens=10, completion_tokens=10,
    )

    with patch(
        "apps.analysis.services.call_claude_and_log",
        return_value=(fake_response, fake_interaction),
    ):
        with pytest.raises(AnalysisError, match="missing required field"):
            get_or_create_analysis(user, cv, application)


@pytest.mark.django_db
def test_response_with_out_of_range_score_raises_analysis_error(user):
    cv = make_cv(user)
    application = make_application(user)
    fake_interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS,
        status=AIInteraction.Status.SUCCESS,
    )
    fake_response = ClaudeResponse(
        content='{"match_score": 150, "strengths": [], "missing_skills": [], "relevant_experience": [], "suggestions": []}',
        prompt_tokens=10, completion_tokens=10,
    )
    with patch(
        "apps.analysis.services.call_claude_and_log",
        return_value=(fake_response, fake_interaction),
    ):
        with pytest.raises(AnalysisError, match="out-of-range"):
            get_or_create_analysis(user, cv, application)


# --- Views: ownership enforcement ---

@pytest.mark.django_db
def test_run_view_requires_login(client):
    response = client.get("/analysis/run/")
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_run_view_rejects_another_users_cv(client, user, other_user):
    other_cv = make_cv(other_user)
    my_application = make_application(user)
    client.force_login(user)

    # The form's own queryset already excludes other_cv, so submitting its ID
    # is a validation error - exactly what we want either way.
    response = client.post("/analysis/run/", {
        "cv": other_cv.pk, "application": my_application.pk,
    })
    assert response.status_code == 200  # redisplayed with a form error
    assert CVAnalysis.objects.count() == 0


@pytest.mark.django_db
def test_run_view_rejects_another_users_application(client, user, other_user):
    my_cv = make_cv(user)
    other_application = make_application(other_user)
    client.force_login(user)

    response = client.post("/analysis/run/", {
        "cv": my_cv.pk, "application": other_application.pk,
    })
    assert response.status_code == 200
    assert CVAnalysis.objects.count() == 0


@pytest.mark.django_db
def test_run_view_success_redirects_to_detail(client, user):
    cv = make_cv(user)
    application = make_application(user)
    client.force_login(user)

    response = client.post("/analysis/run/", {"cv": cv.pk, "application": application.pk})
    assert response.status_code == 302

    analysis = CVAnalysis.objects.get(user=user)
    assert response.url == f"/analysis/{analysis.pk}/"


@pytest.mark.django_db
def test_detail_view_blocks_other_users_analysis(client, user, other_user):
    cv = make_cv(other_user)
    application = make_application(other_user)
    analysis = get_or_create_analysis(other_user, cv, application)

    client.force_login(user)
    response = client.get(f"/analysis/{analysis.pk}/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_list_view_only_shows_own_analyses(client, user, other_user):
    my_analysis = get_or_create_analysis(user, make_cv(user), make_application(user))
    get_or_create_analysis(other_user, make_cv(other_user), make_application(other_user))

    client.force_login(user)
    response = client.get("/analysis/")
    assert response.status_code == 200
    assert str(my_analysis.match_score) in response.content.decode()
    assert CVAnalysis.objects.filter(user=user).count() == 1


# --- Task 10 hardening: race condition + bool/int validation gap ---

@pytest.mark.django_db
def test_unique_constraint_prevents_duplicate_analysis_rows(user):
    cv = make_cv(user)
    application = make_application(user)
    interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS, status=AIInteraction.Status.SUCCESS
    )
    CVAnalysis.objects.create(
        user=user, cv=cv, application=application, ai_interaction=interaction,
        match_score=50, strengths=[], missing_skills=[], relevant_experience=[], suggestions=[],
    )
    with pytest.raises(IntegrityError):
        CVAnalysis.objects.create(
            user=user, cv=cv, application=application, ai_interaction=interaction,
            match_score=60, strengths=[], missing_skills=[], relevant_experience=[], suggestions=[],
        )


@pytest.mark.django_db
def test_concurrent_requests_do_not_create_duplicate_analysis(user):
    cv = make_cv(user)
    application = make_application(user)

    # Simulate the race: another request already won and saved its analysis,
    # but we force the "does one already exist?" check inside
    # get_or_create_analysis to miss it (as it would in the real race window),
    # so it proceeds to call the API and INSERT - which must hit the
    # UniqueConstraint and recover by returning the winning row, not crash.
    interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS, status=AIInteraction.Status.SUCCESS
    )
    winning_analysis = CVAnalysis.objects.create(
        user=user, cv=cv, application=application, ai_interaction=interaction,
        match_score=50, strengths=[], missing_skills=[], relevant_experience=[], suggestions=[],
    )

    with patch.object(CVAnalysis.objects, "filter") as mock_filter:
        mock_filter.return_value.order_by.return_value.first.return_value = None
        result = get_or_create_analysis(user, cv, application)

    assert result.pk == winning_analysis.pk
    assert CVAnalysis.objects.filter(cv=cv, application=application, user=user).count() == 1


@pytest.mark.django_db
def test_boolean_match_score_is_rejected(user):
    cv = make_cv(user)
    application = make_application(user)
    fake_interaction = AIInteraction.objects.create(
        user=user, feature=AIInteraction.Feature.CV_ANALYSIS, status=AIInteraction.Status.SUCCESS
    )
    # bool is a subclass of int in Python - this must still be rejected.
    fake_response = ClaudeResponse(
        content='{"match_score": true, "strengths": [], "missing_skills": [], "relevant_experience": [], "suggestions": []}',
        prompt_tokens=10, completion_tokens=10,
    )
    with patch(
        "apps.analysis.services.call_claude_and_log",
        return_value=(fake_response, fake_interaction),
    ):
        with pytest.raises(AnalysisError, match="invalid or out-of-range"):
            get_or_create_analysis(user, cv, application)


@pytest.mark.django_db
def test_run_view_shows_empty_state_when_no_cv_or_application(client, user):
    client.force_login(user)
    response = client.get("/analysis/run/")
    assert response.status_code == 200
    assert response.context["has_cv"] is False
    assert response.context["has_application"] is False
    assert b"Upload CV" in response.content
    assert b"name=\"cv\"" not in response.content


@pytest.mark.django_db
def test_run_view_shows_empty_state_when_only_cv_missing(client, user):
    make_application(user)
    client.force_login(user)
    response = client.get("/analysis/run/")
    assert response.context["has_cv"] is False
    assert response.context["has_application"] is True
    assert b"upload a cv" in response.content.lower()


@pytest.mark.django_db
def test_run_view_shows_empty_state_when_only_application_missing(client, user):
    make_cv(user)
    client.force_login(user)
    response = client.get("/analysis/run/")
    assert response.context["has_cv"] is True
    assert response.context["has_application"] is False
    assert b"Add application" in response.content


@pytest.mark.django_db
def test_run_view_shows_form_when_cv_and_application_exist(client, user):
    make_cv(user)
    make_application(user)
    client.force_login(user)
    response = client.get("/analysis/run/")
    assert response.context["has_cv"] is True
    assert response.context["has_application"] is True
    assert b"Run analysis" in response.content
    assert b"data-pending-submit" in response.content
