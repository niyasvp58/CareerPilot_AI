from .client import ClaudeAPIError, ClaudeClient
from .models import AIInteraction


def call_claude_and_log(user, feature, prompt, max_tokens=1024):
    """
    Send a prompt to Claude and record the attempt as an AIInteraction,
    whether it succeeds or fails. Returns (ClaudeResponse, AIInteraction) on
    success, raises ClaudeAPIError (already logged) on failure - callers
    decide how to present that to the user.
    """
    client = ClaudeClient()
    try:
        response = client.send_prompt(prompt, max_tokens=max_tokens)
    except ClaudeAPIError as exc:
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
