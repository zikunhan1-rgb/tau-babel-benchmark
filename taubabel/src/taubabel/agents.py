"""Add a task-completion self-check to the upstream agent prompt."""

from tau2.agent.llm_agent import AGENT_INSTRUCTION, SYSTEM_PROMPT, LLMAgent

TASK_COMPLETION_DIRECTIVE = """
<task_completion_discipline>
Before you tell the user a request is done, or end the conversation, silently
re-read every action the user asked for and confirm you have ACTUALLY called the
corresponding tool and received a successful result — not merely described,
promised, or intended it. If any required action has not yet been executed,
execute it now before closing.

Do NOT call transfer_to_human_agents unless the policy explicitly requires a
human for this exact situation. Task complexity, many steps, or the user writing
in another language are NOT valid reasons to transfer — complete the task
yourself with the available tools.
</task_completion_discipline>
""".strip()


class SelfCheckAgent(LLMAgent):
    """Stock LLMAgent + execution-self-check + suppress-premature-transfer."""

    @property
    def system_prompt(self) -> str:
        return SYSTEM_PROMPT.format(
            domain_policy=self.domain_policy,
            agent_instruction=AGENT_INSTRUCTION + "\n\n" + TASK_COMPLETION_DIRECTIVE,
        )


def create_selfcheck_agent(tools, domain_policy, **kwargs):
    return SelfCheckAgent(
        tools=tools,
        domain_policy=domain_policy,
        llm=kwargs.get("llm"),
        llm_args=kwargs.get("llm_args"),
    )
