"""Tests for the OpenAI-compatible wrapper (#27), with replies in the shapes OpenAI
documents.

No reply here was recorded from a real service: a recorded one needs a paid key, and the
one real call is checked by hand (ADR-003). The fixtures follow the documented completion
and error formats, and are named "documented_" until a recorded reply replaces them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from pr_review_agent.domain import Deadline, ReviewIncomplete, SetupError
from pr_review_agent.models.openai_compatible import OpenAICompatibleChatModel

FIXTURES = Path(__file__).parent / "fixtures" / "openai_compatible"
SCHEMA = {"type": "object", "properties": {"goal": {"type": "string", "minLength": 1}}}


def documented(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_model(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    endpoint: str = "https://api.example.com/v1",
) -> OpenAICompatibleChatModel:
    return OpenAICompatibleChatModel(
        endpoint,
        "gpt-x",
        "sk-test",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda seconds: None,
    )


def ask(model: OpenAICompatibleChatModel) -> Any:
    return model.complete_json("Answer in JSON.", "What is the goal?", SCHEMA, Deadline(600))


def completion(**choice: Any) -> httpx.Response:
    data = documented("documented_completion.json")
    data["choices"][0].update(choice)
    return httpx.Response(200, json=data)


def test_the_answer_comes_back_with_its_counts() -> None:
    reply = ask(make_model(lambda request: completion()))
    assert json.loads(reply.text) == {"goal": "Give members a discount.", "risky": True}
    assert reply.model == "gpt-x"
    assert (reply.input_tokens, reply.output_tokens) == (1874, 21)


def test_the_request_holds_the_schema_and_temperature_0() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return completion()

    ask(make_model(handler, endpoint="https://api.groq.com/openai/v1/"))
    (request,) = sent
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    body = json.loads(request.content)
    assert body["messages"] == [
        {"role": "system", "content": "Answer in JSON."},
        {"role": "user", "content": "What is the goal?"},
    ]
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "answer", "schema": SCHEMA, "strict": False},
    }
    assert body["temperature"] == 0
    assert "max_tokens" not in body  # newer models refuse it; older services lack the new name


def test_a_model_that_rejects_temperature_is_asked_again_without_it() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "temperature" in body:
            message = "Unsupported value: 'temperature' does not support 0 with this model."
            return httpx.Response(400, json={"error": {"message": message}})
        return completion()

    model = make_model(handler)
    assert ask(model).output_tokens == 21
    ask(model)  # later calls leave it out from the start
    assert ["temperature" in body for body in bodies] == [True, False, False]


@pytest.mark.parametrize(
    ("choice", "said"),
    [
        (
            {"message": {"content": None, "refusal": "I can't help with that."}},
            "declined to answer: I can't",
        ),
        ({"finish_reason": "content_filter"}, "gpt-x declined to answer"),
        ({"finish_reason": "length"}, "cut off at its length limit"),
    ],
)
def test_an_answer_that_isnt_complete_stops_the_review(choice: dict[str, Any], said: str) -> None:
    with pytest.raises(ReviewIncomplete, match=said):
        ask(make_model(lambda request: completion(**choice)))


def test_a_rejected_key_names_the_service_and_the_setting() -> None:
    model = make_model(
        lambda request: httpx.Response(401, json=documented("documented_error.json"))
    )
    with pytest.raises(SetupError, match=r"api.example.com didn't accept the API key") as caught:
        ask(model)
    assert "PRRA_API_KEY" in caught.value.fix


def test_an_unknown_model_names_the_setting() -> None:
    error = {"error": {"message": "The model `gpt-x` does not exist", "code": "model_not_found"}}
    with pytest.raises(SetupError, match=r"api.example.com has no model gpt-x") as caught:
        ask(make_model(lambda request: httpx.Response(404, json=error)))
    assert "PRRA_MODEL" in caught.value.fix


def test_other_errors_stop_the_review_with_the_services_message() -> None:
    error = {"error": {"message": "context_length_exceeded"}}
    with pytest.raises(ReviewIncomplete, match="status 400: context_length_exceeded"):
        ask(make_model(lambda request: httpx.Response(400, json=error)))


def test_the_readiness_check_reads_the_model() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"id": "gpt-x", "object": "model"})

    make_model(handler).check_ready(Deadline(60))
    (request,) = sent
    assert (request.method, str(request.url)) == ("GET", "https://api.example.com/v1/models/gpt-x")
    assert request.headers["authorization"] == "Bearer sk-test"


def test_the_readiness_check_catches_a_rejected_key() -> None:
    model = make_model(
        lambda request: httpx.Response(401, json=documented("documented_error.json"))
    )
    with pytest.raises(SetupError, match="didn't accept the API key"):
        model.check_ready(Deadline(60))


def test_it_reports_its_provider_and_model() -> None:
    model = make_model(lambda request: httpx.Response(200))
    assert (model.provider, model.model) == ("openai_compatible", "gpt-x")
