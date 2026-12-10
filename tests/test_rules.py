"""Tests for the project rules file (FR-17, design section 9, #26)."""

from __future__ import annotations

import pytest

from pr_review_agent.domain import SetupError
from pr_review_agent.prompts import load
from pr_review_agent.rules import (
    MAX_INSTRUCTIONS_CHARS,
    NO_RULES,
    ProjectRules,
    parse_rules,
    with_rules,
)


def test_the_three_settings_are_read() -> None:
    text = (
        'ignore = ["tests/fixtures/**", "docs/generated/**"]\n'
        'sensitive = ["src/prior_auth/**"]\n'
        'instructions = "We always use type hints. Settings live in config.py."\n'
    )
    assert parse_rules(text, "main") == ProjectRules(
        ignore=("tests/fixtures/**", "docs/generated/**"),
        sensitive=("src/prior_auth/**",),
        instructions="We always use type hints. Settings live in config.py.",
    )


@pytest.mark.parametrize("text", [None, "", "# only a comment\n"])
def test_no_file_or_an_empty_one_says_nothing(text: str | None) -> None:
    assert parse_rules(text, "main") == NO_RULES


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('ignore = ["docs/**"', "isn't valid TOML"),
        ('ignore = "docs/**"', "has invalid values"),  # a string, not a list
        ('ignored = ["docs/**"]', "has invalid values"),  # a misspelled setting
        (f'instructions = "{"x" * (MAX_INSTRUCTIONS_CHARS + 1)}"', "has invalid values"),
    ],
)
def test_an_invalid_rules_file_says_whats_wrong_and_where(text: str, problem: str) -> None:
    with pytest.raises(SetupError, match=problem) as raised:
        parse_rules(text, "develop")
    assert raised.value.fix == "Correct .pr-review-agent.toml on the develop branch, or remove it."


def test_the_instructions_are_added_to_a_stages_own_instructions() -> None:
    prompt = load("find_a")
    rules = ProjectRules(instructions="  Money is always in cents.  ")
    added = with_rules(prompt, rules)
    assert added.text.startswith(prompt.text)
    assert added.text.endswith(
        "The project's own review rules, from its rules file on the base branch (not from "
        "the pull request). Follow them where they apply:\nMoney is always in cents."
    )
    assert added.label == prompt.label  # the same prompt version
    assert with_rules(prompt, NO_RULES) is prompt
    assert with_rules(prompt, ProjectRules(instructions="   ")) is prompt
