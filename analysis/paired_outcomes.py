"""Summarize user-supplied English and target-language outcome runs for one domain."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def read_task_rates(path, selected_runs):
    """Count retained trials within each run and task, then compute its success rate."""
    counts = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    required = {"run", "task_id", "termination_reason", "db_match"}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle, strict=True)
        headers = rows.fieldnames or []
        if len(headers) != len(set(headers)) or not required.issubset(headers):
            raise ValueError("CSV needs unique headers including " + ", ".join(sorted(required)))
        for row in rows:
            run = row["run"]
            if run not in selected_runs or row["termination_reason"] == "infrastructure_error":
                continue
            if (None in row or not row["task_id"] or not row["termination_reason"]
                    or row["db_match"] not in ("0", "1", "")):
                raise ValueError(f"Malformed selected outcome on CSV line {rows.line_num}")
            count = counts[run][row["task_id"]]
            count[0] += row["db_match"] == "1"
            count[1] += 1
    missing = selected_runs.difference(counts)
    if missing:
        raise ValueError("No retained trials for: " + ", ".join(sorted(missing)))
    return {
        run: {task: passes / trials for task, (passes, trials) in tasks.items()}
        for run, tasks in counts.items()
    }


def summarize(rates, pairs):
    per_task = defaultdict(list)
    cells = []
    for english, target in pairs:
        shared = sorted(rates[english].keys() & rates[target].keys())
        if not shared:
            raise ValueError(f"No paired task IDs for {english!r} and {target!r}")
        differences = []
        for task in shared:
            difference = (rates[english][task] - rates[target][task]) * 100
            differences.append(difference)
            per_task[task].append(difference)
        cells.append({
            "english_run": english,
            "target_run": target,
            "paired_tasks": len(shared),
            "gap_pp": mean(differences),
        })
    return {
        "cells": cells,
        "distinct_paired_tasks": len(per_task),
        "equal_cell_gap_pp": mean(cell["gap_pp"] for cell in cells),
        "equal_task_gap_pp": mean(mean(differences) for differences in per_task.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outcomes", type=Path, help="UTF-8 CSV with one row per trial")
    parser.add_argument("--pair", action="append", nargs=2, required=True,
                        metavar=("ENGLISH_RUN", "TARGET_RUN"),
                        help="one matched model/language cell; repeat for each cell")
    args = parser.parse_args()
    pairs = [tuple(pair) for pair in args.pair]
    if len(set(pairs)) != len(pairs) or any(english == target for english, target in pairs):
        parser.error("Each pair must be unique and use two distinct runs.")
    try:
        runs = {run for pair in pairs for run in pair}
        result = summarize(read_task_rates(args.outcomes, runs), pairs)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
