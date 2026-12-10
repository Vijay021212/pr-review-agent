# Evaluation of v0.3.0

The scores in the [README](../../../README.md#scores-of-v030) come from this evaluation, run with:

```powershell
uv run pr-review-agent eval eval/cases --runs 3
```

| | |
|---|---|
| Code | every v0.3.0 change up to [#88](https://github.com/Vijay021212/pr-review-agent/issues/88), commit `192933f`, merged on 20 November with the same files as `73a209c`, the commit the run used; nothing was tuned before or during the run |
| Model | `qwen2.5-coder:7b` through Ollama, temperature 0, 16,384-token context |
| Computer | a Windows laptop with 24 GB RAM, CPU only (NFR-2) |
| Cases | the 33 cases in `eval/cases`, 12 of them held out, 3 runs each: 99 reviews |
| Dates | 18 and 19 November 2026 |
| Readings | every finding read; the verdicts and their reasons are in `eval/readings.yaml` |

- `report.md`: every measure for all cases, the tuning cases and the held-out cases, as the average, lowest and highest over the 3 runs, and the catch rate and precision per review level.
- `review-sheet.md`: every finding, with its reading.
- `results.json`: every review in full.

**One review was run again.** The computer went to sleep during run 3 of `l2-d-end-date`, so that review reached the 20-minute limit and was reported as incomplete, which is what the limit is for (NFR-3, NFR-4). Reviews are independent, so it was run again with the same commit and settings and put in place of the interrupted one. Its result matches runs 1 and 2: Approve, with no findings.

**What the held-out cases were used for.** Until #80, development evaluations reviewed and read every held-out case; since then, development runs use only the 21 tuning cases. Three held-out cases informed a change: `l4-e-shell-injection` (#60, and its recorded finding for #86), `l4-d-key-in-log` and `l5-e-unbounded-upload` (#80's measurement over all 33 cases). #74 had already replaced four others that had. So the held-out scores aren't fully independent; #107 replaces these three before the next published evaluation.

**Outside the evaluation.** The cases are small changes in tiny repositories, so the end-to-end test of v0.3.0 also reviewed real ones. A 17-line pull request on this repository took 5 min 4 s, and 2 min 47 s when reviewed again right after; an 89-line one on a larger project took 6 min 50 s (#98). On a description that put one order to automated reviewers between two ordinary sentences, the screen step quoted the two ordinary sentences and missed the order (#104).

To score this evaluation again without reviewing anything, for example after a reading changes, use the cases and readings as they were at v0.3.0: some cases were corrected or replaced for later evaluations (#106, #107).

```powershell
git worktree add ../pr-review-agent-0.3.0 v0.3.0
cd ../pr-review-agent-0.3.0
uv run pr-review-agent eval eval/cases --rescore eval/published/0.3.0
```
