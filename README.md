# τ-Babel

**Tau-Babel: Stress-Testing Multilingual Conversational Tool-Agents**  
Zi-Kun Han, Shuquan Liu, Jie Zhang, Wei-Yi Sun, Jiehua Cai  
Accepted at **EACL 2027**

[Reproduce the results](#reproduce-the-results) · [Experiment guide](docs/experiments.md) · [Data and scoring](analysis/README.md) · [Citation](#citation)

Can an agent complete the same task when customers communicate in different languages? τ-Babel separates the language of the **scenario the simulated customer reads** from the language of the **messages the agent receives**. The tools, policies and initial database stay fixed. A trial passes when the final database exactly matches the reference state.

## Reproduce the results

Run these commands from the repository root with Python 3.12 or 3.13. The analysis and tests use only the standard library. They run offline without model credentials.

```bash
python analysis/reproduce.py
python -m unittest discover -s tests -v
```

The first command recomputes the two primary comparisons in Table 1 from [3,300 recorded trials](analysis/data/primary_outcomes.csv). Add `--cells` to see the 12 model–language comparisons for each workflow.

| Workflow | Tasks | English | Four-language mean | Gap (pp) | 95% CI (pp) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Retail | 60 | 85.0% | 75.4% | **+9.6** | [+5.1, +14.1] |
| Airline | 50 | 76.0% | 73.7% | **+2.3** | [−2.7, +7.4] |

GPT-4.1 simulated customers from English scenarios. We varied the requested message language across English, Chinese, Spanish, Hindi and Arabic. The gap is the English pass rate minus the mean across the other four languages, in percentage points.

![Task-paired gaps for three agents and four target languages. English scored higher in 11 of 12 retail comparisons, with one tie. Airline gaps ranged from −9 to +11 points.](docs/message-gaps.svg)

In retail, all three agents showed lower average success with target-language messages. In airline tasks, the direction varied by model and language, and the overall confidence interval included zero. These estimates describe the tested tasks, simulator and hosted models. A correct final state alone cannot establish whether every intermediate action followed policy.

## Explore the implementation

| Research question | Where to look |
| :--- | :--- |
| How does the simulator switch languages? | [Language directives](taubabel/src/taubabel/langs.py) and [user simulator](taubabel/src/taubabel/user_sim.py) |
| How do booking codes and names survive translation? | [Entity protection](taubabel/src/taubabel/entity_protect.py) and [offline tests](tests/test_entity_protection.py) |
| How are the two language choices controlled separately? | [Scenario builder](taubabel/src/taubabel/make_locale.py) and [registration](taubabel/src/taubabel/registration.py) |
| How are repeated trials and matched tasks scored? | [Paired estimator](analysis/paired_outcomes.py) and [Table 1 analysis](analysis/reproduce.py) |

For new conversations, follow the [experiment guide](docs/experiments.md) to install the extension alongside [τ²-bench v1.0.0](https://github.com/sierra-research/tau2-bench/tree/5ebebbe827b455b3ed04fcb9294235c6ef4e5fd6). New model calls can yield different results as providers update their services.

## Citation

```bibtex
@misc{han2027taubabel,
  title  = {{Tau-Babel}: Stress-Testing Multilingual Conversational Tool-Agents},
  author = {Han, Zi-Kun and Liu, Shuquan and Zhang, Jie and Sun, Wei-Yi and Cai, Jiehua},
  year   = {2027},
  note   = {Accepted at EACL 2027}
}
```

## License and data scope

The project code uses the [MIT license](LICENSE). The [outcome data notice](licenses/data-MIT.txt) and [Sierra Research license](licenses/tau2-bench-MIT.txt) accompany this release. The CSV contains only machine-generated trial outcomes. Human conversations, raw traces and localized task files are excluded.
