"""Tests for the Anthropic wrapper (#27), with replies in the shapes Anthropic documents.

No reply here was recorded from the real API: a recorded one needs a paid key, and the one
real call is checked by hand (ADR-003). The fixtures follow the documented message and
error formats, and are named "documented_" until a recorded reply replaces them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from pr_review_agent.domain import Deadline, ReviewIncomplete, SetupError, UnderstandingAnswer
from pr_review_agent.models.anthropic import (
    API_VERSION,
    MAX_TOKENS,
    UNSUPPORTED,
    AnthropicChatModel,
    structured_schema,
)
from pr_review_agent.models.structured import ask_structured, json_schema
from pr_review_agent.stages.explore import ExploreStep
from pr_review_agent.stages.find import BugFindingsAnswer
from pr_review_agent.stages.screen import ScreenAnswer
from pr_review_agent.stages.verify import VerifyAnswer

FIXTURES = Path(__file__).parent / "fixtures" / "anthropic"
SCHEMA = {
    "type": "object",
    "properties": {
        "goal": {"type": "string", "minLength": 1},
        "line": {"type": "integer", "minimum": 1},
        # A property may be called like a keyword; it must never be taken for one.
        "minimum": {"type": "number", "maximum": 10},
    },
    "required": ["goal", "line", "minimum"],
}


def documented(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_model(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    endpoint: str = "https://api.anthropic.com",
    waits: list[float] | None = None,
) -> AnthropicChatModel:
    return AnthropicChatModel(
        endpoint,
        "claude-opus-5-5",
        "sk-ant-test",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=(waits if waits is not None else []).append,
    )


def ask(model: AnthropicChatModel) -> Any:
    return model.complete_json("Answer in JSON.", "What is the goal?", SCHEMA, Deadline(600))


def answering(**changes: Any) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(
        200, json={**documented("documented_message.json"), **changes}
    )


def test_the_answer_is_the_text_without_the_thinking_with_its_counts() -> None:
    reply = ask(make_model(answering()))
    assert json.loads(reply.text) == {"goal": "Give members a discount.", "risky": True}
    assert reply.model == "claude-opus-5-5"
    assert (reply.input_tokens, reply.output_tokens) == (1874, 236)
    assert reply.seconds >= 0


def test_the_request_holds_the_schema_as_structured_output_and_no_temperature() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return answering()(request)

    ask(make_model(handler, endpoint="https://proxy.example.com/"))
    (request,) = sent
    assert str(request.url) == "https://proxy.example.com/v1/messages"
    assert request.headers["x-api-key"] == "sk-ant-test"
    assert request.headers["anthropic-version"] == API_VERSION
    body = json.loads(request.content)
    assert body["model"] == "claude-opus-5-5"
    assert body["max_tokens"] == MAX_TOKENS  # room for the thinking current models do
    assert body["system"] == "Answer in JSON."
    assert body["messages"] == [{"role": "user", "content": "What is the goal?"}]
    # Current Claude models reject temperature and a forced tool call (#27).
    assert "temperature" not in body
    assert "tools" not in body
    assert "tool_choice" not in body
    schema = body["output_config"]["format"]
    assert schema["type"] == "json_schema"
    assert schema["schema"]["properties"] == {
        "goal": {"type": "string"},
        "line": {"type": "integer"},
        "minimum": {"type": "number"},
    }
    assert schema["schema"]["additionalProperties"] is False


def test_the_schema_keeps_what_structured_outputs_accept() -> None:
    schema = {
        "type": "object",
        "properties": {
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "pair": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
            "side": {"oneOf": [{"type": "string", "enum": ["new"]}, {"type": "null"}]},
            "note": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
            "place": {"type": "object", "properties": {"file": {"type": "string"}}},
        },
    }
    assert structured_schema(schema) == {
        "type": "object",
        "properties": {
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "pair": {"type": "array", "items": {"type": "integer"}},
            "side": {"anyOf": [{"type": "string", "enum": ["new"]}, {"type": "null"}]},
            "note": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
            "place": {
                "type": "object",
                "properties": {"file": {"type": "string"}},
                "additionalProperties": False,
            },
        },
        "additionalProperties": False,
    }


def test_a_refusal_stops_the_review_and_says_why() -> None:
    model = make_model(
        answering(stop_reason="refusal", stop_details={"type": "refusal", "category": "cyber"})
    )
    with pytest.raises(ReviewIncomplete, match=r"claude-opus-5-5 declined to answer \(cyber\)"):
        ask(model)


def test_an_answer_cut_off_at_its_limit_stops_the_review() -> None:
    with pytest.raises(ReviewIncomplete, match=f"cut off at its limit of {MAX_TOKENS} tokens"):
        ask(make_model(answering(stop_reason="max_tokens")))


def test_a_rejected_key_is_a_setup_problem_with_the_fix() -> None:
    model = make_model(
        lambda request: httpx.Response(401, json=documented("documented_error.json"))
    )
    with pytest.raises(
        SetupError, match=r"Anthropic didn't accept the API key \(invalid x-api-key\)"
    ) as caught:
        ask(model)
    assert "PRRA_API_KEY" in caught.value.fix


@pytest.mark.parametrize(
    ("status", "said", "fix"),
    [
        (403, "The API key can't use claude-opus-5-5", "PRRA_MODEL"),
        (404, "Anthropic has no model claude-opus-5-5", "PRRA_MODEL"),
    ],
)
def test_a_model_the_key_cant_use_names_the_setting(status: int, said: str, fix: str) -> None:
    error = {"type": "error", "error": {"type": "not_found_error", "message": "model: x"}}
    with pytest.raises(SetupError, match=said) as caught:
        ask(make_model(lambda request: httpx.Response(status, json=error)))
    assert fix in caught.value.fix


def test_other_errors_stop_the_review_with_anthropics_message() -> None:
    error = {
        "type": "error",
        "error": {"type": "invalid_request_error", "message": "prompt is too long"},
    }
    with pytest.raises(
        ReviewIncomplete, match="Anthropic refused the request \\(status 400: prompt is too long\\)"
    ):
        ask(make_model(lambda request: httpx.Response(400, json=error)))


def test_overloaded_and_rate_limited_answers_are_retried() -> None:
    waits: list[float] = []
    replies = [httpx.Response(529), httpx.Response(429), answering()(httpx.Request("POST", "x"))]
    assert ask(make_model(lambda request: replies.pop(0), waits=waits)).output_tokens == 236
    assert waits == [1.0, 2.0]


def test_anthropic_out_of_reach_is_a_setup_problem() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    with pytest.raises(SetupError, match="Anthropic can't be reached") as caught:
        ask(make_model(refuse))
    assert "PRRA_ENDPOINT" in caught.value.fix


def test_the_readiness_check_reads_the_model_with_the_key() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"type": "model", "id": "claude-opus-5-5"})

    make_model(handler).check_ready(Deadline(60))
    (request,) = sent
    assert (request.method, str(request.url)) == (
        "GET",
        "https://api.anthropic.com/v1/models/claude-opus-5-5",
    )
    assert request.headers["x-api-key"] == "sk-ant-test"


def test_the_readiness_check_catches_a_rejected_key_before_any_review_work() -> None:
    model = make_model(
        lambda request: httpx.Response(401, json=documented("documented_error.json"))
    )
    with pytest.raises(SetupError, match="didn't accept the API key"):
        model.check_ready(Deadline(60))


def test_it_reports_its_provider_and_model() -> None:
    model = make_model(lambda request: httpx.Response(200))
    assert (model.provider, model.model) == ("anthropic", "claude-opus-5-5")


ANSWER_TYPES = [UnderstandingAnswer, ScreenAnswer, ExploreStep, BugFindingsAnswer, VerifyAnswer]


@pytest.mark.parametrize("answer_type", ANSWER_TYPES, ids=lambda t: t.__name__)
def test_every_answer_type_is_sent_in_a_form_structured_outputs_accept(
    answer_type: type[BaseModel],
) -> None:
    # A keyword they reject fails every call with a 400, so no answer type may keep one.
    def check(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                check(item)
            return
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            assert key not in UNSUPPORTED
            assert key != "oneOf"
            if key == "minItems":
                assert value in (0, 1)
            if key == "properties":
                for sub in value.values():
                    check(sub)
            else:
                check(value)
        if node.get("type") == "object":
            assert node["additionalProperties"] is False

    check(structured_schema(json_schema(answer_type)))


def test_a_stage_asks_through_the_wrapper_and_its_one_retry() -> None:
    # The first answer breaks the type (no goal_source), the second is right: the check and
    # the retry outside the wrapper work the same for Anthropic as for Ollama (FR-9).
    understanding = {
        "goal": "Give members a discount.",
        "summary": "Adds discount().",
        "risky_parts": [],
        "goal_unclear": False,
    }
    answers = [understanding, {**understanding, "goal_source": "description"}]
    users: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        users.append(json.loads(request.content)["messages"][0]["content"])
        text = json.dumps(answers.pop(0))
        return answering(content=[{"type": "text", "text": text}])(request)

    answer = ask_structured(
        make_model(handler),
        system="Answer in JSON.",
        user="What is the goal?",
        answer_type=UnderstandingAnswer,
        deadline=Deadline(600),
    )
    assert answer.value.goal == "Give members a discount."
    assert answer.retry_reason is not None
    assert "goal_source" in users[1]
