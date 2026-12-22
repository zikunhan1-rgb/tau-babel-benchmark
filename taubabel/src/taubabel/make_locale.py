"""Build a translated task file for one (domain, language) pair.

    uv run python -m taubabel.make_locale --domain retail --lang zh [--limit 20] [--qa]

Pipeline per task (only the user_scenario subtree is touched; ids, policies,
tools, DB and evaluation_criteria stay byte-identical to upstream):
  1. mine gold-action name literals (entity_protect.gold_literals)
  2. protect opaque identifiers -> placeholders
  3. LLM-translate each instruction field (disk-cached, resumable)
  4. restore placeholders, verify nothing was lost
  5. (--qa) back-translate + LLM-judge semantic equivalence
Outputs:
  data/locales/<domain>/tasks_<lang>.json       (the locale task set)
  data/locales/<domain>/tasks_<lang>.report.json (protection + QA report)
"""

import argparse
import copy
import json
from pathlib import Path

from loguru import logger

from taubabel import entity_protect
from taubabel.langs import LANGS
from taubabel.registration import locale_tasks_path
from taubabel.translate import DEFAULT_MT_MODEL, back_translate, qa_score, translate

# user_scenario.instructions fields that carry natural language
INSTRUCTION_FIELDS = ["task_instructions", "reason_for_call", "known_info", "unknown_info"]


def upstream_tasks_path(domain: str) -> Path:
    from tau2.utils import DATA_DIR

    return Path(DATA_DIR) / "tau2" / "domains" / domain / "tasks.json"


def localize_task(task: dict, lang_name: str, model: str, with_qa: bool) -> tuple[dict, dict]:
    """Returns (translated_task, report_entry)."""
    out = copy.deepcopy(task)
    names = entity_protect.gold_literals(task)
    ids = entity_protect.gold_id_literals(task)
    street, city_state = entity_protect.gold_address_literals(task)
    report = {"id": task.get("id"), "protected": {}, "issues": [], "qa": {}}

    scenario = out.get("user_scenario") or {}
    targets: list[tuple[str, str]] = []  # (field_label, text)
    instructions = scenario.get("instructions")
    if isinstance(instructions, dict):
        for field in INSTRUCTION_FIELDS:
            if isinstance(instructions.get(field), str) and instructions[field].strip():
                targets.append((f"instructions.{field}", instructions[field]))
    if isinstance(scenario.get("persona"), str) and scenario["persona"].strip():
        targets.append(("persona", scenario["persona"]))

    for label, text in targets:
        # names always protected; protect the full address block (street + its
        # city/state) only in fields where the user actually utters the street.
        literals = list(names) + ids
        if any(s in text for s in street):
            literals += street + city_state
        literals = sorted(set(literals), key=len, reverse=True)
        prot = entity_protect.protect(text, literals)
        report["protected"][label] = list(prot.mapping.values())

        # translate; retry on placeholder issues (LLM occasionally drops or
        # hallucinates ⟦E…⟧ tokens, esp. in code-mix / non-Latin targets)
        restored, issues = "", []
        for attempt in range(3):
            translated = translate(prot.text, lang_name, model, attempt)
            restored, issues = entity_protect.restore(translated, prot.mapping)
            if not issues:
                break
        for issue in issues:
            report["issues"].append(f"{label}: {issue} (after {attempt + 1} attempts)")

        if with_qa:
            bt = back_translate(restored, model)
            report["qa"][label] = qa_score(text, bt, model)

        # write back
        if label.startswith("instructions."):
            instructions[label.split(".", 1)[1]] = restored
        else:
            scenario["persona"] = restored

    return out, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True, choices=["retail", "airline", "telecom"])
    parser.add_argument("--lang", required=True, choices=list(LANGS))
    parser.add_argument("--model", default=DEFAULT_MT_MODEL)
    parser.add_argument("--limit", type=int, default=None, help="only first N tasks (pilot)")
    parser.add_argument("--qa", action="store_true", help="back-translation + judge QA")
    args = parser.parse_args()

    lang = LANGS[args.lang]
    tasks = json.loads(upstream_tasks_path(args.domain).read_text(encoding="utf-8"))
    if args.limit:
        tasks = tasks[: args.limit]

    out_path = locale_tasks_path(args.domain, args.lang)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Reviewer corrections overlay: applied after MT so that human/LLM-review
    # fixes survive rebuilds (MT itself is disk-cached). Keys = task id,
    # values = {field_name: corrected_text}. "_meta" documents the review.
    corrections_path = out_path.parent / f"corrections_{args.lang}.json"
    corrections = {}
    if corrections_path.exists():
        corrections = json.loads(corrections_path.read_text(encoding="utf-8"))
        corrections.pop("_meta", None)
        logger.info("Applying corrections overlay for {} task(s)", len(corrections))

    translated, reports, n_issues, n_corrected = [], [], 0, 0
    for i, task in enumerate(tasks):
        new_task, report = localize_task(task, lang.name_en, args.model, args.qa)
        fixes = corrections.get(str(new_task.get("id")))
        if fixes:
            instructions = (new_task.get("user_scenario") or {}).get("instructions") or {}
            for field, corrected in fixes.items():
                if field in INSTRUCTION_FIELDS:
                    instructions[field] = corrected
                elif field == "persona":
                    new_task["user_scenario"]["persona"] = corrected
                n_corrected += 1
            report["corrected_fields"] = list(fixes)
        translated.append(new_task)
        reports.append(report)
        n_issues += len(report["issues"])
        if (i + 1) % 10 == 0 or i + 1 == len(tasks):
            logger.info("{}/{} tasks done ({} issues so far)", i + 1, len(tasks), n_issues)
    if n_corrected:
        logger.info("Corrections overlay applied to {} field(s)", n_corrected)

    out_path.write_text(
        json.dumps(translated, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report_path = out_path.with_suffix(".report.json")
    report_path.write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    scores = [
        entry["qa"][label]["score"]
        for entry in reports
        for label in entry["qa"]
        if entry["qa"][label].get("score", -1) >= 0
    ]
    logger.info(
        "Wrote {} ({} tasks). Issues: {}. QA mean score: {}",
        out_path,
        len(translated),
        n_issues,
        round(sum(scores) / len(scores), 1) if scores else "n/a",
    )
    if n_issues:
        logger.warning("Check {} for placeholder issues before using this locale!", report_path)


if __name__ == "__main__":
    main()
