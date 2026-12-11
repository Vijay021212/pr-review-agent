# Python API

pr-review-agent can be used from Python code as well as from the command line (FR-24). The command line is built on the same function, so both behave the same.

**The public API is exactly what `pr_review_agent` exports**, the eleven names below. Everything else in the package is internal and can change in any release. The public API follows [Semantic Versioning](https://semver.org/): it changes incompatibly only in a new major version, and a test fails when it changes without a new version (`tests/test_public_api.py`). The package ships a `py.typed` marker, so type checkers see its types.

## Installing

The package is installed from GitHub; it isn't published to PyPI (owner's decision, 2026-12-09). Pin a release tag:

```powershell
pip install "git+https://github.com/Vijay021212/pr-review-agent@v1.0.0"
```

The review needs what the command line needs: a model (Ollama on your computer by default) and a GitHub token for anything other than a public pull request's dry run. See the README's setup.

## Reviewing a pull request

### `review_pull_request`

```
review_pull_request(link: str, *, settings: Settings | None = None, dry_run: bool = False) -> ReviewResult
```

Runs a whole review of the pull request at `link` and returns everything it produced. With no `settings`, they're read from the `PRRA_` environment variables and `.env`, as for the command line. Without `dry_run`, the findings and the summary are posted on the pull request; with `dry_run=True` nothing is written to GitHub.

```python
from pr_review_agent import review_pull_request

result = review_pull_request("https://github.com/owner/repo/pull/7", dry_run=True)
print(result.recommendation.value)  # "Approve", "Request Changes" or "Needs Human Review"
for finding in result.findings.kept:
    print(f"{finding.file}:{finding.line} {finding.severity}: {finding.explanation}")
```

It raises `SetupError` for a problem you can fix (a bad link, a missing token, a model that isn't installed) and `ReviewIncomplete` when the review can't finish (a step failed, or the time limit was reached). Nothing half-finished is posted.

### `Settings`

The settings of design section 10, as a typed object. Every field can also be set with its `PRRA_` environment variable, for example `PRRA_MODEL`.

| Field | Default | What it is |
|---|---|---|
| `provider` | `"ollama"` | `"ollama"`, `"anthropic"` or `"openai_compatible"` |
| `model` | the provider's default | The model's name |
| `endpoint` | the provider's default | Where the model is served |
| `api_key` | none | The key of a paid provider |
| `github_token` | none | A GitHub token, needed to post and for private repositories |
| `context_tokens` | `16384` | The model's context window |
| `explore_max_steps` | `10` | How many steps exploring may take; `0` reviews without exploring |
| `time_limit_minutes` | `20` | The hard limit of a review |
| `state_dir` | `~/.pr-review-agent` | Where the run logs are kept |

```python
from pr_review_agent import Settings, review_pull_request

settings = Settings(model="qwen2.5-coder:7b", explore_max_steps=5, time_limit_minutes=30)
result = review_pull_request(
    "https://github.com/owner/repo/pull/7", settings=settings, dry_run=True
)
```

## What a review returns

### `ReviewResult`

Everything one review produced: the pull request as it was read (`pull_request`), what was reviewed and skipped (`scope`), what the pull request is for (`understanding`), what exploring found (`explored`), the findings (`findings`), the recommendation (`recommendation`), the model and prompt versions used (`provider`, `model`, `prompt_versions`), how long each stage took (`timings`), whether it was a dry run (`dry_run`), and the links of the posted review and summary (`review_url`, `summary_url`, `None` for a dry run).

```python
from pr_review_agent import ReviewResult, review_pull_request

result: ReviewResult = review_pull_request("https://github.com/owner/repo/pull/7", dry_run=True)
print(f"Reviewed {result.pull_request.head_sha[:7]} with {result.model}")
print(sum(timing.seconds for timing in result.timings), "seconds")
```

### `Understanding`

What the pull request is for, written before looking for problems (FR-2): its `goal`, a plain `summary`, the `risky_parts` (guesses, shown to the person only), whether the goal is unclear (`goal_unclear`) and where it came from (`goal_source`), and what the screen left out because it told the reviewer what to do (`addressed_to_reviewer`, `left_out_lines`).

```python
from pr_review_agent import Understanding


def describe(understanding: Understanding) -> str:
    unclear = " (unclear)" if understanding.goal_unclear else ""
    return f"Goal{unclear}: {understanding.goal}"
```

### `CheckedFindings`

The findings after the double-check: the ones posted (`kept`), the ones dropped with their reasons (`dropped`), and the ones already posted by an earlier review, or on a thread a person marked as resolved (`repeated`).

```python
from pr_review_agent import CheckedFindings


def report(findings: CheckedFindings) -> None:
    print(len(findings.kept), "posted")
    for dropped in findings.dropped:
        print("dropped:", dropped.reason)
```

### `Finding`

One problem on one line (FR-9): `file`, `line` and `side` (new or removed code), `category`, review `level`, `severity` with `severity_reason`, `status` (confirmed or potential risk) and `explanation`; for a bug, what triggers it and what happens now and should happen (`trigger`, `current_behaviour`, `expected_behaviour`); a `suggested_fix`; the other places it affects (`affected_places`); for a design-fit or code-quality finding, the existing line it should match (`follows`); and the functions it names that the code doesn't have (`not_found`).

```python
from pr_review_agent import Finding


def one_line(finding: Finding) -> str:
    return f"{finding.file}:{finding.line} [{finding.severity}, {finding.category}] {finding.explanation}"
```

### `Recommendation`

The recommendation and why (FR-12, requirements 5.3): its `value` ("Approve", "Request Changes" or "Needs Human Review"), the number of the `rule` that decided it, and its `reasons`. It's informational: a person makes the final decision.

```python
from pr_review_agent import Recommendation


def explain(recommendation: Recommendation) -> str:
    return f"{recommendation.value} (rule {recommendation.rule}): " + "; ".join(
        recommendation.reasons
    )
```

### `ReviewScope`

Which changed files were reviewed, in which `batches`, and which were `skipped`, each with its reason (FR-3, FR-4). `files` lists the reviewed ones, and `has_gaps` says whether a file was too large to review.

```python
from pr_review_agent import ReviewScope


def gaps(scope: ReviewScope) -> list[str]:
    return [f"{skip.path}: {skip.reason}" for skip in scope.skipped]
```

## Errors

### `SetupError`

Bad input or a setup problem you can fix. Its message says what's wrong and how to fix it. The command line turns it into exit code 2.

```python
from pr_review_agent import SetupError, review_pull_request

try:
    review_pull_request("https://github.com/owner/repo/issues/7", dry_run=True)
except SetupError as error:
    print(error)  # the link isn't a pull request's, and how to give one
```

### `ReviewIncomplete`

The review couldn't be completed: a step failed, a check was switched off, or the time limit was reached (NFR-4). No recommendation is given and nothing half-finished is posted. The command line turns it into exit code 1.

```python
from pr_review_agent import ReviewIncomplete, review_pull_request

try:
    result = review_pull_request("https://github.com/owner/repo/pull/7", dry_run=True)
except ReviewIncomplete as error:
    print("Incomplete:", error)
```

## Version

### `__version__`

The package's version, as a string.

```python
from pr_review_agent import __version__

print(__version__)
```
