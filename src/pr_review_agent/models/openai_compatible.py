"""`ChatModel` for OpenAI and the services that copy its API (NFR-7, ADR-003): Groq,
Together, vLLM and others, each by its endpoint.

The answer is held to the JSON schema by `response_format`, with `strict` off: in strict
mode OpenAI needs every property to be required, which optional fields aren't, and other
services support it unevenly. The answer is checked against its full type outside the
wrapper anyway (FR-9). Temperature 0, as for the local model, so a review can be repeated;
a model that rejects it (some reasoning models do) is asked again without it. No answer
limit is sent: newer models refuse the old `max_tokens`, and older services don't know
the new name.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import httpx

from pr_review_agent.domain import Deadline, ModelReply, ReviewIncomplete
from pr_review_agent.models.http import READY_SECONDS, error_message, refusal, send


class OpenAICompatibleChatModel:
    """Talks to `POST {endpoint}/chat/completions`, for example at
    https://api.openai.com/v1."""

    provider = "openai_compatible"

    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str,
        *,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base = endpoint.rstrip("/")
        self._service = urlsplit(self._base).hostname or self._base  # named in messages
        self._model = model
        self._headers = {"authorization": f"Bearer {api_key}"}
        self._client = client or httpx.Client()
        self._sleep = sleep
        self._temperature: float | None = 0.0

    @property
    def model(self) -> str:
        return self._model

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], deadline: Deadline
    ) -> ModelReply:
        started = time.monotonic()
        response = self._ask(system, user, schema, deadline)
        if (
            response.status_code == 400
            and self._temperature is not None
            and ("temperature" in error_message(response))
        ):
            self._temperature = None  # this model takes only its own; ask again without
            response = self._ask(system, user, schema, deadline)
        if response.is_error:
            raise refusal(response, provider=self._service, model=self._model)
        return self._read(response.json(), time.monotonic() - started)

    def check_ready(self, deadline: Deadline) -> None:
        """The key is accepted and can use the model: a quick read of the model, before
        any review work (FR-16)."""
        response = send(
            self._client,
            "GET",
            f"{self._base}/models/{self._model}",
            provider=self._service,
            headers=self._headers,
            deadline=deadline,
            sleep=self._sleep,
            seconds=READY_SECONDS,
        )
        if response.is_error:
            raise refusal(response, provider=self._service, model=self._model)

    def _ask(
        self, system: str, user: str, schema: dict[str, Any], deadline: Deadline
    ) -> httpx.Response:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": False},
            },
        }
        if self._temperature is not None:
            body["temperature"] = self._temperature
        return send(
            self._client,
            "POST",
            f"{self._base}/chat/completions",
            provider=self._service,
            headers=self._headers,
            deadline=deadline,
            sleep=self._sleep,
            body=body,
        )

    def _read(self, data: dict[str, Any], seconds: float) -> ModelReply:
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        reason = choice.get("finish_reason")
        if message.get("refusal") or reason == "content_filter":
            why = f": {message['refusal']}" if message.get("refusal") else ""
            raise ReviewIncomplete(f"{self._model} declined to answer{why}")
        if reason == "length":
            raise ReviewIncomplete(f"{self._model}'s answer was cut off at its length limit")
        usage = data.get("usage") or {}
        return ModelReply(
            text=message.get("content") or "",
            model=data.get("model") or self._model,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            seconds=seconds,
        )
