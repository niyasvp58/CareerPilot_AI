from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from .client import (
    ClaudeAPIError,
    ClaudeClient,
    ClaudeInvalidResponseError,
    ClaudeResponse,
    ClaudeTimeoutError,
)
from .models import AIInteraction
from .services import call_claude_and_log

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="seeker@example.com", password="pass12345")


# --- ClaudeClient in mock mode (the default - settings.AI_MOCK_MODE = True) ---

def test_mock_mode_is_default():
    from django.conf import settings
    assert settings.AI_MOCK_MODE is True


def test_mocked_response_has_content_and_token_counts():
    client = ClaudeClient()
    response = client.send_prompt("Analyze this CV against this job description.")
    assert isinstance(response, ClaudeResponse)
    assert "[MOCK RESPONSE]" in response.content
    assert response.prompt_tokens > 0
    assert response.completion_tokens > 0


def test_mocked_response_is_deterministic_for_same_prompt_length():
    client = ClaudeClient()
    r1 = client.send_prompt("12345")
    r2 = client.send_prompt("67890")
    assert r1.prompt_tokens == r2.prompt_tokens  # same length -> same estimate


# --- Real API path: errors/timeouts (mocked at the anthropic SDK boundary,
# never making a real network call) ---

@override_settings(AI_MOCK_MODE=False, CLAUDE_API_KEY="fake-key-for-test")
def test_real_path_raises_when_sdk_times_out():
    import anthropic

    client = ClaudeClient()
    with patch("anthropic.Anthropic") as mock_anthropic_cls:
        mock_anthropic_cls.return_value.messages.create.side_effect = (
            anthropic.APITimeoutError(request=None)
        )
        with pytest.raises(ClaudeTimeoutError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, CLAUDE_API_KEY="fake-key-for-test")
def test_real_path_raises_claude_api_error_on_api_error():
    import anthropic

    client = ClaudeClient()
    with patch("anthropic.Anthropic") as mock_anthropic_cls:
        mock_anthropic_cls.return_value.messages.create.side_effect = (
            anthropic.APIConnectionError(request=None)
        )
        with pytest.raises(ClaudeAPIError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, CLAUDE_API_KEY="")
def test_real_path_without_api_key_raises_immediately():
    client = ClaudeClient()
    with pytest.raises(ClaudeAPIError, match="no CLAUDE_API_KEY"):
        client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, CLAUDE_API_KEY="fake-key-for-test")
def test_real_path_raises_on_malformed_response_shape():
    client = ClaudeClient()
    with patch("anthropic.Anthropic") as mock_anthropic_cls:
        # a response missing .content/.usage in the expected shape
        mock_anthropic_cls.return_value.messages.create.return_value = object()
        with pytest.raises(ClaudeInvalidResponseError):
            client.send_prompt("hello")


# --- call_claude_and_log: logging + token usage recording ---

@pytest.mark.django_db
def test_successful_call_logs_ai_interaction_with_tokens(user):
    response, interaction = call_claude_and_log(
        user, AIInteraction.Feature.CV_ANALYSIS, "Analyze my CV"
    )

    assert response.content  # mocked content returned to the caller
    assert interaction == AIInteraction.objects.get(user=user)
    assert interaction.feature == AIInteraction.Feature.CV_ANALYSIS
    assert interaction.status == AIInteraction.Status.SUCCESS
    assert interaction.prompt_tokens == response.prompt_tokens
    assert interaction.completion_tokens == response.completion_tokens
    assert interaction.error_message == ""


@pytest.mark.django_db
def test_failed_call_logs_error_status_and_message(user):
    with patch.object(ClaudeClient, "send_prompt", side_effect=ClaudeTimeoutError("timed out")):
        with pytest.raises(ClaudeTimeoutError):
            call_claude_and_log(user, AIInteraction.Feature.JOB_MATCH, "Match this job")

    interaction = AIInteraction.objects.get(user=user)
    assert interaction.feature == AIInteraction.Feature.JOB_MATCH
    assert interaction.status == AIInteraction.Status.ERROR
    assert interaction.error_message == "timed out"
    assert interaction.prompt_tokens == 0
    assert interaction.completion_tokens == 0


@pytest.mark.django_db
def test_ai_interaction_ordered_newest_first(user):
    call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "first")
    call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "second")
    interactions = list(AIInteraction.objects.filter(user=user))
    assert len(interactions) == 2
    # newest first
    assert interactions[0].created_at >= interactions[1].created_at


@pytest.mark.django_db
def test_ai_interaction_scoped_per_user(user):
    other = User.objects.create_user(email="other@example.com", password="pass12345")
    call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "mine")
    call_claude_and_log(other, AIInteraction.Feature.CV_ANALYSIS, "theirs")

    assert AIInteraction.objects.filter(user=user).count() == 1
    assert AIInteraction.objects.filter(user=other).count() == 1
