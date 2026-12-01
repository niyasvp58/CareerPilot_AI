"""
Thin wrapper around the Claude API. Views and other apps call ClaudeClient,
never the `anthropic` SDK directly - this is the one place that knows how to
talk to Claude, so swapping mock <-> real, or changing error handling, never
touches calling code.
"""

import re
from dataclasses import dataclass

from django.conf import settings


class ClaudeAPIError(Exception):
    """Base error for anything that goes wrong calling Claude."""


class ClaudeTimeoutError(ClaudeAPIError):
    pass


class ClaudeInvalidResponseError(ClaudeAPIError):
    """Claude responded, but we couldn't make sense of the response."""


@dataclass
class ClaudeResponse:
    content: str
    prompt_tokens: int
    completion_tokens: int


class ClaudeClient:
    def __init__(self):
        self.api_key = settings.CLAUDE_API_KEY
        self.model = settings.CLAUDE_MODEL
        self.mock_mode = settings.AI_MOCK_MODE

    def send_prompt(self, prompt: str, max_tokens: int = 1024) -> ClaudeResponse:
        if self.mock_mode:
            return self._mock_response(prompt)
        return self._real_request(prompt, max_tokens)

    def _mock_response(self, prompt: str) -> ClaudeResponse:
        # Deterministic, no network call - lets every feature built on top of
        # this client be developed and tested before a real API key exists.
        #
        # Convention: if a prompt asks for structured JSON, it includes an
        # "Example shape: {...}" line (see apps/analysis/services.py). When
        # present, echo that example back as the mocked content, so any
        # feature following this convention gets a realistic, parseable mock
        # for free - no per-feature special-casing needed in this client.
        example_match = re.search(r"Example shape:\s*\n?(\{.*\})", prompt, re.DOTALL)
        if example_match:
            content = example_match.group(1).strip()
        else:
            content = (
                "[MOCK RESPONSE] This is a placeholder Claude reply generated "
                "because AI_MOCK_MODE is enabled. Your prompt was "
                f"{len(prompt)} characters long."
            )
        return ClaudeResponse(
            content=content,
            prompt_tokens=max(1, len(prompt) // 4),  # rough word/token estimate
            completion_tokens=max(1, len(content) // 4),
        )

    def _real_request(self, prompt: str, max_tokens: int) -> ClaudeResponse:
        import anthropic

        if not self.api_key:
            raise ClaudeAPIError(
                "AI_MOCK_MODE is off but no CLAUDE_API_KEY is configured."
            )

        client = anthropic.Anthropic(api_key=self.api_key)
        try:
            response = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APITimeoutError as exc:
            raise ClaudeTimeoutError("Claude API request timed out.") from exc
        except anthropic.APIError as exc:
            raise ClaudeAPIError(f"Claude API error: {exc}") from exc

        try:
            content = response.content[0].text
            prompt_tokens = response.usage.input_tokens
            completion_tokens = response.usage.output_tokens
        except (IndexError, AttributeError) as exc:
            raise ClaudeInvalidResponseError(
                "Claude response did not have the expected shape."
            ) from exc

        return ClaudeResponse(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
