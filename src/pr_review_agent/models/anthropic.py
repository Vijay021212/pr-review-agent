"""`ChatModel` for Anthropic's Claude models, a paid provider (NFR-7, ADR-003).

The answer is held to the JSON schema by structured outputs (`output_config.format`).
Current Claude models reject the forced tool call ADR-003 first planned for this, and they
reject `temperature`, so neither is sent. They always think before they answer, so the
answer limit leaves room for that thinking. Structured outputs accept a subset of JSON
Schema: the keywords outside it (`minimum`, `minLength` and the like) are left out of the
schema sent, and the answer is still checked against its full type outside the wrapper
(FR-9).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx

from pr_review_agent.domain import Deadline, ModelReply, ReviewIncomplete
from pr_review_agent.models.http import READY_SECONDS, refusal, send

PROVIDER = "Anthropic"
API_VERSION = "2026-10-21"
MAX_TOKENS = 16000  # the thinking current Claude models always do, and the answer
# Keywords structured outputs reject with a 400. The answer is still checked against
# them, outside the wrapper.
UNSUPPORTED = frozenset(
    {
        *("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"),
        *("minLength", "maxLength", "maxItems", "uniqueItems"),
        *("minProperties", "maxProperties", "not"),
    }
)


class AnthropicChatModel:
    """Talks to Anthropic's Messages API, `POST /v1/messages`."""

    provider = "anthropic"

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
        self._model = model
        self._headers = {"x-api-key": api_key, "anthropic-version": API_VERSION}
        self._client = client or httpx.Client()
        self._sleep = sleep

    @property
    def model(self) -> str:
        return self._model

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], deadline: Deadline
    ) -> ModelReply:
        body = {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {
                "format": {"type": "json_schema", "schema": structured_schema(schema)}
            },
        }
        started = time.monotonic()
        response = send(
            self._client,
            "POST",
            f"{self._base}/v1/messages",
            provider=PROVIDER,
            headers=self._headers,
            deadline=deadline,
            sleep=self._sleep,
            body=body,
        )
        if response.is_error:
            raise refusal(response, provider=PROVIDER, model=self._model)
        return self._read(response.json(), time.monotonic() - started)

    def check_ready(self, deadline: Deadline) -> None:
        """The key is accepted and can use the model: a quick read of the model, before
        any review work (FR-16)."""
        response = send(
            self._client,
            "GET",
            f"{self._base}/v1/models/{self._model}",
            provider=PROVIDER,
            headers=self._headers,
            deadline=deadline,
            sleep=self._sleep,
            seconds=READY_SECONDS,
        )
        if response.is_error:
            raise refusal(response, provider=PROVIDER, model=self._model)

    def _read(self, data: dict[str, Any], seconds: float) -> ModelReply:
        stop = data.get("stop_reason")
        if stop == "refusal":
            category = (data.get("stop_details") or {}).get("category")
            why = f" ({category})" if category else ""
            raise ReviewIncomplete(f"{self._model} declined to answer{why}")
        if stop == "max_tokens":
            raise ReviewIncomplete(
                f"{self._model}'s answer was cut off at its limit of {MAX_TOKENS} tokens"
            )
        # The answer is the text; thinking blocks, which hold no answer, are left out.
        text = "".join(
            block.get("text", "")
            for block in data.get("content", [])
            if block.get("type") == "text"
        )
        usage = data.get("usage") or {}
        return ModelReply(
            text=text,
            model=data.get("model") or self._model,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            seconds=seconds,
        )


def structured_schema(schema: Any) -> Any:
    """`schema` as structured outputs accept it: without the keywords they reject, with
    `additionalProperties: false` on every object, and `minItems` only as 0 or 1."""
    if isinstance(schema, list):
        return [structured_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result: dict[str, Any] = {}
    for key, value in schema.items():
        if key in UNSUPPORTED or (key == "minItems" and value not in (0, 1)):
            continue
        if key == "properties" and isinstance(value, dict):
            # The names of the properties are the schema's own words, never keywords.
            result[key] = {name: structured_schema(sub) for name, sub in value.items()}
        elif key == "oneOf":
            result["anyOf"] = structured_schema(value)  # they accept anyOf, not oneOf
        else:
            result[key] = structured_schema(value)
    if result.get("type") == "object":
        result["additionalProperties"] = False
    return result
