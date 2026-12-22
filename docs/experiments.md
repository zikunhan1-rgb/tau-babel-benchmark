# Running new conversations

[Back to τ-Babel](../README.md) · [Offline analysis](../analysis/README.md)

For the paper's primary numbers, run `python analysis/reproduce.py` in the repository root. The instructions here are for new trials. The two example conversations use a single retail task and a small demonstration agent.

## Install the simulator extension

Start in the τ-Babel root with a fresh Python 3.12 or 3.13 environment active. Install the pinned [τ²-bench](https://github.com/sierra-research/tau2-bench/tree/5ebebbe827b455b3ed04fcb9294235c6ef4e5fd6) source distribution in editable mode so the simulator can find its data directory.

```bash
git clone https://github.com/sierra-research/tau2-bench.git tau2-bench
git -C tau2-bench checkout 5ebebbe827b455b3ed04fcb9294235c6ef4e5fd6
python -m pip install -e ./tau2-bench
python -m pip install -e ./taubabel
taubabel run --help
```

The extension uses the upstream runtime dependencies. The installed `taubabel` command registers the additional simulators before handing control to the upstream CLI. The help output should include `user_simulator_en` and `user_simulator_zh`.

## Change only the message language

Configure provider credentials in your environment. The following commands can incur API charges for model calls. Use distinct output names for new trials because the upstream runner can resume an existing run.

```bash
taubabel run --domain retail --task-ids 0 --user user_simulator_en --agent-llm gpt-4.1-mini --user-llm gpt-4.1 --num-trials 1 --seed 300 --save-to demo_en
taubabel run --domain retail --task-ids 0 --user user_simulator_zh --agent-llm gpt-4.1-mini --user-llm gpt-4.1 --num-trials 1 --seed 300 --save-to demo_zh
```

Both commands use the original English scenario. The simulator receives the same language directive template with a different language name. Conversations evolve independently. Compare the final database check for the shared task ID. A model can choose different words, tools and intermediate steps on each run.

For the recorded comparisons, the requested agent models were GPT-5-mini, DeepSeek-V4-Flash and Qwen3.7-Plus. The customer simulator was GPT-4.1. The requested temperature was zero for both sides. Provider changes and sampling can still affect new runs.

## Change the scenario language separately

To evaluate the effect of translating the instructions that the simulator reads, supply a localized task file under `data/locales/<domain>/tasks_<language>.json`. The optional `TAUBABEL_LOCALES` environment variable can point to another root directory. The extension registers available files at startup.

| Task selection | User simulator | Scenario | Messages |
| --- | --- | --- | --- |
| Default retail tasks | `user_simulator_en` | English | English |
| Default retail tasks | `user_simulator_zh` | English | Chinese |
| `--task-set-name retail_zh` | `user_simulator_zh` | Chinese | Chinese |

The first two rows isolate message language. Comparing the second and third holds message language fixed while changing the scenario. The third row requires a separate localized file.

The [locale builder](../taubabel/src/taubabel/make_locale.py) masks identifiers, translates selected fields, restores the protected values and reports problems. See `python -m taubabel.make_locale --help` for options. Building translations calls external models. Inspect the resulting report before evaluating any localized tasks.

## Inspect saved trials

The upstream runner writes one `results.json` per run under its simulation directory. To compare new runs, export one row per simulation using the [four-column schema](../analysis/README.md). Keep repeated trials and use the exact database check as the outcome. The extension's `taubabel.analysis` module is a pilot diagnostic that stores one result per task. For repeated trials, use [the paired estimator](../analysis/paired_outcomes.py).

For the recorded primary results, the task IDs and the exact runs selected for each workflow are in [primary_outcomes.csv](../analysis/data/primary_outcomes.csv). This repository covers the primary message-language comparisons. Human validation and the paper's other sensitivity studies require separate materials.
