from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

from local_idp.env import load_env_files


class OpenAIClientError(RuntimeError):
    """Raised when the OpenAI client cannot produce a usable response."""


class OpenAIResponsesClient:
    """Small adapter around the OpenAI Responses API.

    The OpenAI SDK is imported lazily so unit tests can run without network
    dependencies and without an API key.
    """

    def __init__(self, api_key: str | None = None):
        load_env_files()
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not self.api_key:
            raise OpenAIClientError("OPENAI_API_KEY is required")
        try:
            from openai import OpenAI
        except ModuleNotFoundError as exc:
            raise OpenAIClientError(
                "The openai package is not installed. Run: pip install -e ./local_idp"
            ) from exc
        self._client = OpenAI(api_key=self.api_key)

    def generate_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
        schema_name: str,
        image_paths: list[Path] | None = None,
    ) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "input_text", "text": user_prompt}]
        for image_path in image_paths or []:
            content.append(
                {
                    "type": "input_image",
                    "image_url": _image_to_data_url(image_path),
                    "detail": "high",
                }
            )

        response = self._client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                }
            },
        )
        text = _extract_output_text(response)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise OpenAIClientError(f"OpenAI returned non-JSON output: {text}") from exc


def _image_to_data_url(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        mime = "image/jpeg"
    elif suffix == ".png":
        mime = "image/png"
    else:
        mime = "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _extract_output_text(response: Any) -> str:
    direct = getattr(response, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct

    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if isinstance(text, str) and text.strip():
                return text
            if isinstance(content, dict) and content.get("text"):
                return str(content["text"])

    if isinstance(response, dict):
        if response.get("output_text"):
            return str(response["output_text"])
        for item in response.get("output", []) or []:
            for content in item.get("content", []) or []:
                if content.get("text"):
                    return str(content["text"])

    raise OpenAIClientError("Could not extract output text from OpenAI response")
