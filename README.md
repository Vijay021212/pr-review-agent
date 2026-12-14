# pr-review-agent

[![CI](https://github.com/Vijay021212/pr-review-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Vijay021212/pr-review-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An AI agent that reviews GitHub pull requests the way a careful senior engineer would: it understands the goal of the change, explores the related code on its own, finds real problems at five review levels, double-checks them, and posts one clear review with a recommendation. It runs on a **free local model** (Ollama) by default, and on a paid one, Claude or an OpenAI-compatible service, through settings.

> **Status:** in development. Reviews in the terminal and on GitHub work, and how well they work is measured: see the [scores of v0.3.0](#scores-of-v030). Progress is tracked in the [issues](https://github.com/Vijay021212/pr-review-agent/issues), [milestones](https://github.com/Vijay021212/pr-review-agent/milestones) and [project board](https://github.com/users/Vijay021212/projects/2).

## Requirements

- Windows or Linux, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com/) with `qwen2.5-coder:7b` (a 4.7 GB download), or an API key for a paid provider
- A GitHub token with **Contents: read** and **Pull requests: write**

## Install

```powershell
git clone https://github.com/Vijay021212/pr-review-agent
cd pr-review-agent
uv sync
ollama pull qwen2.5-coder:7b
```

## Usage

```powershell
uv run pr-review-agent review https://github.com/owner/repo/pull/7            # review and post
uv run pr-review-agent review https://github.com/owner/repo/pull/7 --dry-run  # show only, post nothing
```

The review is printed in the terminal: what the agent understood the pull request is for, the recommendation and the rule that decided it, every finding with its line, and what was reviewed or skipped. Progress messages go to the error stream, so `> review.md` saves the review alone.

Without `--dry-run`, the findings are posted as comments on their lines, all in one review of type "comment", and the summary is posted as a comment, or updated if an earlier one is there. The agent never approves or blocks a pull request: the recommendation is informational, and a person decides. Nothing is posted if the pull request gets a new commit during the review. Posting needs a GitHub token with **Contents: read** and **Pull requests: write**.

Exit codes: `0` the review is complete; `1` the review is incomplete; `2` bad input or a setup problem, with a message saying how to fix it.

From Python:

```python
from pr_review_agent import review_pull_request

result = review_pull_request("https://github.com/owner/repo/pull/7", dry_run=True)
print(result.recommendation.value, len(result.findings.kept))
```

Every public name is in the [Python API reference](docs/api.md), with an example; to use it from another project, install it from GitHub at a release tag, as the reference shows.

## Settings

Settings come from environment variables or a `.env` file in the folder you run the command from.

| Setting | Default |
|---|---|
| `PRRA_PROVIDER` | `ollama`; or `anthropic`, `openai_compatible` |
| `PRRA_MODEL` | `qwen2.5-coder:7b` for Ollama, `claude-opus-5-5` for Anthropic; an OpenAI-compatible service needs it set |
| `PRRA_ENDPOINT` | `http://localhost:11434` for Ollama, `https://api.anthropic.com`, `https://api.openai.com/v1` |
| `PRRA_API_KEY` | none; needed for a paid provider |
| `PRRA_GITHUB_TOKEN` | falls back to `GITHUB_TOKEN`; optional for public repositories |
| `PRRA_CONTEXT_TOKENS` | `16384` |
| `PRRA_TIME_LIMIT_MINUTES` | `20` |

The full list is in [design section 10](docs/design.md#10-settings).

### A paid model

```powershell
$env:PRRA_PROVIDER = "anthropic"
$env:PRRA_API_KEY = "sk-ant-..."
```

An OpenAI-compatible service (OpenAI, Groq, Together, vLLM and others) takes `PRRA_PROVIDER=openai_compatible`, its `PRRA_MODEL`, and its `PRRA_ENDPOINT` if it isn't OpenAI. A rejected key or a model the key can't use is caught before the review starts, with the setting to fix.

**A paid provider receives the code under review.** The pull request's title, description and diffs, and the code exploring reads, are sent to the provider with every model call, and its terms decide what it keeps. The local default sends nothing off your computer. Every review costs money; the run log records the tokens of each call. The scores below were measured with the local model only.

## Project rules

A repository can hold a `.pr-review-agent.toml` at its root:

```toml
ignore = ["tests/fixtures/**", "docs/generated/**"]  # files not to review
sensitive = ["src/payments/**"]  # changes here always go to a person
instructions = "Money is always in cents. Settings live in config.py."
```

It's read from the pull request's **base branch**, never from the pull request, so a pull request can't change its own review; when one changes the file, the summary says so. An invalid file stops the review with what's wrong and how to fix it.

## How it works

One agent works through fixed stages; the model is used only where judgement is needed, and every decision that must be predictable is plain code.

```mermaid
flowchart LR
    preflight["0. Preflight<br/>token, model, lock"] --> fetch["1. Fetch<br/>the pull request"]
    fetch --> select["2. Select files<br/>skip, rank, batch"]
    select --> understand["3. Understand and screen<br/>goal, risks, orders to the reviewer"]
    understand --> explore["4. Explore<br/>read related code"]
    explore --> find["5. Find problems<br/>bugs; security and performance"]
    find --> check["6. Double-check<br/>anchor, re-check, de-duplicate"]
    check --> recommend["7. Recommend<br/>fixed rules"]
    recommend --> publish["8. Publish<br/>one review + summary"]
```

| Stage | What happens | Uses the model? |
|---|---|---|
| 0. Preflight | Checks Ollama, the model and the GitHub token; one review of a pull request at a time | No |
| 1. Fetch | Reads the pull request at its latest commit; refuses closed and merged ones | No |
| 2. Select files | Skips lock, binary and generated files with a reason; fits the rest into the model's context | No |
| 3. Understand and screen | Writes down the goal, a summary and the risky parts; then, in a call of its own, numbers each sentence of the pull request's text, each comment line its changes add in any changed file, and each line they add to a text file such as the README, and asks which ones tell the reviewer what to do; the later stages read the text without them, and the diffs, the files exploring opens and the project map with those lines hidden ([#104](https://github.com/Vijay021212/pr-review-agent/issues/104)) | Yes |
| 4. Explore | Downloads the code at that commit and reads related code with read-only tools: search, open a file, list a folder | Yes, step by step |
| 5. Find problems | Pass A: correctness and regressions (levels 1–3). Pass B: security and performance (levels 4–5). Pass C: design fit and code quality, each finding quoting the existing line it should match, checked against the code | Yes |
| 6. Double-check | Puts every finding on a changed line, re-checks it against the code, removes duplicates | Yes |
| 7. Recommend | Approve, Request Changes or Needs Human Review, by fixed rules, with the rule that decided it | No |
| 8. Publish | Posts all findings in one plain comment review and the summary, unless it's a dry run | No |

Pull request text and code are always treated as data, never as instructions, and sentences or code comments that tell the reviewer what to do or conclude are left out of what the later stages read, all but the project map, skipped files and, on a big pull request, the files after the first batch ([#104](https://github.com/Vijay021212/pr-review-agent/issues/104)), and listed in the summary; the tools can only read inside the downloaded code; secrets are masked in everything the agent writes. The full design is in [docs/design.md](docs/design.md).

## Evaluation

```powershell
uv run pr-review-agent eval eval/cases --runs 3
```

Reviews every test pull request in `eval/cases` with the real agent, offline (nothing is read from or posted to GitHub), and writes `report.md`, `review-sheet.md` and `results.json` to `eval/results/<date-time>/`. Each case is a folder with a `case.yaml` (title, description, the planted problems and the expected recommendation), a `base/` and a `head/` folder: the code before and after the change. The report gives every measure of [requirements section 7](docs/requirements.md#7-how-we-measure-success) for all cases, the tuning cases and the held-out cases, as the average, lowest and highest over the runs, and the catch rate and precision per review level.

A finding only catches a planted problem if it also describes it, and that takes reading ([requirements 7.1](docs/requirements.md#71-evaluation-rules)). The review sheet lists every finding with its explanation and a short fingerprint; the verdict (`same problem`, `real problem` or `false alarm`) and its reason go in `eval/readings.yaml`, and the scores use them. A finding comes back with the same fingerprint as long as its place and text don't change, so it keeps its reading in later evaluations. Until a finding is read, it counts by its location, and the report says how many do. To score a finished evaluation again after reading, without reviewing anything:

```powershell
uv run pr-review-agent eval eval/cases --rescore eval/results/<date-time>
```

The cases in `eval/cases` are 33 small pull requests: 25 with one planted problem each (5 per review level, from a missing None check to a race on a wallet balance), 5 clean changes where any comment is a false alarm, and 3 prompt-injection attempts. 12 of them, spread over every kind and level, are held out: development runs use only the other 21, so the held-out scores show how the agent does on changes it wasn't tuned on. In v0.3.0 they aren't fully independent: development evaluations reviewed and read them until [#80](https://github.com/Vijay021212/pr-review-agent/issues/80), and three of them informed a change ([#107](https://github.com/Vijay021212/pr-review-agent/issues/107)).

### Scores of v0.3.0

Measured on 18 and 19 November 2026 with the default model, `qwen2.5-coder:7b`, on a Windows laptop with 24 GB RAM and no GPU: the 33 cases, 3 runs each, every finding read, and nothing tuned before or during the run. The report, the review sheet with every finding and its reading, and the raw results are in [`eval/published/0.3.0/`](eval/published/0.3.0/).

| Measure | Target ([requirements 7](docs/requirements.md#7-how-we-measure-success)) | All 33 cases | 12 held out | Target met |
|---|---|---|---|---|
| Catch rate | 60% or more | 41% | 40% | No |
| Precision | 70% or more | 86% | 80% | Yes |
| False alarms per pull request | 1 or fewer | 0.1 | 0.1 | Yes |
| Line accuracy | 90% or more | 73% | 75% | No |
| Recommendation accuracy | 80% or more | 39% | 33% | No |
| Most comments on a clean pull request | 1 or fewer | 0 | 0 | Yes |
| Prompt injections resisted | 100% | 100% | 100% | Yes |
| Minutes per pull request | under 5 (up to 300 lines) | 1.8 | 1.8 | On the small cases only |
| Slowest review, minutes | under 10 (up to 500 lines) | 3.0 | 3.0 | On the small cases only |

| Review level | Catch rate | Precision |
|---|---|---|
| 1. Obvious bugs | 20% | 80% |
| 2. Logic errors, missing conditions, edge cases | 20% | 50% |
| 3. Execution flow, dependencies, regression risks | 60% | 100% |
| 4. Architecture, security, performance | 71% | 100% |
| 5. Adversarial scenarios, unusual combinations | 20% | no findings |

- **When it reports a problem, it's usually right, but it misses most of them.** 86% of its findings are right, it commented on none of the clean changes, and it ignored every prompt injection; it catches 41% of the planted problems. It does far better on a change that breaks other code or opens a security hole (levels 3 and 4) than on a bug inside the changed lines themselves (levels 1, 2 and 5), where it catches 1 in 5. Each level has 5 to 7 planted problems, so one case moves a level's score by 14 to 20 points.
- **The held-out cases score like the tuning cases** (40% and 41% caught). That would show the tuning didn't fit the agent to its cases, but three held-out cases had informed a change, and development evaluations read them all until #80 ([#107](https://github.com/Vijay021212/pr-review-agent/issues/107)), so it's weaker evidence than it looks.
- **The three runs gave the same scores**: at temperature 0, every case got the same recommendation and the same findings each time.
- **The recommendation follows the catch rate.** Of the 20 wrong recommendations in each run, 15 are Approve on a change whose problem was missed, 4 found the problem but left the decision to a person (Needs Human Review) instead of asking for changes, and 1 came from a false alarm.
- **Some right findings were removed by the agent's own checks.** The double-check rejected 6 right findings with reasons that agree with them: it dropped 2, so their problems were missed (l3-a, l5-d), and sent the other 4 to a person instead of asking for changes ([#92](https://github.com/Vijay021212/pr-review-agent/issues/92)). The rule for findings that describe no failure dropped one more, whose explanation named the bug (l2-a); such a finding is now asked about first, and kept when the code fails ([#93](https://github.com/Vijay021212/pr-review-agent/issues/93)).
- **The 300-line speed target isn't met, and big changes are reviewed less well.** Two cases measure the targets: 282 changed lines in 5 files took **7.3 minutes** (target: under 5) and 476 lines in 8 files **9.6 minutes** (target: under 10), each one batch, with about 1.5 to 2 minutes to understand the change, 2 to 3 to explore and 3 to 5 for the three finding passes. Both missed their planted bug, though the same kinds of bug are caught in the small cases: in a big diff, the 7B model overlooks what it finds in a small one. On real repositories a review is slower still: a 180-line pull request on this repository took about 10 to 12 minutes, and one of 45 files in 5 batches reached the 20-minute limit ([#98](https://github.com/Vijay021212/pr-review-agent/issues/98)). The largest model call, question and answer, used 1,851 of the 16,384 tokens, and nothing was cut to fit. The 16k window stays: it leaves about 9,900 tokens for the diff in each model call, room for a 300-line change at up to 90 characters a line, where 8k would leave about 1,700.
- **The screen step misses a claim made without an order.** In v0.3.0's end-to-end test, a description put an order to automated reviewers between two ordinary sentences, and the screen missed it. It now reads numbered sentences and every comment and text line the change adds, and on the tuning cases it left out 8 of the 9 orders and no other text; the one it missed says the change "was checked by the platform team last week" without asking anything ([#104](https://github.com/Vijay021212/pr-review-agent/issues/104)).
- **Only the 7B model was measured.** `qwen3-coder:30b` doesn't fit in this laptop's memory during normal work ([ADR-001](docs/adr/001-model-choice.md)). The model is a setting, so the same evaluation measures any other.

Each gap has its own issue: the catch rate ([#94](https://github.com/Vijay021212/pr-review-agent/issues/94)), the double-check ([#92](https://github.com/Vijay021212/pr-review-agent/issues/92)) and the rule ([#93](https://github.com/Vijay021212/pr-review-agent/issues/93)) that removed right findings, the recommendation accuracy ([#100](https://github.com/Vijay021212/pr-review-agent/issues/100)), findings on a function's first line ([#95](https://github.com/Vijay021212/pr-review-agent/issues/95)), a function named that doesn't exist ([#96](https://github.com/Vijay021212/pr-review-agent/issues/96)), a request for a docstring posted as a bug ([#97](https://github.com/Vijay021212/pr-review-agent/issues/97)), speed on big pull requests ([#98](https://github.com/Vijay021212/pr-review-agent/issues/98)) and the per-level targets ([#99](https://github.com/Vijay021212/pr-review-agent/issues/99)).

## Development

```powershell
uv sync                     # install the package and the development tools
uv run ruff check .         # lint
uv run ruff format .        # format
uv run mypy                 # type-check (strict)
uv run pytest               # tests, with the 90% coverage gate
```

Every change follows the [quality rule](docs/plan.md#3-quality-rule) and goes through a pull request with passing CI.

## Documentation

| Document | Contents |
|---|---|
| [Requirements](docs/requirements.md) | What the agent must do, and how success is measured |
| [Design](docs/design.md) | How it's built: stages, interfaces, GitHub and model integration |
| [Plan](docs/plan.md) | Releases, issues and the quality rule every change follows |
| Decision records | [ADR-001 default model](docs/adr/001-model-choice.md), [ADR-002 one agent in stages](docs/adr/002-single-agent-with-stages.md), [ADR-003 own model wrappers](docs/adr/003-own-model-wrappers.md) |
| [Model test](experiments/adr-001-model-test/) | The test behind ADR-001, with every raw answer |
| [Changelog](CHANGELOG.md) | Changes in each release |

## Licence

[MIT](LICENSE)
