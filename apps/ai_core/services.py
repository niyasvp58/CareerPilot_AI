from django.conf import settings

from .client import ClaudeAPIError, ClaudeClient
from .gemini_client import GeminiAPIError, GeminiClient
from .models import AIInteraction

# Any exception raised by a provider client's send_prompt() that callers
# (apps/analysis/services.py) should treat as "the AI call failed" - kept as
# one tuple here so adding a future provider only means adding its error
# class to this tuple, not touching every caller.
AIProviderError = (ClaudeAPIError, GeminiAPIError)

SUPPORTED_AI_PROVIDERS = {"claude", "gemini"}


class ImproperlyConfiguredAIProvider(Exception):
    """settings.AI_PROVIDER is set to a value this project doesn't support."""


def _get_client():
    """
    Picks the AI provider client based on settings.AI_PROVIDER. Defaults to
    Claude (settings.AI_PROVIDER default is "claude"), so existing behaviour
    is unchanged unless this is explicitly set to "gemini". Any other value
    is a configuration mistake, not something to silently fall back from -
    raised immediately rather than guessed at.
    """
    provider = (settings.AI_PROVIDER or "claude").lower()
    if provider not in SUPPORTED_AI_PROVIDERS:
        raise ImproperlyConfiguredAIProvider(
            f"settings.AI_PROVIDER={settings.AI_PROVIDER!r} is not supported. "
            f"Supported values: {sorted(SUPPORTED_AI_PROVIDERS)}."
        )
    if provider == "gemini":
        return GeminiClient()
    return ClaudeClient()


def call_claude_and_log(user, feature, prompt, max_tokens=1024):
    """
    Send a prompt to the configured AI provider (Claude by default, Gemini
    when settings.AI_PROVIDER == "gemini") and record the attempt as an
    AIInteraction, whether it succeeds or fails. Returns (response,
    AIInteraction) on success, raises the provider's own *APIError subclass
    (already logged) on failure - callers decide how to present that to the
    user. Name kept as call_claude_and_log for backward compatibility with
    existing callers/imports; it is no longer Claude-specific.
    """
    client = _get_client()
    try:
        response = client.send_prompt(prompt, max_tokens=max_tokens)
    except AIProviderError as exc:
        AIInteraction.objects.create(
            user=user,
            feature=feature,
            status=AIInteraction.Status.ERROR,
            error_message=str(exc),
        )
        raise

    interaction = AIInteraction.objects.create(
        user=user,
        feature=feature,
        status=AIInteraction.Status.SUCCESS,
        prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
    )
    return response, interaction
