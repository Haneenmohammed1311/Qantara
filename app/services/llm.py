"""The only file that knows Gemini exists. Everything else talks to the LLMClient interface,
so tests use a fake model and the demo can fall back to cached results."""
from __future__ import annotations

from typing import Protocol


class LLMError(Exception):
    """The model call failed (network, quota, empty answer)."""


class LLMClient(Protocol):
    def generate_json(self, system: str, prompt: str, json_schema: dict) -> str:
        """Return the model's answer as a JSON string."""
        ...


class GeminiClient:
    def __init__(self, api_key: str, model: str) -> None:
        from google import genai  # imported here so tests and pricing work without the SDK

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate_json(self, system: str, prompt: str, json_schema: dict) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config={
                    "system_instruction": system,
                    "temperature": 0.2,  # low: we want consistent, boring answers
                    "response_mime_type": "application/json",
                    "response_json_schema": json_schema,
                },
            )
        except Exception as exc:  # never leak the key or the raw error body
            raise LLMError(f"Gemini request failed ({type(exc).__name__})") from exc
        text = getattr(response, "text", None)
        if not text:
            raise LLMError("Gemini returned an empty answer")
        return text
