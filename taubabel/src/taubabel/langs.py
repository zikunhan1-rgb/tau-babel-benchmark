"""Language conditions for tau-Babel.

Each language condition = (code, English name, directive block).
The directive block is appended verbatim to the user simulator's global
simulation guidelines. One shared template for all monolingual conditions —
this is the controlled experimental manipulation, so wording must stay
identical across languages except for the language name itself.

Design notes (paper appendix material):
- The directive tells the simulator to express entity values "the way a real
  user naturally would". We deliberately do NOT force entities to stay in
  English (would mask the entity-fidelity phenomenon) and do NOT force
  localization (would inflate it).
- The mixed-language condition uses Mandarin and English.
"""

from dataclasses import dataclass

_MONOLINGUAL_TEMPLATE = """
## LANGUAGE
You are a native {name} speaker. You MUST communicate exclusively in {name} for the entire conversation.
- Write every single message in {name}, even if the agent writes to you in English or any other language.
- Express entity values (order numbers, email addresses, IDs, zip codes, dates) the way a real {name}-speaking user naturally would when typing them in an online chat.
- Use {name} conventions for numbers, dates, and quantities where natural.
- Never translate your messages into English and never add English explanations.
""".strip()

_CODE_MIX_DIRECTIVE = """
## LANGUAGE
You are a bilingual Chinese-English speaker from Hong Kong chatting with customer service. You naturally code-mix the way Hong Kong users do in online chat:
- Your sentences are primarily Chinese (Mandarin, written in simplified characters), but you keep product names, brand names, and technical terms in English, and you occasionally switch short phrases (e.g. "ok", "cancel", "refund") to English.
- Never write a full message purely in English.
- Express entity values (order numbers, email addresses, IDs, zip codes, dates) the way a real Hong Kong user naturally would when typing them in an online chat.
- Never translate your messages and never add explanations.
""".strip()


@dataclass(frozen=True)
class Lang:
    code: str  # short code used in task-set / user names, e.g. "zh"
    name_en: str  # English language name inserted into the directive
    directive: str  # block appended to the user simulator guidelines


# The Arabic variant keeps entity values in Latin script and uses Western digits.
_AR_LATIN_DIRECTIVE = (
    _MONOLINGUAL_TEMPLATE.format(name="Arabic")
    .replace(
        "- Express entity values (order numbers, email addresses, IDs, zip codes, dates) the way a real Arabic-speaking user naturally would when typing them in an online chat.",
        "- Keep entity values (order numbers, email addresses, IDs, zip codes, names, dates) in Latin script and Western digits, exactly as they appear in your scenario.",
    )
    .replace(
        "- Use Arabic conventions for numbers, dates, and quantities where natural.",
        "- Use Western digits for all numbers and quantities.",
    )
)

# Parallel Hindi entity-presentation intervention.
_HI_LATIN_DIRECTIVE = (
    _MONOLINGUAL_TEMPLATE.format(name="Hindi")
    .replace(
        "- Express entity values (order numbers, email addresses, IDs, zip codes, dates) the way a real Hindi-speaking user naturally would when typing them in an online chat.",
        "- Keep entity values (order numbers, email addresses, IDs, zip codes, names, dates) in Latin script and Western digits, exactly as they appear in your scenario.",
    )
    .replace(
        "- Use Hindi conventions for numbers, dates, and quantities where natural.",
        "- Use Western digits for all numbers and quantities.",
    )
)


def _mono(code: str, name_en: str) -> Lang:
    return Lang(code, name_en, _MONOLINGUAL_TEMPLATE.format(name=name_en))


LANGS: dict[str, Lang] = {
    lang.code: lang
    for lang in [
        # "en" gives the English BASELINE the same directive structure as the
        # other conditions (matched prompts: the directive block itself is not
        # a confound). Baseline runs: --domain retail --user user_simulator_en
        # (original tasks, no locale file needed).
        _mono("en", "English"),
        _mono("zh", "Chinese (Simplified Mandarin)"),
        _mono("es", "Spanish"),
        _mono("hi", "Hindi"),
        _mono("ar", "Arabic"),
        Lang("ar_latin", "Arabic (Latin-entity ablation)", _AR_LATIN_DIRECTIVE),
        Lang("hi_latin", "Hindi (Latin-entity ablation)", _HI_LATIN_DIRECTIVE),
        Lang("zh_en", "Chinese-English code-mix (Hong Kong)", _CODE_MIX_DIRECTIVE),
    ]
}

# Domains we localize. telecom (dual-control) is future work.
DOMAINS = ["retail", "airline"]
