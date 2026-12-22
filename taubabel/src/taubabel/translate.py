"""LLM translation with entity protection, disk caching, and back-translation QA.

Every call is cached on disk keyed by (model, target lang, source text), so
re-running the locale builder costs nothing for already-translated fields and
the whole build is resumable after interruption.

Requires an API key in tau2-bench/.env (litellm reads the environment).
"""

import hashlib
import json
import os
from pathlib import Path

from loguru import logger

DEFAULT_MT_MODEL = os.environ.get("TAUBABEL_MT_MODEL", "gpt-4.1-mini")

TRANSLATE_SYSTEM = """
You are a professional translator localizing customer-service simulation scripts.
Translate the user's text from English into {lang_name}.

Hard rules:
- The source may contain locked tokens shaped like ⟦E…⟧ (the letter E plus digits inside ⟦ ⟧ corner brackets). Copy every such token into the translation byte-for-byte, exactly once each, in natural position. Never translate, alter, drop, duplicate, or reorder one.
- CRITICAL: if the source contains no such token, your output must contain none either — never invent, add, or hallucinate one.
- The text is instructions for a person role-playing a customer ("You are...", "You want to..."). Keep the second-person instructional register, natural and conversational in {lang_name}.
- Translate meaning precisely. Do not add, remove, soften, or explain anything.
- Dates, weekdays, quantities and other ordinary words should read naturally in {lang_name}.
- Output ONLY the translation, no quotes, no commentary.
""".strip()

BACKTRANSLATE_SYSTEM = """
Translate the user's text into English. Placeholders like ⟦E0⟧ are locked tokens: copy them exactly. Output only the translation.
""".strip()

JUDGE_SYSTEM = """
You compare an original English text with a back-translation of its translation.
Score semantic equivalence 0-100 (100 = same meaning, nothing added/lost/distorted; ignore phrasing differences and placeholder tokens).
Reply with JSON only: {"score": <int>, "issues": "<one short line, empty if none>"}
""".strip()


def _cache_dir() -> Path:
    root = os.environ.get("TAUBABEL_CACHE")
    path = Path(root) if root else Path(__file__).resolve().parents[3] / "data" / "mt_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _cache_key(*parts: str) -> Path:
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()
    return _cache_dir() / f"{digest}.json"


def _cached_completion(system: str, user: str, model: str, tag: str) -> str:
    """One LLM call, cached on disk. temperature 0."""
    key = _cache_key(tag, model, system, user)
    if key.exists():
        return json.loads(key.read_text(encoding="utf-8"))["text"]

    import litellm

    response = litellm.completion(
        model=model,
        temperature=0.0,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    text = response.choices[0].message.content.strip()
    key.write_text(
        json.dumps({"text": text, "model": model, "tag": tag}, ensure_ascii=False),
        encoding="utf-8",
    )
    return text


def translate(text: str, lang_name: str, model: str = DEFAULT_MT_MODEL, attempt: int = 0) -> str:
    """Translate one already-protected field into the target language.

    `attempt` > 0 appends a retry note (also busts the cache) so the caller can
    re-translate a field whose placeholder tokens came back lost or hallucinated.
    """
    if not text or not text.strip():
        return text
    system = TRANSLATE_SYSTEM.format(lang_name=lang_name)
    if attempt:
        system += (
            f"\n\n(Retry {attempt}: reproduce EVERY ⟦E…⟧ token from the source "
            "verbatim and exactly once, and introduce no token that is not in the source.)"
        )
    return _cached_completion(system, text, model, f"mt:{lang_name}")


def back_translate(text: str, model: str = DEFAULT_MT_MODEL) -> str:
    return _cached_completion(BACKTRANSLATE_SYSTEM, text, model, "backmt")


def qa_score(original: str, back_translation: str, model: str = DEFAULT_MT_MODEL) -> dict:
    """LLM-judge semantic equivalence of original vs back-translation."""
    user = f"ORIGINAL:\n{original}\n\nBACK-TRANSLATION:\n{back_translation}"
    raw = _cached_completion(JUDGE_SYSTEM, user, model, "qa")
    try:
        start, end = raw.find("{"), raw.rfind("}") + 1
        return json.loads(raw[start:end])
    except Exception:
        logger.warning("Unparseable QA judge output: {}", raw[:200])
        return {"score": -1, "issues": f"unparseable judge output: {raw[:100]}"}
