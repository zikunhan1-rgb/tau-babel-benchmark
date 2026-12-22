"""Register tau-Babel components into tau2's registry.

- Task sets:  <domain>_<lang>  (e.g. retail_zh) — translated tasks file,
  same task ids, same splits, same environment/policy/tools as the
  original domain. Run with:
      taubabel run --domain retail --task-set-name retail_zh \
                   --user user_simulator_zh ...
- Users:      user_simulator_<lang> — language-directive simulators.

Localized tasks are read from data/locales/<domain>/tasks_<lang>.json.
Override the root directory with TAUBABEL_LOCALES.
"""

import os
from functools import partial
from pathlib import Path
from typing import Optional

from loguru import logger

from taubabel.langs import DOMAINS, LANGS
from taubabel.user_sim import LANG_USER_SIMULATORS


def locales_root() -> Path:
    env = os.environ.get("TAUBABEL_LOCALES")
    if env:
        return Path(env)
    # .../tau-babel/taubabel/src/taubabel/registration.py -> tau-babel/data/locales
    return Path(__file__).resolve().parents[3] / "data" / "locales"


def locale_tasks_path(domain: str, lang_code: str) -> Path:
    return locales_root() / domain / f"tasks_{lang_code}.json"


def _get_tasks(domain: str, lang_code: str, task_split_name: Optional[str] = "base"):
    from tau2.data_model.tasks import Task
    from tau2.utils import load_file

    tasks = [
        Task.model_validate(t) for t in load_file(locale_tasks_path(domain, lang_code))
    ]
    if task_split_name is None:
        return tasks
    splits = _get_tasks_split(domain)
    if task_split_name not in splits:
        raise ValueError(
            f"Invalid task split name: {task_split_name}. Valid: {list(splits)}"
        )
    keep = set(splits[task_split_name])
    return [t for t in tasks if t.id in keep]


def _get_tasks_split(domain: str) -> dict[str, list[str]]:
    # Task ids are preserved by translation, so the upstream split file applies.
    from tau2.utils import DATA_DIR, load_file

    return load_file(Path(DATA_DIR) / "tau2" / "domains" / domain / "split_tasks.json")


def register_all() -> dict:
    """Register locale task sets (where the file exists) and language users.

    Returns a summary dict for logging/diagnostics.
    """
    from tau2.registry import registry

    registered = {"task_sets": [], "users": [], "missing_locales": []}

    for domain in DOMAINS:
        for code in LANGS:
            name = f"{domain}_{code}"
            path = locale_tasks_path(domain, code)
            if not path.exists():
                registered["missing_locales"].append(str(path))
                continue
            registry.register_tasks(
                partial(_get_tasks, domain, code),
                name,
                get_task_splits=partial(_get_tasks_split, domain),
            )
            registered["task_sets"].append(name)

    for name, cls in LANG_USER_SIMULATORS.items():
        registry.register_user(cls, name)
        registered["users"].append(name)

    # Intervention agent (b): execution self-check + suppress premature transfer.
    from taubabel.agents import create_selfcheck_agent

    try:
        registry.register_agent_factory(create_selfcheck_agent, "selfcheck_agent")
        registered["agents"] = ["selfcheck_agent"]
    except Exception as e:  # already registered (register_all called twice)
        logger.debug("selfcheck agent registration skipped: {}", e)

    # System-side normalization wrapper (O-1 experiment): retail + deterministic
    # digit folding and transliteration-aware find_user fallback.
    from taubabel.norm_wrapper import get_norm_environment

    try:
        registry.register_domain(get_norm_environment, "retail_norm")
        registered.setdefault("domains", []).append("retail_norm")
    except Exception as e:  # already registered
        logger.debug("retail_norm registration skipped: {}", e)

    logger.info(
        "tau-Babel registered: task_sets={} users={} (missing locale files: {})",
        registered["task_sets"],
        registered["users"],
        len(registered["missing_locales"]),
    )
    return registered
