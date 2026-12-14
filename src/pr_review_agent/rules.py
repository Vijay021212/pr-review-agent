"""The project rules file, `.pr-review-agent.toml` (FR-17, design section 9, #26).

    ignore = ["tests/fixtures/**", "docs/generated/**"]
    sensitive = ["src/prior_auth/**"]
    instructions = "We always use type hints. Settings live in config.py."

It's read from the pull request's base branch, never from the pull request itself: a pull
request could otherwise add `ignore = ["**"]` and switch off its own review. Its ignore
patterns skip files like generated ones (`selection.py`), its sensitive areas add to the
built-in list of the recommendation rules (`sensitive.py`), and its instructions are added
to the finding passes' and the double-check's instructions, since the project's maintainers
wrote them, not the pull request's author.
"""

from __future__ import annotations

import dataclasses
import tomllib

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pr_review_agent.domain import NonEmptyStr, SetupError, field_place, invalid_values
from pr_review_agent.prompts import Prompt

RULES_FILE = ".pr-review-agent.toml"
MAX_INSTRUCTIONS_CHARS = 2000  # they're added to every finding pass's instructions


class ProjectRules(BaseModel):
    """What the rules file says; an empty file, or none, says nothing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ignore: tuple[NonEmptyStr, ...] = ()
    sensitive: tuple[NonEmptyStr, ...] = ()
    instructions: str = Field(default="", max_length=MAX_INSTRUCTIONS_CHARS)


NO_RULES = ProjectRules()


def parse_rules(text: str | None, base_branch: str) -> ProjectRules:
    """The rules in the rules file's `text`, as it is on `base_branch`; none when there's no
    file. A file that isn't valid stops the review with what's wrong and how to fix it."""
    if text is None:
        return NO_RULES
    fix = f"Correct {RULES_FILE} on the {base_branch} branch, or remove it."
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise SetupError(
            f"The project rules file {RULES_FILE} isn't valid TOML: {error}.", fix
        ) from None
    try:
        return ProjectRules.model_validate(data)
    except ValidationError as error:
        raise SetupError(
            f"The project rules file {RULES_FILE} has invalid values: "
            f"{invalid_values(error, field_place)}.",
            fix,
        ) from None


def rules_text(rules: ProjectRules) -> str:
    """The instructions, as added to a stage's own instructions; empty when there are none."""
    if not rules.instructions.strip():
        return ""
    return (
        "\n\nThe project's own review rules, from its rules file on the base branch (not "
        "from the pull request). Follow them where they apply:\n"
        f"{rules.instructions.strip()}"
    )


def with_rules(prompt: Prompt, rules: ProjectRules) -> Prompt:
    """A stage's prompt with the project's instructions added at its end, if there are any."""
    extra = rules_text(rules)
    return dataclasses.replace(prompt, text=prompt.text + extra) if extra else prompt
