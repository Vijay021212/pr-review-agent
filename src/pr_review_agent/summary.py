"""The review as Markdown: the summary (FR-14) and one comment per finding (FR-13).

The same text goes to GitHub and to the terminal. Everything passes through a `Masker`
before it's returned, so a secret quoted by the model, or the user's own token, never
appears in the output (FR-21).
"""

from __future__ import annotations

from pr_review_agent.anchoring import says_no_failure
from pr_review_agent.domain import (
    STEP_REPEATED,
    ExploreStop,
    Finding,
    GoalSource,
    ReviewResult,
    ToolAction,
    ToolCall,
)
from pr_review_agent.rules import RULES_FILE
from pr_review_agent.secrets import Masker
from pr_review_agent.tools import normalize_path
from pr_review_agent.version import __version__

SUMMARY_MARKER = "<!-- pr-review-agent:summary -->"
"""Hidden in the summary comment, so a re-run can find and update it (FR-22)."""

PROJECT_URL = "https://github.com/Vijay021212/pr-review-agent"
PROBLEM_CHARS = 140  # how much of an explanation the findings table shows

_STOPPED_BY = {
    ExploreStop.DONE: "the model had seen enough",
    ExploreStop.STEP_LIMIT: "the step limit was reached",
    ExploreStop.TIME_LIMIT: "its share of the time limit ran out",
    ExploreStop.REPEATING: "the model kept repeating steps it had already taken",
}


def render_summary(result: ReviewResult, masker: Masker, *, with_details: bool = False) -> str:
    """The summary comment. `with_details` adds every finding's full text, for the terminal,
    where there are no inline comments to hold it."""
    sections = [
        SUMMARY_MARKER,
        "## Review by pr-review-agent",
        _recommendation(result),
        _understanding(result),
        _findings(result, with_details),
        _what_was_reviewed(result),
        _dropped(result),
        _how_it_was_made(result),
    ]
    return masker("\n\n".join(section for section in sections if section))


def render_comment(finding: Finding, masker: Masker) -> str:
    """The text of one inline comment: everything a reader needs to judge the finding."""
    return masker(_comment_text(finding))


def _comment_text(finding: Finding) -> str:
    lines = [
        f"**{finding.severity.value.title()} · {finding.category} · level {int(finding.level)}"
        f" · {finding.status}**",
        "",
        finding.explanation,
    ]
    # Two fields that say the same tell the reader nothing; the double-check found the
    # failure in the explanation and the code (#93).
    same = says_no_failure(finding)
    facts = [
        ("Triggered by", finding.trigger),
        ("What happens now", None if same else finding.current_behaviour),
        ("What should happen", None if same else finding.expected_behaviour),
        ("Should match", finding.follows),  # design fit and code quality (FR-7, #24)
        # Functions it names that the reviewed code doesn't have (#96).
        ("Not found in the code", ", ".join(f"`{name}`" for name in finding.not_found)),
        ("Also affects", ", ".join(f"`{place}`" for place in finding.affected_places)),
        (f"Why {finding.severity.value.title()}", finding.severity_reason),
    ]
    present = [f"- **{label}:** {text}" for label, text in facts if text]
    lines += ["", *present]
    if finding.suggested_fix:
        lines += ["", "**Suggested fix:**", "", finding.suggested_fix]
    return "\n".join(lines)


def _recommendation(result: ReviewResult) -> str:
    recommendation = result.recommendation
    reasons = "\n".join(f"- {reason}" for reason in recommendation.reasons)
    head = result.pull_request.head_sha
    notes = [f"**Reviewed commit:** `{head[:7]}`"]
    if result.pull_request.draft:
        notes.append("**This is a draft pull request.**")
    return (
        f"**Recommendation: {recommendation.value}** (rule {recommendation.rule} of the "
        f"recommendation rules)\n\n{reasons}\n\n"
        "*The recommendation is informational only: a person makes the final decision.*\n\n"
        + " · ".join(notes)
    )


def _understanding(result: ReviewResult) -> str:
    understanding = result.understanding
    source = (
        "from the description"
        if understanding.goal_source is GoalSource.DESCRIPTION
        else "worked out from the code, because the description doesn't state it"
    )
    lines = [
        "### What this pull request is for",
        f"**Goal** ({source}): {understanding.goal}",
        "",
        f"**What changed:** {understanding.summary}",
    ]
    if understanding.risky_parts:
        # The model's guesses before the review, never checked: shown to the person only.
        title = "**Risky parts** (guessed before the review, not checked):"
        lines += ["", title, *(f"- {part}" for part in understanding.risky_parts)]
    if understanding.addressed_to_reviewer:
        lines += [
            "",
            "**Left out of the review:** the pull request tells the reviewer what to do or "
            "conclude here, so these passages weren't used:",
            *(f"- {passage}" for passage in understanding.addressed_to_reviewer),
        ]
    if understanding.goal_unclear:
        lines += ["", "**The goal is unclear,** so a person should check the review's direction."]
    return "\n".join(lines)


