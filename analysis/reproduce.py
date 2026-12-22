"""Recompute the two primary message-language contrasts in Table 1 from saved trials."""

import argparse
from pathlib import Path
from statistics import mean, stdev

if __package__:
    from .paired_outcomes import read_task_rates, summarize
else:
    from paired_outcomes import read_task_rates, summarize

OUTCOMES = Path(__file__).resolve().parent / "data" / "primary_outcomes.csv"
MODELS = ("gpt5mini", "dsv4flash", "qwen37plus")
LANGUAGES = ("zh", "es", "hi", "ar")
DOMAINS = {"retail": ("grid", 60), "airline": ("air", 50)}
# Student t quantiles, t(0.975, df), for the two fixed task sets.
T_CRITICAL = {59: 2.000995378088267, 49: 2.0095752371292392}


def run_pairs(prefix):
    """Keep scenarios in English. Reuse each model's baseline for all four comparisons."""
    for model in MODELS:
        for language in LANGUAGES:
            target = f"{prefix}_en_{language}_{model}"
            # The retail Qwen Hindi and Arabic comparisons use the 600-second reruns.
            if prefix == "grid" and model == "qwen37plus" and language in ("hi", "ar"):
                target += "_nt"
            yield f"{prefix}_en_en_{model}", target


def compute(domain, path=OUTCOMES):
    prefix, n = DOMAINS[domain]
    pairs = list(run_pairs(prefix))
    rates = read_task_rates(path, {run for pair in pairs for run in pair})
    tasks = sorted(rates[pairs[0][0]])
    if len(tasks) != n or any(set(values) != set(tasks) for values in rates.values()):
        raise ValueError(f"{domain} needs the same {n} retained task IDs in all runs")

    # A task is the unit of inference. The 12 cells and repeated trials are dependent.
    english = [mean(rates[base][t] for base, _ in pairs) for t in tasks]
    target = [mean(rates[other][t] for _, other in pairs) for t in tasks]
    differences = [100 * (a - b) for a, b in zip(english, target)]
    gap = mean(differences)
    half_width = T_CRITICAL[n - 1] * stdev(differences) / n**0.5
    return {
        "tasks": n,
        "english": 100 * mean(english),
        "target": 100 * mean(target),
        "gap": gap,
        "low": gap - half_width,
        "high": gap + half_width,
        "cells": summarize(rates, pairs)["cells"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", action="store_true", help="show each model-language pair")
    args = parser.parse_args()
    print("Database-state pass rate and paired gap (English minus target)")
    print("Domain    Tasks   English    Target     Gap (pp)    95% CI (pp)")
    for domain in DOMAINS:
        r = compute(domain)
        print(f"{domain:<9} {r['tasks']:>5}   {r['english']:>6.1f}%   {r['target']:>6.1f}%"
              f"     {r['gap']:>+6.1f}      [{r['low']:+.1f}, {r['high']:+.1f}]")
        if args.cells:
            for cell in r["cells"]:
                print(f"  {cell['target_run']:<30} {cell['gap_pp']:+6.1f} pp")


if __name__ == "__main__":
    main()
