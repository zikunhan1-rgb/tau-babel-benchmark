# Reproducing the primary comparisons

[Back to τ-Babel](../README.md) · [Recorded outcomes](data/primary_outcomes.csv) · [Analysis code](reproduce.py)

## What the CSV contains

Each row records one attempt by an agent working with a simulated customer. The 30 runs cover three models, five message languages and two workflows. Every scenario in this subset is in English. Each trial is a separate conversation. We match task IDs within each workflow.

| Workflow | Tasks | Runs | Recorded trials | Infrastructure errors | Retained trials |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Retail | 60 | 15 | 1,800 | 0 | 1,800 |
| Airline | 50 | 15 | 1,500 | 31 | 1,469 |

We selected the primary runs from `repro/outcomes.csv` in the research archive and retained the four original columns. This subset excludes human records, dialogue text, tool arguments, translated scenarios, auxiliary experiments and older reruns. The [original data notice](../licenses/data-MIT.txt) describes the scope of the source archive.

| Column | Interpretation |
| :--- | :--- |
| `run` | Experiment identifier. See the naming scheme below. |
| `task_id` | Identifier within a workflow. Retail and airline IDs can overlap. |
| `termination_reason` | Exclude only `infrastructure_error`. Keep timeouts and other unsuccessful runs. |
| `db_match` | A value of `1` means an exact final-state match. A retained `0` or empty value counts as failure. |

Run names follow `<workflow>_en_<messages>_<model>`. The first field is `grid` for retail or `air` for airline. The second is the scenario language. The message codes are `en`, `zh`, `es`, `hi` and `ar`. Model tags are `gpt5mini`, `dsv4flash` and `qwen37plus`. The two retail Qwen runs for Hindi and Arabic carry the suffix `_nt` because the primary analysis uses their 600-second reruns.

## Scoring

1. Within a run, remove infrastructure errors and average the remaining binary scores for each task. Each task starts with two trials.
2. For each task, pair each model's English score with its score in each target language. Subtract the target score from the English score.
3. Average the twelve differences for each task, then average over the tasks in the workflow. Multiply by 100 to express the gap in percentage points.
4. Form a two-sided 95% Student t interval over these task-level differences. The standard error is the sample standard deviation divided by the square root of the number of tasks. The script uses the 97.5th percentiles for 59 and 49 degrees of freedom.

The primary grid retains the same task IDs in every run within a workflow. The script checks this condition. The intervals describe variation across tasks in the fixed setup. They do not account for changes in simulator choice, deployed model versions or API availability.

## Run from the repository root

```bash
python analysis/reproduce.py --cells
```

To inspect one comparison, use the paired estimator directly.

```bash
python analysis/paired_outcomes.py analysis/data/primary_outcomes.csv --pair grid_en_en_gpt5mini grid_en_ar_gpt5mini
```

This example matches 60 retail tasks and returns a gap of **+12.5 percentage points**. For your own trial files, repeat `--pair` for each comparison within a single workflow. The generic estimator keeps shared IDs per pair. If coverage varies across pairs, its equally weighted task and cell estimates can differ. The stricter Table 1 script requires full coverage.

To regenerate the figure from the same CSV, run `python analysis/plot_cells.py`. It writes [the SVG used in the README](../docs/message-gaps.svg).

## Provenance

The selection rule is implemented in [run_pairs](reproduce.py). The SHA-256 of the original four-column table is `d0e3aa0d76ce46ae8c2019c564a187924c71c1d59dcc4f7f795b6be48fadf067`. The UTF-8 subset with LF line endings has SHA-256 `7dc4fd9b2365908a70e4d0e9e63031a4a56d890af44ce5d565c7625ea43708f2`.
