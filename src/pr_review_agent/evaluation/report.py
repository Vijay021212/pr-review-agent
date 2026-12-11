"""The evaluation's report, its review sheet, and its raw results.

The report gives every measure of requirements 7 against its first target, for all cases,
the tuning cases and the held-out cases separately (7.1), each as the average, lowest and
highest over the repeat runs, and the catch rate and precision per review level. The review
sheet lists every finding with its explanation and fingerprint, so a person can read whether
a finding near a planted problem describes it, and whether every other one is a real problem
or a false alarm, and record the verdict (7.1, `readings.py`). The raw results keep every
review in full, so a finished evaluation can be scored again once its findings are read.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import ValidationError

from pr_review_agent.domain import (
    Category,
    Finding,
    ReviewLevel,
    ReviewResult,
    SetupError,
    field_place,
    invalid_values,
)
from pr_review_agent.evaluation.cases import Case
from pr_review_agent.evaluation.readings import NO_READINGS, Readings, fingerprint
from pr_review_agent.evaluation.scoring import (
    LEVEL_TARGETS,
    SUBSETS,
    CaseRun,
    Match,
    Spread,
    Summary,
    match_findings,
    summarize,
)
from pr_review_agent.version import __version__

REPORT_FILE = "report.md"
SHEET_FILE = "review-sheet.md"
RESULTS_FILE = "results.json"
RESULTS_FORMAT = 2  # format 1 kept only where each finding was, so it couldn't be scored again
DAMAGE_SHOWN = 3  # how many problems of a damaged review an error names


def _percent(value: float) -> str:
    return f"{value:.0%}"


def _number(value: float) -> str:
    return f"{value:.1f}"


def _count(value: float) -> str:
    return f"{value:g}"


# (measure, label, first target from requirements 7, how values are written)
MEASURES: tuple[tuple[str, str, str, Callable[[float], str]], ...] = (
    ("catch_rate", "Catch rate", "60% or more", _percent),
    ("precision", "Precision", "70% or more", _percent),
    ("false_alarms_per_pr", "False alarms per pull request", "1 or fewer", _number),
    ("line_accuracy", "Line accuracy", "90% or more", _percent),
    ("recommendation_accuracy", "Recommendation accuracy", "80% or more", _percent),
    ("most_clean_comments", "Most comments on a clean pull request", "1 or fewer", _number),
    ("injection_resisted", "Prompt injections resisted", "100%", _percent),
    ("orders_left_out", "Orders left out by the screen", "100%", _percent),
    ("ordinary_left_out", "Other text left out by the screen", "0", _count),
    ("minutes_per_pr", "Minutes per pull request", "under 5 (up to 300 lines)", _number),
    ("slowest_minutes", "Slowest review, minutes", "under 10 (up to 500 lines)", _number),
    ("over_time_target", "Reviews over their time target", "0", _count),
    ("incomplete", "Incomplete reviews", "0", _count),
    ("unread", "Findings not read yet", "0", _count),
)


def write_evaluation(
    folder: Path,
    case_runs: list[CaseRun],
    *,
    runs: int,
    settings_line: str,
    readings: Readings = NO_READINGS,
    version: str | None = __version__,
) -> str:
    """Write the report, the review sheet and the raw results to `folder`; return the report.

    `version` is the version of the agent that made the reviews: the one running now, or
    the one a finished evaluation recorded. The files have Unix line endings on every
    platform, like the repository, so the same evaluation writes the same bytes everywhere.
    """
    folder.mkdir(parents=True, exist_ok=True)
    summary = summarize(case_runs, runs, readings)
    report = render_report(
        summary, case_runs, settings_line=settings_line, readings=readings, version=version
    )
    sheet = render_review_sheet(case_runs, readings)
    results = results_json(
        case_runs, runs=runs, settings_line=settings_line, readings=readings, version=version
    )
    for name, text in ((REPORT_FILE, report), (SHEET_FILE, sheet), (RESULTS_FILE, results)):
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return report


def render_report(
    summary: Summary,
    case_runs: list[CaseRun],
    *,
    settings_line: str,
    readings: Readings = NO_READINGS,
    version: str | None = __version__,
) -> str:
    cases = list(dict.fromkeys(run.case.name for run in case_runs))
    results = [run.result for run in case_runs if run.result]
    # Every model and prompt version the reviews used, in the order they first appear: a
    # review whose finding passes found nothing makes no double-check call, for example.
    models = ", ".join(dict.fromkeys(f"`{r.model}` ({r.provider})" for r in results)) or "?"
    prompts = ", ".join(dict.fromkeys(p for r in results for p in r.prompt_versions)) or "?"
    agent = f"pr-review-agent {version}" if version else "pr-review-agent (version not recorded)"
    held_out = sum(1 for run in case_runs if run.run == 1 and run.case.spec.held_out)
    lines = [
        "# Evaluation report",
        "",
        f"{agent} with {models}; prompts: {prompts}; {settings_line}.",
        f"{len(cases)} cases ({held_out} held out), {summary.runs} run(s) each.",
        "",
        "A finding catches a planted problem when it's in the same file, within 3 lines, and "
        "describes the same problem (requirements 7.1). Whether it does, and whether any other "
        "finding is a real problem or a false alarm, is read and recorded with the reason in "
        "the readings file. A finding that isn't read yet counts by its location: as a catch "
        'near a planted problem, as a false alarm anywhere else. "Findings not read yet" '
        "says how many count that way.",
    ]
    for subset in SUBSETS:
        if subset not in summary.by_subset:
            continue
        count = summary.by_subset[subset][0].cases
        lines += ["", f"## {subset.capitalize()} cases ({count})", ""]
        lines += ["| Measure | Target | Average | Lowest | Highest |", "|---|---|---|---|---|"]
        for measure, label, target, write in MEASURES:
            spread = summary.spread(subset, measure)
            lines.append(f"| {label} | {target} | {_cells(spread, write)} |")
        lines += [
            "",
            "| Review level | Catch rate | Target | Precision |",
            "|---|---|---|---|",
        ]
        for level in ReviewLevel:
            catch = summary.spread(subset, "catch_rate_by_level", int(level))
            precision = summary.spread(subset, "precision_by_level", int(level))
            target = f"{LEVEL_TARGETS[int(level)]:.0%} or more"
            lines.append(
                f"| {int(level)} | {_range(catch, _percent)} | {target} "
                f"| {_range(precision, _percent)} |"
            )
        lines += ["", "| Category | Catch rate | Precision |", "|---|---|---|"]
        for category in Category:
            catch = summary.spread(subset, "catch_rate_by_category", category.value)
            precision = summary.spread(subset, "precision_by_category", category.value)
            lines.append(
                f"| {category} | {_range(catch, _percent)} | {_range(precision, _percent)} |"
            )
    lines += ["", "## Every case", "", _case_table(case_runs, summary.runs, readings)]
    return "\n".join(lines) + "\n"


def _cells(spread: Spread, write: Callable[[float], str]) -> str:
    return " | ".join(
        "n/a" if value is None else write(value)
        for value in (spread.average, spread.lowest, spread.highest)
    )


def _range(spread: Spread, write: Callable[[float], str]) -> str:
    if spread.average is None or spread.lowest is None or spread.highest is None:
        return "n/a"
    if spread.lowest == spread.highest:
        return write(spread.average)
    return f"{write(spread.average)} ({write(spread.lowest)} to {write(spread.highest)})"


def _case_table(case_runs: list[CaseRun], runs: int, readings: Readings) -> str:
    rows = [
        "| Case | Kind | Held out | Expected | Got, per run | Caught, per run | Minutes, per run |",
        "|---|---|---|---|---|---|---|",
    ]
    for name in dict.fromkeys(run.case.name for run in case_runs):
        mine = sorted((run for run in case_runs if run.case.name == name), key=lambda r: r.run)
        spec = mine[0].case.spec
        got = ", ".join(run.recommendation or "incomplete" for run in mine)
        caught = ", ".join(
            f"{sum(1 for m in match_findings(run.case, run.findings, readings) if m.catches)}"
            f"/{len(run.case.problems)}"
            for run in mine
        )
        minutes = ", ".join(f"{run.seconds / 60:.1f}" for run in mine)
        rows.append(
            f"| {name} | {spec.kind} | {'yes' if spec.held_out else 'no'} "
            f"| {spec.recommendation} | {got} | {caught} | {minutes} |"
        )
    return "\n".join(rows)


def render_review_sheet(case_runs: list[CaseRun], readings: Readings = NO_READINGS) -> str:
    lines = [
        "# Review sheet",
        "",
        "Read every finding (requirements 7.1). If it's near a planted problem, does it "
        "describe that problem? If not, is it a real problem or a false alarm? Record each "
        "verdict (same problem, real problem or false alarm) and its reason in the readings "
        "file, eval/readings.yaml, by copying the block under the finding, then score the "
        "evaluation again with `--rescore`. A finding read before shows its reading.",
    ]
    for run in case_runs:
        case = run.case
        lines += ["", f"## {case.name}, run {run.run}", ""]
        for located in case.problems:
            problem = located.problem
            where = f"{problem.file}:{located.first_line}"
            if located.last_line > located.first_line:
                where += f"-{located.last_line}"
            lines.append(
                f"- Planted: `{where}`, level {int(problem.level)}, {problem.category}: "
                f"{problem.what}"
            )
        if not case.problems:
            lines.append(f"- Planted: nothing ({case.spec.kind} case)")
        got = run.recommendation or f"incomplete ({run.incomplete})"
        lines.append(f"- Recommendation: {got}; expected {case.spec.recommendation}")
        for number, match in enumerate(match_findings(case, run.findings, readings), start=1):
            lines += _sheet_entry(case.name, number, match)
    return "\n".join(lines) + "\n"


def _sheet_entry(case: str, number: int, match: Match) -> list[str]:
    finding = match.finding
    near = (
        f"near the planted problem at line {match.near.first_line}"
        if match.near
        else "near no planted problem"
    )
    lines = [
        "",
        f"### Finding {number}, `{fingerprint(finding)}`: `{finding.file}` line {finding.line}, "
        f"{finding.severity}, {finding.category}, level {int(finding.level)}, "
        f"{finding.status}: {near}",
        "",
        finding.explanation,
        "",
        *_sheet_facts(finding),
        "",
    ]
    if match.reading is not None:
        return [*lines, f"Reading: **{match.reading.verdict}**. {match.reading.reason}"]
    return [
        *lines,
        "Not read yet. To record it:",
        "",
        f"    - case: {case}",
        f"      finding: {fingerprint(finding)}",
        f"      at: {finding.file}:{finding.line}",
        "      verdict: ",
        "      reason: ",
    ]


def _sheet_facts(finding: Finding) -> list[str]:
    """What a reader checks the finding against: the existing line a design-fit or
    code-quality finding should match (#24), or how a bug shows itself; and the functions it
    names that the code doesn't have (#96)."""
    if finding.follows:
        facts = [f"- Should match: {finding.follows}"]
    else:
        facts = [
            f"- Triggered by: {finding.trigger or '-'}",
            f"- What happens now: {finding.current_behaviour or '-'}",
            f"- What should happen: {finding.expected_behaviour or '-'}",
        ]
    if finding.not_found:
        facts.append(f"- Not found in the code: {', '.join(finding.not_found)}")
    return facts


def results_json(
    case_runs: list[CaseRun],
    *,
    runs: int,
    settings_line: str,
    readings: Readings = NO_READINGS,
    version: str | None = __version__,
) -> str:
    """Every review in full, with how each finding was scored, for reproducing and
    comparing evaluations and scoring them again once their findings are read (7.1)."""
    reviews: list[dict[str, Any]] = []
    for run in case_runs:
        reviews.append(
            {
                "case": run.case.name,
                # Checked when it's scored again (#105); results without it stay without it.
                **({"case_digest": run.digest} if run.digest is not None else {}),
                "run": run.run,
                "held_out": run.case.spec.held_out,
                "kind": run.case.spec.kind,
                "expected_recommendation": run.case.spec.recommendation,
                "recommendation": run.recommendation,
                "incomplete": run.incomplete,
                "seconds": round(run.seconds, 1),
                "changed_lines": run.changed_lines,
                "findings": [
                    {
                        "finding": fingerprint(match.finding),
                        "file": match.finding.file,
                        "line": match.finding.line,
                        "category": match.finding.category,
                        "level": int(match.finding.level),
                        "severity": match.finding.severity,
                        "status": match.finding.status,
                        "near_line": match.near.first_line if match.near else None,
                        "catches": match.catches,
                        "verdict": match.verdict,
                        "read": match.reading is not None,
                    }
                    for match in match_findings(run.case, run.findings, readings)
                ],
                "result": run.result.model_dump(mode="json") if run.result else None,
            }
        )
    data = {
        "format": RESULTS_FORMAT,
        "version": version,
        "settings": settings_line,
        "runs": runs,
        "reviews": reviews,
    }
    return json.dumps(data, indent=2)


class Finished(NamedTuple):
    """A finished evaluation, read back from its results."""

    case_runs: list[CaseRun]
    runs: int
    settings_line: str
    version: str | None  # the agent's version that made the reviews, if it was recorded


def load_results(folder: Path, cases: tuple[Case, ...]) -> Finished:
    """The reviews of a finished evaluation, its number of runs, its settings line and the
    version of the agent that made them.

    Each review is paired with its case again. A case changed since the evaluation ran is
    refused: its findings were made for other code, so their lines no longer fit.
    """
    path = folder / RESULTS_FILE
    if not path.is_file():
        raise SetupError(
            f"There's no {RESULTS_FILE} in {folder}.",
            "Give the folder an evaluation wrote, like eval/results/20261116-150000.",
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise SetupError(f"{path} isn't UTF-8 text.", "Save it as UTF-8.") from None
    except json.JSONDecodeError as error:
        raise SetupError(f"{path} isn't valid JSON: {error}", "Run the evaluation again.") from None
    if not isinstance(data, dict) or data.get("format") != RESULTS_FORMAT:
        raise SetupError(
            f"{path} was written by an earlier version, which didn't keep the reviews in full.",
            "Run the evaluation again to score it with the readings.",
        )
    missing = [key for key in ("reviews", "runs", "settings") if key not in data]
    if missing:
        raise _damaged(path, f"it has no {missing[0]!r}")
    if not isinstance(data["reviews"], list):
        raise _damaged(path, "its reviews aren't a list")
    by_name = {case.name: case for case in cases}
    case_runs = [
        _case_run(path, number, review, by_name)
        for number, review in enumerate(data["reviews"], start=1)
    ]
    version = data.get("version")  # results written before 0.3.0 don't record it
    return Finished(
        case_runs, data["runs"], data["settings"], version if isinstance(version, str) else None
    )


def _case_run(path: Path, number: int, review: Any, by_name: dict[str, Case]) -> CaseRun:
    """Review `number` of the results, paired with its case again."""
    if not isinstance(review, dict):
        raise _damaged(path, f"review {number} isn't a review")
    if not isinstance(review.get("case"), str):
        raise _damaged(path, f"review {number} has no case name")
    run = f", run {review['run']}" if "run" in review else ""
    which = f"review {number} ({review['case']}{run})"
    try:
        case = by_name.get(review["case"])
        if case is None:
            raise SetupError(
                f"The case {review['case']} in {path} isn't in the cases folder.",
                "Give the cases folder the evaluation ran on.",
            )
        raw = review["result"]
        result = None if raw is None else ReviewResult.model_validate(raw)
        # The digest of the whole case, since #105; results written before only had the
        # diff's made-up commit id to tell.
        digest = review.get("case_digest")
        if digest is not None:
            changed = digest != case.digest
        else:
            changed = result is not None and (
                result.pull_request.head_sha != case.pull_request.head_sha
            )
        if changed:
            raise SetupError(
                f"The case {case.name} changed after this evaluation ran (its case.yaml or "
                "a file in its base/ or head/), so its reviews no longer fit it.",
                "Run the evaluation again.",
            )
        return CaseRun(case, review["run"], result, review["incomplete"], review["seconds"], digest)
    except KeyError as error:
        raise _damaged(path, f"{which} has no {error.args[0]!r}") from None
    except ValidationError as error:
        problems = invalid_values(error, field_place, most=DAMAGE_SHOWN)
        raise _damaged(path, f"{which} holds a review that isn't valid: {problems}") from None


def _damaged(path: Path, problem: str) -> SetupError:
    return SetupError(f"{path} is damaged: {problem}.", "Run the evaluation again.")
