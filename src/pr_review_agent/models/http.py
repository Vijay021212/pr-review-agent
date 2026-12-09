"""What the model wrappers share when a provider answers with an error (FR-16).

Every provider puts its error message in the JSON body, each in its own place: Ollama as
`{"error": "..."}`, Anthropic and OpenAI-compatible services as `{"error": {"message":
"..."}}`. The paid providers also refuse requests in the same few ways, a key that isn't
accepted or a model the account can't use, and each has a plain fix.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import httpx

from pr_review_agent.domain import Deadline, ReviewIncomplete, SetupError
from pr_review_agent.retry import send_with_retries

CONNECT_SECONDS = 10.0
READY_SECONDS = 30.0  # a readiness check is a quick call, unlike an answer


def send(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    provider: str,
    headers: Mapping[str, str],
    deadline: Deadline,
    sleep: Callable[[float], None],
    body: Mapping[str, Any] | None = None,
    seconds: float | None = None,
) -> httpx.Response:
    """Send one request to a paid provider, retrying temporary errors, and return its
    lasting answer. An answer may take as long as the review has left, unless `seconds`
    is given; a provider that can't be reached at all is a setup problem."""

    def attempt() -> httpx.Response:
        limit = seconds if seconds is not None else max(deadline.remaining(), 1.0)
        timeout = httpx.Timeout(limit, connect=CONNECT_SECONDS)
        return client.request(method, url, headers=headers, json=body, timeout=timeout)

    try:
        return send_with_retries(attempt, service=provider, deadline=deadline, sleep=sleep)
    except httpx.ConnectError:
        raise SetupError(
            f"{provider} can't be reached at {url}.",
            "Check the internet connection, and PRRA_ENDPOINT if it's set.",
        ) from None


def error_message(response: httpx.Response) -> str:
    """The provider's own message for an error response, or its raw body if there's none."""
    try:
        data = response.json()
    except ValueError:
        return response.text
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict) and error.get("message"):
        return str(error["message"])
    if isinstance(error, str):
        return error
    return response.text


def refusal(
    response: httpx.Response, *, provider: str, model: str
) -> SetupError | ReviewIncomplete:
    """What a paid provider's error response means for the review.

    A rejected key, a key without access to the model and an unknown model are setup
    problems, with the setting to fix (the command line exits with 2); anything else
    stops the review as incomplete, with the provider's own message.
    """
    message = error_message(response)
    status = response.status_code
    if status == 401:
        return SetupError(
            f"{provider} didn't accept the API key ({message}).",
            f"Set PRRA_API_KEY to a valid {provider} API key.",
        )
    if status == 403:
        return SetupError(
            f"The API key can't use {model} at {provider} ({message}).",
            "Use a key with access to this model, or set PRRA_MODEL to a model the key can use.",
        )
    if status == 404:
        return SetupError(
            f"{provider} has no model {model} that this key can use ({message}).",
            f"Set PRRA_MODEL to a model name {provider} lists for your account.",
        )
    return ReviewIncomplete(f"{provider} refused the request (status {status}: {message})")
