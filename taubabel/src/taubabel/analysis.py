"""Paired cross-lingual analysis of tau2 simulation results.

    uv run python -m taubabel.analysis --prefix pilot01 [--out report.md]

Run-name convention: <prefix>_<lang>_<modeltag>  (e.g. pilot01_zh_gpt5mini).
Produces per-condition summaries, per-model en-vs-L paired comparisons
(McNemar counts), and failed-action listings (first-pass error localization).
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def sims_dir() -> Path:
    from tau2.utils import DATA_DIR

    return Path(DATA_DIR) / "simulations"


def load_run(path: Path) -> dict:
    """Extract per-task metrics from one results.json."""
    data = json.loads(path.read_text(encoding="utf-8"))
    tasks = {}
    for sim in data["simulations"]:
        ri = sim.get("reward_info") or {}
        checks = ri.get("action_checks") or []
        failed = [
            {
                "name": c["action"]["name"],
                "args": c["action"].get("arguments"),
                "tool_type": c.get("tool_type"),
            }
            for c in checks
            if not c.get("action_match")
        ]
        in_tok = out_tok = 0
        for msg in sim.get("messages") or []:
            usage = msg.get("usage")
            if usage:
                in_tok += int(usage.get("prompt_tokens") or 0)
                out_tok += int(usage.get("completion_tokens") or 0)
        tasks[str(sim["task_id"])] = {
            "reward": ri.get("reward"),
            "db_match": (ri.get("db_check") or {}).get("db_match"),
            "n_actions": len(checks),
            "n_failed_actions": len(failed),
            "failed_actions": failed,
            "n_messages": len(sim.get("messages") or []),
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "termination": sim.get("termination_reason"),
        }
    return tasks


def fmt_pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--baseline-lang", default="en")
    parser.add_argument("--out", default=None, help="optional markdown output path")
    args = parser.parse_args()

    runs = {}  # (lang, model) -> {task_id: metrics}
    pattern = re.compile(rf"^{re.escape(args.prefix)}_([a-z_]+?)_(.+)$")
    for d in sorted(sims_dir().iterdir()):
        m = pattern.match(d.name)
        results = d / "results.json"
        if m and results.exists():
            runs[(m.group(1), m.group(2))] = load_run(results)

    if not runs:
        raise SystemExit(f"No runs found for prefix {args.prefix!r} in {sims_dir()}")

    lines: list[str] = [f"# Pilot report: {args.prefix}", ""]

    # ---- per-condition summary ----
    lines += ["## Per-condition summary", "",
              "| model | lang | n | pass^1 | db_match | action fail/task | avg msgs | avg prompt tok |",
              "|---|---|---|---|---|---|---|---|"]
    for (lang, model), tasks in sorted(runs.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        n = len(tasks)
        vals = list(tasks.values())
        pass1 = sum(1 for t in vals if (t["reward"] or 0) >= 1.0) / n
        db = sum(1 for t in vals if t["db_match"]) / n
        af = sum(t["n_failed_actions"] for t in vals) / n
        msgs = sum(t["n_messages"] for t in vals) / n
        ptok = sum(t["prompt_tokens"] for t in vals) / n
        lines.append(
            f"| {model} | {lang} | {n} | {fmt_pct(pass1)} | {fmt_pct(db)} | {af:.2f} | {msgs:.0f} | {ptok:,.0f} |"
        )
    lines.append("")

    # ---- paired comparisons per model ----
    by_model = defaultdict(dict)
    for (lang, model), tasks in runs.items():
        by_model[model][lang] = tasks
    base = args.baseline_lang

    for model, langs in sorted(by_model.items()):
        if base not in langs:
            continue
        for lang, tasks in sorted(langs.items()):
            if lang == base:
                continue
            shared = sorted(set(langs[base]) & set(tasks), key=lambda x: int(x) if x.isdigit() else 0)
            both = sum(1 for t in shared if langs[base][t]["reward"] >= 1.0 and tasks[t]["reward"] >= 1.0)
            only_base = [t for t in shared if langs[base][t]["reward"] >= 1.0 > tasks[t]["reward"]]
            only_lang = [t for t in shared if tasks[t]["reward"] >= 1.0 > langs[base][t]["reward"]]
            neither = sum(1 for t in shared if langs[base][t]["reward"] < 1.0 and tasks[t]["reward"] < 1.0)
            lines += [f"## Paired: {model} — {base} vs {lang} (n={len(shared)})", "",
                      f"- both pass: {both} | only {base}: {len(only_base)} {only_base} | only {lang}: {len(only_lang)} {only_lang} | neither: {neither}",
                      ""]
            degraded = [t for t in only_base]
            if degraded:
                lines.append(f"### Tasks degraded in {lang} (failed actions)")
                for t in degraded:
                    fails = tasks[t]["failed_actions"]
                    summary = "; ".join(
                        f"{f['name']}({f['tool_type']})" for f in fails
                    ) or "no action failure (NL/communicate/db-only)"
                    lines.append(f"- task {t}: {summary}")
                lines.append("")

    report = "\n".join(lines)
    print(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"\n[saved to {args.out}]")


if __name__ == "__main__":
    main()
