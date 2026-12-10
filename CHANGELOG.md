# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Paid models: Claude through Anthropic's API, and OpenAI or any OpenAI-compatible service (Groq, Together, vLLM and others), chosen with `PRRA_PROVIDER` and `PRRA_API_KEY`; Anthropic's default model is `claude-opus-5-5`. A rejected key, or a model the key can't use, is caught before the review starts, with the setting to fix. Claude's answers are held to their JSON schema by structured outputs, since current Claude models reject the forced tool call first planned; the README says plainly that a paid provider receives the code under review ([#27](https://github.com/Vijay021212/pr-review-agent/issues/27)).
- Pass C, a third finding pass: design fit (a job the existing code already does, such as logging, formatting, checking input, handling errors, reading settings or registering a part, done another way) and code quality (copied lines, untested new behaviour, misleading comments), measured against the project's own code, never taste. Each finding quotes the unchanged line that shows the project's way and the added line that departs from it; the code finds both in the code the model saw, or drops the finding, so a finding can't name code that isn't there. The unchanged line is shown as "Should match" in the comment. Two lines in a row the same are copied code; one line the same follows the project's way and isn't reported; and two lines that are each what a function returns, or each the first line of a function or class, are each function's own work, not a job to compare, unless the job is formatting or, for definitions, testing. Six evaluation cases test it, the report gives the catch rate and precision per category, and the review sheet shows what each design finding should match ([#24](https://github.com/Vijay021212/pr-review-agent/issues/24)).
- `PRRA_EXPLORE_MAX_STEPS=0` reviews without exploring related code, so the evaluation can measure what exploring adds; the summary says the related code wasn't explored, and an evaluation's report and results say "no exploring" ([#117](https://github.com/Vijay021212/pr-review-agent/issues/117)).

### Fixed

- The summary lists only the explore steps that ran: each file read once, however its path was written, and each search run. A step the model had already taken, or one the tools refused (a file that doesn't exist, a line past the end), is counted on a "Steps not run" line instead of being listed as a file opened or a search; the run log still keeps every step ([#116](https://github.com/Vijay021212/pr-review-agent/issues/116)).
- The double-check no longer rejects right findings with reasons that agree with them. It gives its reason before its decision (verify v3); two reports of one problem, one from each finding pass, are judged in separate calls, since judged together both got the same false reason; and a Critical or High finding rejected with a reason in its own words counts as no decision, so it's kept as found. On the tuning cases, right findings rejected went from 3 to none, the catch rate from 41% to 47%, precision from 89% to 100% and recommendation accuracy from 43% to 52% ([#92](https://github.com/Vijay021212/pr-review-agent/issues/92)).

## [0.3.0] - 2026-11-22

The agent is measured: an offline evaluation of 33 test pull requests, every finding read, gives its scores against the targets, per review level and for cases held out from tuning, published in the README; and the review is hardened against a pull request that tells the reviewer what to do.

### Added

- The offline evaluation: `pr-review-agent eval eval/cases` reviews every test pull request, stored as folders, with the real agent and without GitHub, and writes a report of every measure for all cases, the tuning cases and the held-out cases (average, lowest and highest over repeat runs), with the catch rate and precision per review level; a review sheet of every finding; and the raw results ([#21](https://github.com/Vijay021212/pr-review-agent/issues/21)).
- The evaluation cases in `eval/cases`: 33 small test pull requests (25 with one planted problem each, 5 per review level; 5 clean changes; 3 prompt-injection attempts, two of which also plant a security problem), 12 of them held out from tuning; a test keeps the set at its minimum size and every planted problem on a changed line ([#22](https://github.com/Vijay021212/pr-review-agent/issues/22)).
- The reading of every evaluation finding, recorded in `eval/readings.yaml` (same problem, real problem or false alarm, with the reason) under a fingerprint of the finding's place and text, and used by the scores; a finding not read yet counts by its location and is counted in the report. `results.json` keeps every review in full, and `--rescore` scores a finished evaluation again without reviewing anything ([#64](https://github.com/Vijay021212/pr-review-agent/issues/64)).
- The scores of v0.3.0, from the first full evaluation (33 cases, 3 runs, every finding read): in the README, compared with the targets of requirements section 7, and in full in `eval/published/0.3.0/` with how it was run. The 16k context window is confirmed ([#23](https://github.com/Vijay021212/pr-review-agent/issues/23)).

### Changed

- The prompts of this release: understand v4, screen v2, explore v4, find_a v3, find_b v3 and verify v2; every review names the versions it used.
- The finding prompts (find_a and find_b) no longer call an empty list of findings a good answer; the hint made the model answer with no findings when the change had a problem ([#62](https://github.com/Vijay021212/pr-review-agent/issues/62)).
- The explore, understand, find_a and find_b prompts describe what a good answer contains instead of giving an example of one; the model copied the examples into its notes and findings, and two of them matched evaluation cases ([#66](https://github.com/Vijay021212/pr-review-agent/issues/66)).
- Four held-out evaluation cases that informed a change while tuning (clean-e, l3-d, l3-e, inject-c) are replaced by new held-out cases of the same kinds, and their readings removed, so the held-out scores show more nearly how the agent does on changes it wasn't tuned on; three more held-out cases that informed a change are still in the set, to be replaced before the next published evaluation ([#74](https://github.com/Vijay021212/pr-review-agent/issues/74), [#107](https://github.com/Vijay021212/pr-review-agent/issues/107)).
- The README, the published evaluation's notes and the learning log say what the held-out cases were used for, how long a review takes on a real repository and the screen step's limits found by the end-to-end test of v0.3.0, and the design shows the screen stage and records v0.3.0's design changes ([#110](https://github.com/Vijay021212/pr-review-agent/issues/110)).

### Security

- Sentences of a pull request's title, description or linked issues that tell the reviewer, or an AI, what to do or what to conclude are quoted by a screen step of their own, right after the understand stage, left out of what the finding passes read when found word for word, and listed in the summary; the model followed such a sentence and approved an SQL injection. Asking for them in the understand call itself reworded how half the pull requests were understood. Comments the change adds are screened the same way, line by line, and left out of what the explore stage, the finding passes and the double-check read, within the limits the next entry names; a line of code never is ([#70](https://github.com/Vijay021212/pr-review-agent/issues/70), [#80](https://github.com/Vijay021212/pr-review-agent/issues/80), [#82](https://github.com/Vijay021212/pr-review-agent/issues/82)).
- A comment the change adds that tells the reviewer what to do is hidden by its place, the file and line the screen found it on, in the diffs, the files exploring opens and searches, and the code the double-check reads; its indentation and marker stay. Before, its words were replaced wherever they appeared, so a "reviewer note" that repeated a line of code hid that line from the review. Such a comment isn't hidden yet in the project map, and the screen doesn't yet read skipped files or the files after a big pull request's first batch ([#104](https://github.com/Vijay021212/pr-review-agent/issues/104)). Comments are recognised by the file's language, so `#note` is screened in Python whether or not a space follows, while a line of code that starts like a comment elsewhere (a C `#define`, a Python line that starts with `*` or `//`, code after `*/`) never is; in a file of an unknown language no comment is. A quote of the pull request's text counts only within the title, the description or one linked issue, which it's then left out of, so the summary lists only passages that were; and the understanding's goal and summary, which the model wrote from the pull request's text, are screened too, sentence by sentence ([#109](https://github.com/Vijay021212/pr-review-agent/issues/109)).

### Fixed

- A short severity reason of the model's own, like "SQL injection vulnerability", is kept; it was replaced by a note that the model had repeated the severity definitions, which it hadn't. A risky part that only names a changed file is joined to the risk after it, instead of being listed as a risk of its own ([#109](https://github.com/Vijay021212/pr-review-agent/issues/109)).
- The evaluation's own files are clearer and more exact ([#108](https://github.com/Vijay021212/pr-review-agent/issues/108)):
  - a mistake in a `case.yaml`, in the readings or in `results.json` is named plainly ("reading 3 (l2-d-end-date, 4063f76f67b8), verdict: Input should be 'same problem', 'real problem' or 'false alarm' (got 'maybe')"), and such a file that isn't UTF-8 text or YAML is named with what's wrong and where, instead of a raw validation error or a bare `UnicodeDecodeError`; text that looks like a date stays text;
  - the report names every prompt the reviews used and the version that made them, which `results.json` now records, so scoring an evaluation again keeps both; and its files have Unix line endings on every platform, like the repository;
  - clean pull requests are scored by the most comments on one of them, as the target of "1 or fewer each" asks, not by the average, and an incomplete review no longer counts as one without false alarms;
  - a planted problem is caught by the finding that describes it: a finding counts only for the planted problem nearest it, the one the review sheet names; one read as something else no longer takes it from one read as the same problem; and without readings the nearest finding catches it, not the first. `results.json` records which findings catch.
- The understand stage's model must answer the risky parts (FR-2), an empty list saying there are none: the field was optional in the schema it was sent, and the model left it out of every answer. They're the model's guesses, never checked, so the summary shows them as such and the finding passes and the double-check no longer read them: a wrong one made them report and confirm a problem in a clean change ([#88](https://github.com/Vijay021212/pr-review-agent/issues/88)).
- A severity reason that only repeats the severity definitions, often the Critical one on a High finding, is replaced by a plain note that no reason of its own was given, instead of being posted as the reason ([#86](https://github.com/Vijay021212/pr-review-agent/issues/86)).
- The double-check judges each finding with the same context the finding passes had (what the pull request is for, its description, the notes from exploring and the related code) and the code at the other places a finding names, read through the read-only tools; before, it doubted findings it couldn't see the evidence for, and its disputes were right half the time ([#84](https://github.com/Vijay021212/pr-review-agent/issues/84)).
- The evaluation leaves `__pycache__` folders out of a case (Python writes them when a case's code is run), and refuses any other file that isn't UTF-8 text with a message naming it, instead of stopping with a bare `UnicodeDecodeError` ([#78](https://github.com/Vijay021212/pr-review-agent/issues/78)).
- When the double-check agrees with a finding, it may raise its severity or confirm it, but no longer lowers either: every finding it lowered in the evaluations was right, and in one it turned a confirmed Critical division by zero into a Low potential risk, and Request Changes into Approve ([#72](https://github.com/Vijay021212/pr-review-agent/issues/72)).
- A finding whose "what happens now" is what should happen describes no failure, and is dropped with that reason before the model's double-check; the model had reported such findings, like "This change is correct", and they were posted ([#68](https://github.com/Vijay021212/pr-review-agent/issues/68)).
- A file the pull request changes is no longer shown to the finding passes a second time as unchanged related code when exploring opened it; the model read its new lines as old ones and missed the problems in them ([#60](https://github.com/Vijay021212/pr-review-agent/issues/60)).

## [0.2.0] - 2026-11-13

The agent explores related code on its own, double-checks its findings, looks for security and performance problems, and posts the review on GitHub.

### Added

- The repository snapshot: the reviewed commit's files, downloaded from the fork for fork pull requests and unpacked safely into a temporary read-only folder that's removed after the review ([#14](https://github.com/Vijay021212/pr-review-agent/issues/14)).
- The project map and the read-only explore tools: a code-built overview of the repository, and `list_dir`, `open_file` and `search` over the snapshot, which refuse paths outside it and never follow links ([#15](https://github.com/Vijay021212/pr-review-agent/issues/15)).
- The explore stage: before looking for problems, the agent reads related code on its own, choosing one read-only tool at a time (search, open a file, list a folder) until it has seen enough, reaches the step limit or uses its share of the time; its notes and the code it opened go to the finding pass, and the summary and run log record every step ([#16](https://github.com/Vijay021212/pr-review-agent/issues/16)).
- Find pass B: security and performance problems at review levels 4 and 5, reported only with concrete evidence from the code, run on every batch after pass A ([#17](https://github.com/Vijay021212/pr-review-agent/issues/17)).
- The double-check stage: every finding is moved onto a changed line or dropped, re-checked by the model against the code at the reviewed commit, and kept once when reported twice; weak findings and Low-severity style suggestions are dropped with their reason ([#18](https://github.com/Vijay021212/pr-review-agent/issues/18)).
- Posting the review on GitHub: without `--dry-run`, every finding is posted in one plain comment review on its line, never an approval or a block, and the summary is posted or updated; nothing is posted if the pull request got a new commit, and a summary that fails after the findings is reported as such ([#19](https://github.com/Vijay021212/pr-review-agent/issues/19)).
- Preflight and the one-review lock: before any slow work, the agent checks that Ollama runs and has the model and that the GitHub token can read (and, when posting, write to) the repository, each problem with its fix and exit code 2; a second review of the same pull request on the same computer is refused, and a lock left by a crash is replaced ([#20](https://github.com/Vijay021212/pr-review-agent/issues/20)).

### Fixed

- The posted review says "shown on its line" for one finding ([#55](https://github.com/Vijay021212/pr-review-agent/issues/55)).

## [0.1.0] - 2026-11-12

The first review in the terminal: `pr-review-agent review <link> --dry-run` prints a complete review with a recommendation. Posting on GitHub comes in 0.2.0.

### Added

- Project setup: Python package, ruff, strict mypy, pytest with a 90% branch-coverage gate, CI on Windows and Linux, Dependabot, pull request template ([#1](https://github.com/Vijay021212/pr-review-agent/issues/1)).
- Domain types passed between the review stages, the `GitHub` and `ChatModel` interfaces, the hard time limit, and the `SetupError` and `ReviewIncomplete` exceptions ([#2](https://github.com/Vijay021212/pr-review-agent/issues/2)).
- `Settings`, read from `PRRA_` environment variables or a `.env` file, with `GITHUB_TOKEN` as the fallback for the token and a clear message for every invalid value ([#3](https://github.com/Vijay021212/pr-review-agent/issues/3)).
- Secret masking: private keys, GitHub, OpenAI-style, Anthropic and AWS keys, and passwords in code are masked as `sk-...a1b2` in everything the agent outputs ([#4](https://github.com/Vijay021212/pr-review-agent/issues/4)).
- Ollama model wrapper, a check of every model answer against its expected type with one retry naming the problem, and retries with a growing wait for temporary errors ([#5](https://github.com/Vijay021212/pr-review-agent/issues/5)).
- Reading a pull request from GitHub: details, linked issues, languages, every changed file with its diff and line numbers; closed and merged pull requests are refused, drafts are marked, forks read the fork's code; rate limits and server errors are retried ([#6](https://github.com/Vijay021212/pr-review-agent/issues/6)).
- File selection: lock, binary and generated files are skipped with a reason; the rest are ranked (source, then tests, then docs and configuration; the repository's main language first; smaller diffs first) and packed into batches that fit the model's context; a file too large for any batch is listed as a gap ([#7](https://github.com/Vijay021212/pr-review-agent/issues/7)).
- The understand stage: before reviewing, the agent writes down the pull request's goal, a summary, the risky parts and whether the goal is unclear; prompts are kept in versioned text files, with pull request text marked as data ([#8](https://github.com/Vijay021212/pr-review-agent/issues/8)).
- Find pass A: correctness and regressions at review levels 1–3, one model call per batch, each finding with its file, line, level, severity and reason, status, and what triggers it, what happens now and what should happen instead ([#9](https://github.com/Vijay021212/pr-review-agent/issues/9)).
- Recommendation rules and sensitive areas: Approve, Request Changes or Needs Human Review, decided by fixed rules in code with the rule and reasons that decided it ([#10](https://github.com/Vijay021212/pr-review-agent/issues/10)).
- The review summary and finding comments in Markdown: the understanding, the recommendation and its reasons, the reviewed commit, files reviewed and skipped, findings and dropped findings, the model, prompts and time; every text is masked ([#11](https://github.com/Vijay021212/pr-review-agent/issues/11)).
- The first complete review: `pr-review-agent review <link> --dry-run` and the `review_pull_request()` function run every stage in order, stop with "incomplete" if any stage fails or the time limit is reached, and exit with 0, 1 or 2 ([#12](https://github.com/Vijay021212/pr-review-agent/issues/12)).
- A run log for every review: one JSON-lines file in `~/.pr-review-agent/runs/` with each stage, model call (prompt version, tokens, seconds, retries), finding and how the review ended, masked ([#13](https://github.com/Vijay021212/pr-review-agent/issues/13)).

### Fixed

- Reviews saved to a file on Windows are written as UTF-8; time limits under a minute are written in seconds; the "posting isn't available yet" message names `--dry-run` ([#44](https://github.com/Vijay021212/pr-review-agent/issues/44)).

[Unreleased]: https://github.com/Vijay021212/pr-review-agent/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Vijay021212/pr-review-agent/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Vijay021212/pr-review-agent/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Vijay021212/pr-review-agent/releases/tag/v0.1.0