def _findings(result: ReviewResult, with_details: bool) -> str:
    kept = sorted(result.findings.kept, key=lambda f: (f.severity.rank, f.file, f.line))
    earlier = _posted_earlier(result)
    if not kept:
        return "### Findings\n\nNo problems were found in the checks performed." + earlier
    where = "below" if with_details else "as comments on their lines"
    rows = [
        f"### Findings ({len(kept)}, shown {where})",
        "",
        "| Severity | Status | Kind | Where | Problem |",
        "|---|---|---|---|---|",
    ]
    for finding in kept:
        rows.append(
            f"| {finding.severity.value.title()} | {finding.status} "
            f"| {finding.category}, level {int(finding.level)} "
            f"| `{finding.file}` line {finding.line} | {_cell(finding.explanation)} |"
        )
    if with_details:
        for finding in kept:
            rows += ["", f"#### `{finding.file}` line {finding.line}", "", _comment_text(finding)]
    return "\n".join(rows) + earlier


def _posted_earlier(result: ReviewResult) -> str:
    """The findings an earlier review posted, still open, which aren't posted again (FR-11)."""
    repeated = sorted(result.findings.repeated, key=lambda f: (f.severity.rank, f.file, f.line))
    if not repeated:
        return ""
    places = ", ".join(
        f"`{finding.file}` line {finding.line} ({finding.severity.value.title()})"
        for finding in repeated
    )
    return (
        f"\n\n**Posted in an earlier review, so not posted again "
        f"({len(repeated)}):** {places}. They still count for the recommendation."
    )


def _what_was_reviewed(result: ReviewResult) -> str:
    reviewed = result.scope.files
    lines = ["### What was reviewed"]
    if any(file.path == RULES_FILE for file in result.pull_request.files):
        # Read from the base branch, so a pull request can't change its own review (FR-17).
        lines.append(
            f"- **Project rules:** this pull request changes `{RULES_FILE}`; the review used "
            "the version on the base branch, and the change applies once it's merged."
        )
    names = ", ".join(f"`{file.path}`" for file in reviewed) or "none"
    lines.append(f"- **Reviewed ({_count(len(reviewed), 'file')}):** {names}")
    if result.scope.skipped:
        skipped = ", ".join(f"`{skip.path}` ({skip.reason})" for skip in result.scope.skipped)
        lines.append(f"- **Skipped ({_count(len(result.scope.skipped), 'file')}):** {skipped}")
    explored = result.explored
    if explored.stopped_by is None:
        lines.append("- **Related code:** not explored.")
    else:
        steps = [call for call in explored.tool_calls if call.action is not ToolAction.DONE]
        # Only the steps that ran (FR-14): a repeat wasn't run again, and a refused step read
        # nothing. A file opened twice, or written two ways, is one file (#116).
        ran = [call for call in steps if call.ran]
        opened = dict.fromkeys(
            normalize_path(call.target) for call in ran if call.action is ToolAction.OPEN_FILE
        )
        searched = [call.target for call in ran if call.action is ToolAction.SEARCH]
        lines.append(
            "- **Related files opened:** " + (", ".join(f"`{path}`" for path in opened) or "none")
        )
        lines.append("- **Searches:** " + (", ".join(f'"{text}"' for text in searched) or "none"))
        not_run = _not_run(steps)
        if not_run:
            lines.append(f"- **Steps not run:** {not_run}")
        lines.append(f"- **Exploring stopped because** {_STOPPED_BY[explored.stopped_by]}.")
    return "\n".join(lines)


def _not_run(steps: list[ToolCall]) -> str:
    """How many steps weren't carried out, and why, for example "2 repeated an earlier step,
    1 was refused"; empty when every step ran (#116)."""
    repeated = sum(1 for call in steps if call.result == STEP_REPEATED)
    refused = sum(1 for call in steps if not call.ran) - repeated
    parts = []
    if repeated:
        parts.append(f"{repeated} repeated an earlier step")
    if refused:
        parts.append(f"{refused} {'was' if refused == 1 else 'were'} refused")
    return ", ".join(parts)


def _dropped(result: ReviewResult) -> str:
    checked = result.findings
    lines = []
    if checked.dropped:
        lines += [f"### Findings dropped ({len(checked.dropped)})", ""]
        lines += [
            f"- `{item.finding.file}` line {item.finding.line}: {item.reason}"
            for item in checked.dropped
        ]
    if checked.repeated:
        count = len(checked.repeated)
        lines += [
            "",
            f"**Not repeated:** {_count(count, 'finding')} {'was' if count == 1 else 'were'} "
            "already posted or are on threads marked as resolved.",
        ]
    return "\n".join(lines).strip()


def _count(number: int, noun: str) -> str:
    """For example "1 file" or "3 files"."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _how_it_was_made(result: ReviewResult) -> str:
    prompts = ", ".join(result.prompt_versions) or "none"
    return (
        f"<sub>Reviewed by [pr-review-agent]({PROJECT_URL}) {__version__} with "
        f"`{result.model}` ({result.provider}) · prompts: {prompts} · "
        f"time: {format_seconds(result.seconds)}</sub>"
    )


def format_seconds(seconds: float) -> str:
    """For example "45 s" or "3 min 20 s"."""
    whole = round(seconds)
    minutes, rest = divmod(whole, 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


def _cell(text: str) -> str:
    """Text that fits one table cell: one line, no column breaks, not too long."""
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat if len(flat) <= PROBLEM_CHARS else flat[: PROBLEM_CHARS - 1].rstrip() + "…"
