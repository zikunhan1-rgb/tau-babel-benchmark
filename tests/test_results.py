"""Regression tests for the saved model trials and the paired estimator."""

import csv
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from analysis.paired_outcomes import read_task_rates, summarize
from analysis.reproduce import DOMAINS, OUTCOMES, compute, run_pairs


class PrimaryResultsTest(unittest.TestCase):
    def test_two_trials_per_run_and_task(self):
        with OUTCOMES.open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            self.assertEqual(reader.fieldnames, ["run", "task_id", "termination_reason", "db_match"])
            rows = list(reader)
        self.assertEqual(len(rows), 3300)
        expected = {
            run: 2 * count
            for prefix, count in DOMAINS.values()
            for pair in run_pairs(prefix)
            for run in pair
        }
        self.assertEqual(Counter(row["run"] for row in rows), expected)
        counts = Counter((row["run"], row["task_id"]) for row in rows)
        self.assertEqual(set(counts.values()), {2})
        excluded = Counter(row["run"].split("_")[0] for row in rows
                           if row["termination_reason"] == "infrastructure_error")
        self.assertEqual(excluded, {"air": 31})

    def test_retail(self):
        result = compute("retail")
        self.assertEqual(result["tasks"], 60)
        self.assertEqual(len(result["cells"]), 12)
        self.assertEqual(sum(c["gap_pp"] > 0 for c in result["cells"]), 11)
        self.assertEqual(sum(c["gap_pp"] == 0 for c in result["cells"]), 1)
        self.check_results(result, [85.0, 75.4, 9.6, 5.1, 14.1])

    def test_airline(self):
        result = compute("airline")
        self.assertEqual(result["tasks"], 50)
        self.assertEqual(len(result["cells"]), 12)
        self.check_results(result, [76.0, 73.7, 2.3, -2.7, 7.4])

    def check_results(self, result, expected):
        keys = ("english", "target", "gap", "low", "high")
        self.assertEqual([round(result[k], 1) for k in keys], expected)

    def test_rerun_selection(self):
        chosen = {other for pair in run_pairs("grid") for other in pair if other.endswith("_nt")}
        self.assertEqual(chosen, {"grid_en_ar_qwen37plus_nt", "grid_en_hi_qwen37plus_nt"})
        self.assertFalse(any(name.endswith("_nt") for pair in run_pairs("air") for name in pair))

    def test_incomplete_grid_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "incomplete.csv"
            with OUTCOMES.open(encoding="utf-8") as file, path.open("w", encoding="utf-8") as out:
                out.writelines(line for line in file if not line.startswith("air_en_ar_dsv4flash,3,"))
            with self.assertRaisesRegex(ValueError, "retained task IDs"):
                compute("airline", path)


class PairedEstimatorTest(unittest.TestCase):
    def test_retries_timeouts_and_unmatched_tasks(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "toy.csv"
            path.write_text(
                "run,task_id,termination_reason,db_match\n"
                "en,1,user_stop,1\nen,1,infrastructure_error,\n"
                "es,1,timeout,\nes,1,user_stop,1\n"
                "en,2,user_stop,0\nes,2,user_stop,1\nen,3,user_stop,1\n",
                encoding="utf-8",
            )
            rates = read_task_rates(path, {"en", "es"})
        self.assertEqual(rates["en"]["1"], 1.0)
        self.assertEqual(rates["es"]["1"], 0.5)
        result = summarize(rates, [("en", "es")])
        self.assertEqual(result["distinct_paired_tasks"], 2)
        self.assertEqual(result["equal_task_gap_pp"], -25.0)

    def test_independent_weighting_when_coverage_differs(self):
        rates = {"en": {"a": 1, "b": 1}, "es": {"a": 0, "b": 1}, "zh": {"a": 0}}
        result = summarize(rates, [("en", "es"), ("en", "zh")])
        self.assertEqual(result["equal_task_gap_pp"], 50.0)
        self.assertEqual(result["equal_cell_gap_pp"], 75.0)

    def test_no_shared_tasks(self):
        with self.assertRaisesRegex(ValueError, "No paired task IDs"):
            summarize({"en": {"a": 1}, "es": {"b": 0}}, [("en", "es")])
