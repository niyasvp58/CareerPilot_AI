from unittest.mock import MagicMock, patch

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
from .gemini_client import (
    GeminiAPIError,
    GeminiClient,
    GeminiInvalidResponseError,
    GeminiResponse,
    GeminiTimeoutError,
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


# --- GeminiClient in mock mode (same convention as ClaudeClient) ---

def test_gemini_mocked_response_has_content_and_token_counts():
    client = GeminiClient()
    response = client.send_prompt("Analyze this CV against this job description.")
    assert isinstance(response, GeminiResponse)
    assert "[MOCK RESPONSE]" in response.content
    assert response.prompt_tokens > 0
    assert response.completion_tokens > 0


def test_gemini_mocked_response_echoes_example_shape_like_claude():
    client = GeminiClient()
    prompt = 'Respond with JSON.\n\nExample shape:\n{"match_score": 72}'
    response = client.send_prompt(prompt)
    assert response.content == '{"match_score": 72}'


# --- GeminiClient real path: errors/timeouts (mocked at the google-genai SDK
# boundary, never making a real network call or consuming real API credits) ---

@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_sdk_times_out():
    # httpx2, not httpx, is google-genai's actual HTTP transport dependency
    # (see apps/ai_core/gemini_client.py's comment on why) - "httpx" itself
    # isn't installed in this project.
    import httpx2

    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = (
            httpx2.TimeoutException("timed out")
        )
        with pytest.raises(GeminiTimeoutError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_gemini_api_error_on_api_error():
    from google.genai import errors as genai_errors

    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = (
            genai_errors.APIError(code=503, response_json={"error": "unavailable"}, response=None)
        )
        with pytest.raises(GeminiAPIError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="")
def test_gemini_real_path_without_api_key_raises_immediately():
    client = GeminiClient()
    with pytest.raises(GeminiAPIError, match="no GEMINI_API_KEY"):
        client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_on_malformed_response_shape():
    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        # a response missing .text/.usage_metadata in the expected shape
        mock_client_cls.return_value.models.generate_content.return_value = object()
        with pytest.raises(GeminiInvalidResponseError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_response_text_is_none():
    client = GeminiClient()
    fake_response = MagicMock()
    fake_response.text = None
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = fake_response
        with pytest.raises(GeminiInvalidResponseError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_response_text_is_empty_string():
    client = GeminiClient()
    fake_response = MagicMock()
    fake_response.text = ""
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = fake_response
        with pytest.raises(GeminiInvalidResponseError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_response_is_none():
    """The SDK call itself returning None (rather than raising) must not be
    mistaken for a usable result - accessing .text on None raises
    AttributeError, which must map to GeminiInvalidResponseError, not crash
    uncaught or silently produce a response with no content."""
    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = None
        with pytest.raises(GeminiInvalidResponseError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_candidates_are_empty():
    """
    Exercises the real google.genai.types.GenerateContentResponse (not a
    MagicMock) with an empty candidates list - the exact shape Gemini
    returns when, e.g., a prompt is blocked by safety filters. Confirms
    against the actual installed SDK's .text property (which returns None,
    never raises, for this case - see gemini_client.py's comment) rather
    than assuming its behaviour.
    """
    from google.genai import types as genai_types

    client = GeminiClient()
    real_empty_response = genai_types.GenerateContentResponse(candidates=[])
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = real_empty_response
        with pytest.raises(GeminiInvalidResponseError, match="no text content"):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_gemini_api_error_on_network_failure():
    """A lower-level transport failure (connection refused, DNS failure,
    etc.) never reaches google.genai's own APIError handling - it surfaces
    as the underlying HTTP client's own exception, which must still be
    converted into a safe GeminiAPIError rather than propagating raw."""
    import httpx2

    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = (
            httpx2.ConnectError("connection refused")
        )
        with pytest.raises(GeminiAPIError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_programming_error_is_not_swallowed():
    """A genuine bug in calling code (e.g. a TypeError from a programming
    mistake) must propagate normally - the exception handling here is
    scoped to known network/SDK failure types, not a catch-all."""
    client = GeminiClient()
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = TypeError(
            "unexpected keyword argument"
        )
        with pytest.raises(TypeError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_client_initialization_timeout_raises_gemini_timeout_error():
    """genai.Client(...) itself (not just generate_content) can raise - e.g.
    if it needs to reach out during construction. Must be caught by the same
    try block and mapped the same way as a timeout during the actual
    request."""
    import httpx2

    with patch("google.genai.Client", side_effect=httpx2.TimeoutException("timed out")):
        client = GeminiClient()
        with pytest.raises(GeminiTimeoutError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_client_initialization_network_error_raises_gemini_api_error():
    import httpx2

    with patch("google.genai.Client", side_effect=httpx2.ConnectError("connection refused")):
        client = GeminiClient()
        with pytest.raises(GeminiAPIError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_raises_when_response_text_raises_value_error():
    """response.text can raise ValueError (not just AttributeError) for a
    malformed/unexpected response shape - must still be converted into
    GeminiInvalidResponseError, not propagate raw."""
    client = GeminiClient()
    fake_response = MagicMock()
    type(fake_response).text = property(
        lambda self: (_ for _ in ()).throw(ValueError("malformed response"))
    )
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = fake_response
        with pytest.raises(GeminiInvalidResponseError):
            client.send_prompt("hello")


@override_settings(AI_MOCK_MODE=False, GEMINI_API_KEY="fake-key-for-test")
def test_gemini_real_path_maps_token_usage_correctly():
    client = GeminiClient()
    fake_response = MagicMock()
    fake_response.text = '{"match_score": 85}'
    fake_response.usage_metadata.prompt_token_count = 123
    fake_response.usage_metadata.candidates_token_count = 45
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = fake_response
        response = client.send_prompt("hello")

    assert response.content == '{"match_score": 85}'
    assert response.prompt_tokens == 123
    assert response.completion_tokens == 45


# --- Provider selection (apps.ai_core.services._get_client / call_claude_and_log) ---

@pytest.mark.django_db
def test_provider_defaults_to_claude():
    from django.conf import settings
    assert settings.AI_PROVIDER == "claude"


@pytest.mark.django_db
@override_settings(AI_PROVIDER="bogus-provider")
def test_unsupported_provider_raises_configuration_error_immediately(user):
    from .services import ImproperlyConfiguredAIProvider

    with pytest.raises(ImproperlyConfiguredAIProvider, match="bogus-provider"):
        call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")

    # No AIInteraction should be logged - this is a deployment/configuration
    # mistake, not a per-request AI failure, so it must not be recorded (or
    # silently treated) as one.
    assert AIInteraction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
@override_settings(AI_PROVIDER="CLAUDE")
def test_provider_value_is_case_insensitive(user):
    with patch.object(ClaudeClient, "send_prompt") as mock_send:
        mock_send.return_value = ClaudeResponse(content="hi", prompt_tokens=1, completion_tokens=1)
        call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")
        mock_send.assert_called_once()


@pytest.mark.django_db
@override_settings(AI_PROVIDER="")
def test_empty_provider_value_falls_back_to_claude_default(user):
    with patch.object(ClaudeClient, "send_prompt") as mock_send:
        mock_send.return_value = ClaudeResponse(content="hi", prompt_tokens=1, completion_tokens=1)
        call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")
        mock_send.assert_called_once()


@pytest.mark.django_db
def test_call_claude_and_log_uses_claude_client_by_default(user):
    with patch.object(ClaudeClient, "send_prompt") as mock_send:
        mock_send.return_value = ClaudeResponse(content="hi", prompt_tokens=1, completion_tokens=1)
        call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")
        mock_send.assert_called_once()


@pytest.mark.django_db
@override_settings(AI_PROVIDER="gemini")
def test_call_claude_and_log_uses_gemini_client_when_provider_is_gemini(user):
    with patch.object(GeminiClient, "send_prompt") as mock_send:
        mock_send.return_value = GeminiResponse(content="hi", prompt_tokens=1, completion_tokens=1)
        call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")
        mock_send.assert_called_once()


@pytest.mark.django_db
@override_settings(AI_PROVIDER="gemini")
def test_gemini_provider_logs_ai_interaction_with_tokens(user):
    response, interaction = call_claude_and_log(
        user, AIInteraction.Feature.CV_ANALYSIS, "Analyze my CV"
    )
    assert isinstance(response, GeminiResponse)
    assert interaction.status == AIInteraction.Status.SUCCESS
    assert interaction.prompt_tokens == response.prompt_tokens
    assert interaction.completion_tokens == response.completion_tokens


@pytest.mark.django_db
@override_settings(AI_PROVIDER="gemini")
def test_gemini_provider_failure_logs_error_status(user):
    with patch.object(GeminiClient, "send_prompt", side_effect=GeminiTimeoutError("timed out")):
        with pytest.raises(GeminiTimeoutError):
            call_claude_and_log(user, AIInteraction.Feature.CV_ANALYSIS, "prompt")

    interaction = AIInteraction.objects.get(user=user)
    assert interaction.status == AIInteraction.Status.ERROR
    assert interaction.error_message == "timed out"
