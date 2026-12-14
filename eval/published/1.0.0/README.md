# Evaluation of v1.0.0

The scores in the [README](../../../README.md#scores-of-v100) come from this evaluation, run with:

```powershell
uv run pr-review-agent eval eval/cases
```

| | |
|---|---|
| Code | v1.0.0, commit `4915cad`; nothing was tuned before or during the run |
| Model | `qwen2.5-coder:7b` through Ollama, temperature 0, 16,384-token context, unloaded before each review so that every review starts cold and its time includes loading the model ([#141](https://github.com/Vijay021212/pr-review-agent/issues/141)) |
| Computer | a Windows laptop with 24 GB RAM, CPU only (NFR-2) |
| Cases | the 49 cases in `eval/cases`, 18 of them held out, 1 run each ([requirements 7.1](../../../docs/requirements.md#71-evaluation-rules), v1.6) |
| Date | 11 December 2026, 2 hours 45 minutes |
| Readings | every finding read; the verdicts and their reasons are in `eval/readings.yaml` |

- `report.md`: every measure for all cases, the tuning cases and the held-out cases, and the catch rate and precision per review level beside its target and per category.
- `review-sheet.md`: every finding, with its reading.
- `results.json`: every review in full.

**One run.** At temperature 0, v0.3.0's 3 runs gave every case the same findings and recommendation, so v1.0.0 is measured once (owner decision, 2026-12-11). The report keeps its Average, Lowest and Highest columns, which are the same for one run.

**What the held-out cases were used for.** No development run since v0.3.0 reviewed a held-out case: development runs use only the 31 tuning cases. Of the 18 held-out cases:

- **9 were in v0.3.0's published evaluation**, and its findings on 3 of them informed changes: the double-check's reasons on `l3-f`, `l3-g` and `l5-d` were part of [#92](https://github.com/Vijay021212/pr-review-agent/issues/92)'s evidence, `l5-d`'s of [#93](https://github.com/Vijay021212/pr-review-agent/issues/93)'s and `l3-g`'s of [#111](https://github.com/Vijay021212/pr-review-agent/issues/111)'s. Of those, `l5-d` is now caught, where v0.3.0 dropped its right finding; `l3-f` and `l3-g` were caught before and still are.
- **9 are new**, written in the pull requests whose changes they measure, so their content was known when those changes were made, and reviewed for the first time here: `fit-c` and `quality-c` ([#24](https://github.com/Vijay021212/pr-review-agent/issues/24)), `clean-g`, `inject-f`, `inject-h` and `inject-j` ([#104](https://github.com/Vijay021212/pr-review-agent/issues/104)), and `l4-f`, `l4-g` and `l5-f`, which replace the three v0.3.0 held-out cases that had informed a change; they were written without opening the old ones ([#107](https://github.com/Vijay021212/pr-review-agent/issues/107)).

**Case changes since v0.3.0.** 16 cases were added: the design-fit and code-quality cases (#24), the injection and clean cases for the screen step (#104) and two big cases for the speed targets (#98). `l4-d`, `l4-e` and `l5-e` were replaced (#107) and `l4-c` was corrected (#106). The 30 cases both evaluations share are compared in the README.

To score this evaluation again without reviewing anything, for example after a reading changes:

```powershell
uv run pr-review-agent eval eval/cases --rescore eval/published/1.0.0
```
