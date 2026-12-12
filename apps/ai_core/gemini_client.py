"""
Thin wrapper around the Gemini API, mirroring apps.ai_core.client.ClaudeClient's
interface (send_prompt -> a response dataclass with .content/.prompt_tokens/
.completion_tokens) so apps/ai_core/services.py can dispatch to either client
without the rest of the call chain (apps/analysis/services.py, logging, views)
needing to know which provider served a given request.
"""

import re
from dataclasses import dataclass

from django.conf import settings


class GeminiAPIError(Exception):
    """Base error for anything that goes wrong calling Gemini."""


class GeminiTimeoutError(GeminiAPIError):
    pass


class GeminiInvalidResponseError(GeminiAPIError):
    """Gemini responded, but we couldn't make sense of the response."""


@dataclass
class GeminiResponse:
    content: str
    prompt_tokens: int
    completion_tokens: int


class GeminiClient:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        self.mock_mode = settings.AI_MOCK_MODE

    def send_prompt(self, prompt: str, max_tokens: int = 1024) -> GeminiResponse:
        if self.mock_mode:
            return self._mock_response(prompt)
        return self._real_request(prompt, max_tokens)

    def _mock_response(self, prompt: str) -> GeminiResponse:
        # Same convention as ClaudeClient._mock_response: if the prompt
        # contains an "Example shape: {...}" block (see
        # apps/analysis/services.py), echo it back as the mocked content, so
        # switching AI_PROVIDER in mock mode behaves identically for every
        # feature built on this convention - no per-feature special-casing.
        example_match = re.search(r"Example shape:\s*\n?(\{.*\})", prompt, re.DOTALL)
        if example_match:
            content = example_match.group(1).strip()
        else:
            content = (
                "[MOCK RESPONSE] This is a placeholder Gemini reply generated "
                "because AI_MOCK_MODE is enabled. Your prompt was "
                f"{len(prompt)} characters long."
            )
        return GeminiResponse(
            content=content,
            prompt_tokens=max(1, len(prompt) // 4),
            completion_tokens=max(1, len(content) // 4),
        )

    def _real_request(self, prompt: str, max_tokens: int) -> GeminiResponse:
        from google import genai
        from google.genai import errors as genai_errors
        from google.genai import types as genai_types

        # google-genai's HTTP transport is httpx2 (a separately-namespaced
        # fork of httpx that it depends on directly) - plain "httpx" is not
        # one of its dependencies and may not be installed at all. Build the
        # exception tuples from whichever of the two is actually present,
        # the same way the SDK's own internals widen this check
        # (google/genai/_api_client.py). httpx(2).HTTPError is the base of
        # every transport/request-level failure (connection refused, DNS
        # failure, protocol errors, etc.) - TimeoutException is a subclass
        # of it, so it's listed first and caught separately.
        timeout_exceptions = []
        network_exceptions = []
        for httpx_module_name in ("httpx", "httpx2"):
            try:
                httpx_module = __import__(httpx_module_name)
            except ImportError:
                continue
            timeout_exceptions.append(httpx_module.TimeoutException)
            network_exceptions.append(httpx_module.HTTPError)
        timeout_exceptions = tuple(timeout_exceptions) or (TimeoutError,)
        network_exceptions = tuple(network_exceptions) or (ConnectionError,)

        if not self.api_key:
            raise GeminiAPIError(
                "AI_MOCK_MODE is off but no GEMINI_API_KEY is configured."
            )

        try:
            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    max_output_tokens=max_tokens,
                ),
            )
        except timeout_exceptions as exc:
            # Caught first since TimeoutException is itself a subclass of
            # HTTPError below - this branch must be checked before it.
            raise GeminiTimeoutError("Gemini API request timed out.") from exc
        except (genai_errors.APIError, *network_exceptions) as exc:
            # genai_errors.APIError covers Gemini's own API-level errors
            # (4xx/5xx with a JSON error body); the httpx(2) HTTPError
            # branch covers lower-level transport failures (connection
            # refused, DNS failure, TLS/protocol errors) that never reach
            # the SDK's own error handling. str(exc) is safe to include -
            # neither of these exception types embeds the API key (it's
            # sent as a request header, never echoed back in an error body)
            # or any part of the prompt/CV text.
            raise GeminiAPIError(f"Gemini API error: {exc}") from exc

        try:
            content = response.text
        except (AttributeError, ValueError) as exc:
            raise GeminiInvalidResponseError(
                "Gemini response did not have the expected shape."
            ) from exc

        # response.text (google.genai.types.GenerateContentResponse._get_text,
        # confirmed from the installed SDK) already returns None - never
        # raises - for every "no usable text" case: no candidates at all,
        # a candidate with no content, or content with no parts (e.g. the
        # prompt was blocked by safety filters, or the model returned only
        # non-text parts). Checked explicitly here rather than letting a
        # None flow through to the caller as if it were a real result.
        if not content:
            raise GeminiInvalidResponseError(
                "Gemini response had no text content (e.g. no candidates "
                "were returned, possibly blocked by safety filters)."
            )

        try:
            usage = response.usage_metadata
            prompt_tokens = usage.prompt_token_count if usage else 0
            completion_tokens = usage.candidates_token_count if usage else 0
        except AttributeError as exc:
            raise GeminiInvalidResponseError(
                "Gemini response did not have the expected shape."
            ) from exc

        return GeminiResponse(
            content=content,
            prompt_tokens=prompt_tokens or 0,
            completion_tokens=completion_tokens or 0,
        )
