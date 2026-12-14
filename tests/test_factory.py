"""Tests for the factory: the real parts are built from the settings."""

from __future__ import annotations

from pr_review_agent import Settings
from pr_review_agent.factory import build, build_model, masker_for
from pr_review_agent.github.rest import GitHubRest
from pr_review_agent.models.anthropic import AnthropicChatModel
from pr_review_agent.models.ollama import OllamaChatModel
from pr_review_agent.models.openai_compatible import OpenAICompatibleChatModel


def test_the_default_settings_build_the_local_model_and_github() -> None:
    components = build(Settings(github_token="ghp_" + "x" * 36))
    assert isinstance(components.github, GitHubRest)
    assert isinstance(components.model, OllamaChatModel)
    assert (components.model.provider, components.model.model) == ("ollama", "qwen2.5-coder:7b")


def test_a_review_needs_no_token_for_public_repositories() -> None:
    assert isinstance(build(Settings()).github, GitHubRest)


def test_the_model_comes_from_the_settings() -> None:
    model = build_model(Settings(model="qwen3-coder:30b", endpoint="http://gpu-box:11434"))
    assert model.model == "qwen3-coder:30b"


def test_switching_to_anthropic_is_a_settings_change_only() -> None:
    # The provider and a key are all it takes; the model and endpoint have defaults (#27).
    model = build_model(Settings(provider="anthropic", api_key="sk-ant-x"))
    assert isinstance(model, AnthropicChatModel)
    assert (model.provider, model.model) == ("anthropic", "claude-opus-5-5")


def test_an_openai_compatible_service_needs_its_model_and_may_name_its_endpoint() -> None:
    model = build_model(Settings(provider="openai_compatible", model="gpt-x", api_key="sk-x"))
    assert isinstance(model, OpenAICompatibleChatModel)
    assert (model.provider, model.model) == ("openai_compatible", "gpt-x")
    groq = build_model(
        Settings(
            provider="openai_compatible",
            model="llama-3.3-70b",
            endpoint="https://api.groq.com/openai/v1",
            api_key="gsk-x",
        )
    )
    assert isinstance(groq, OpenAICompatibleChatModel)
    assert groq.model == "llama-3.3-70b"


def test_the_masker_hides_the_configured_token_and_key() -> None:
    masker = masker_for(Settings(github_token="my-github-token-123456", api_key="my-api-key-7890"))
    assert masker("a my-github-token-123456 b my-api-key-7890") == "a ...3456 b ****"
    assert masker_for(Settings())("plain text") == "plain text"
