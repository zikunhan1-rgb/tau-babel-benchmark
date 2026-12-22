"""tau-Babel CLI: register our components, then delegate to tau2's CLI.

Usage is identical to `tau2 ...`, plus the extra task sets / users:
    taubabel run --domain retail --task-set-name retail_zh \
                 --user user_simulator_zh \
                 --agent-llm gpt-4.1-mini --user-llm gpt-4.1 \
                 --num-trials 1 --num-tasks 5
"""


def main() -> int:
    from taubabel.registration import register_all

    register_all()

    from tau2.cli import main as tau2_main

    return tau2_main()
