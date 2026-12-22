"""System-side entity normalization for the retail tool environment.

Registers a domain variant ``retail_norm``: the standard retail environment
plus a deterministic normalization layer at the assistant tool boundary.

  (i)  Unicode digit folding on every string argument of every assistant
       tool call: Arabic-Indic (U+0660-0669), Extended Arabic-Indic
       (U+06F0-06F9), and Devanagari (U+0966-096F) digits -> ASCII;
       Arabic decimal/thousands separators -> "."/",".  Identity on pure
       ASCII input, so gold-action replay during evaluation is unaffected.

  (ii) Transliteration-aware fallback inside ``find_user_id_by_name_zip``:
       when the exact (case-insensitive) name+zip match fails, retry with a
       romanized consonant-skeleton comparison against the users sharing the
       exact zip.  Accept only a unique best candidate above threshold;
       ambiguity or low similarity re-raises the original "User not found".
       The zip must match exactly (post digit-folding) -- the skeleton match
       never relaxes the second factor.

Every intervention is appended as JSONL to the path in the
``TAUBABEL_NORM_LOG`` env var (if set) for manipulation checks and
false-accept auditing.  All logic is deterministic (no LLM, no randomness).
"""

import json
import os
import threading
import time
from difflib import SequenceMatcher

# ---------------------------------------------------------------- digits ---
_DIGIT_FOLD = {}
for _i in range(10):
    _DIGIT_FOLD[ord("٠") + _i] = str(_i)  # Arabic-Indic
    _DIGIT_FOLD[ord("۰") + _i] = str(_i)  # Extended Arabic-Indic
    _DIGIT_FOLD[ord("०") + _i] = str(_i)  # Devanagari
_DIGIT_FOLD[0x066B] = "."  # Arabic decimal separator
_DIGIT_FOLD[0x066C] = ","  # Arabic thousands separator


def fold_digits(s: str) -> str:
    return s.translate(_DIGIT_FOLD)


# ----------------------------------------------------------- romanization ---
# Buckwalter-flavoured single-letter romanization; short vowels/diacritics
# (U+064B-0652) and tatweel (U+0640) are dropped.
_AR_ROMAN = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ٱ": "a",
    "ب": "b", "ت": "t", "ث": "th", "ج": "j",
    "ح": "h", "خ": "kh", "د": "d", "ذ": "dh",
    "ر": "r", "ز": "z", "س": "s", "ش": "sh",
    "ص": "s", "ض": "d", "ط": "t", "ظ": "z",
    "ع": "", "غ": "gh", "ف": "f", "ق": "q",
    "ك": "k", "ل": "l", "م": "m", "ن": "n",
    "ه": "h", "ة": "h", "و": "w", "ي": "y",
    "ى": "a", "ئ": "y", "ؤ": "w", "ء": "",
    "پ": "p", "ڤ": "v", "گ": "g", "چ": "ch",
}
_AR_DROP = {chr(c) for c in range(0x064B, 0x0653)} | {"ـ"}

# Cross-script phoneme classes applied to BOTH sides before comparison.
# Arabic has no p/v and does not distinguish k/q at the romanization level
# used by chat transliterations; c is ambiguous (k or s); w and j/g/y are
# the classic transliteration instabilities (long-vowel waw, J rendered as
# ya), so the LOOSE view drops them entirely -- safe because the match is
# always gated by an exact zip and a unique-best requirement.
_CLASS_STRICT = {"p": "b", "v": "f", "w": "f", "q": "k", "c": "k", "g": "j", "x": "ks", "z": "s"}
_CLASS_LOOSE = {"p": "b", "v": "f", "w": "", "q": "k", "c": "", "g": "", "j": "", "x": "ks", "z": "s"}
_VOWELISH = set("aeiouyh'")


def romanize(s: str) -> str:
    s = s.replace("تش", "ch")
    out = []
    for ch in s:
        if ch in _AR_DROP:
            continue
        out.append(_AR_ROMAN.get(ch, ch))
    return "".join(out).replace("ph", "f")


def _skeleton(s: str, klass: dict) -> str:
    """Lowercased, romanized, vowel-free consonant-class skeleton."""
    s = romanize(fold_digits(s).lower())
    mapped = []
    for ch in s:
        ch = klass.get(ch, ch)
        for c in ch:  # class map may emit two chars ("ks")
            if c.isalpha() and c not in _VOWELISH:
                mapped.append(c)
    # Collapse consecutive duplicate classes.
    sq = []
    for c in mapped:
        if not sq or sq[-1] != c:
            sq.append(c)
    return "".join(sq)


def skeleton(s: str) -> str:
    return _skeleton(s, _CLASS_STRICT)


def _roman_flat(s: str) -> str:
    """Romanized lowercase alphabetic string, vowels kept."""
    return "".join(c for c in romanize(fold_digits(s).lower()) if c.isalpha())


def _sim(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _pair_score(fq, lq, fc, lc, view) -> float:
    direct = min(_sim(view(fq), view(fc)), _sim(view(lq), view(lc)))
    swapped = min(_sim(view(fq), view(lc)), _sim(view(lq), view(fc)))
    return max(direct, swapped)


def name_score(first_q: str, last_q: str, first_c: str, last_c: str) -> float:
    """Similarity of query vs candidate name: max over three deterministic
    views (strict consonant skeleton, full romanization with vowels, loose
    skeleton dropping w/c/g/j).  Within a view, both name parts must clear
    the bar (min over parts), order transposition allowed (max of the two
    orders)."""
    views = (
        lambda s: _skeleton(s, _CLASS_STRICT),
        _roman_flat,
        lambda s: _skeleton(s, _CLASS_LOOSE),
    )
    return max(_pair_score(first_q, last_q, first_c, last_c, v) for v in views)


ACCEPT = 0.80  # minimum unique-best score
MARGIN = 0.10   # required lead over the runner-up when several candidates


def translit_match(db, first_name: str, last_name: str, zip_code: str):
    """Return (user_id, info) for a unique transliteration-aware match among
    users with exactly this zip, else (None, info)."""
    cands = [
        (uid, u) for uid, u in db.users.items() if u.address.zip == zip_code
    ]
    scored = sorted(
        (
            (name_score(first_name, last_name, u.name.first_name, u.name.last_name), uid, u)
            for uid, u in cands
        ),
        key=lambda t: t[0],
        reverse=True,
    )
    info = {
        "n_zip_candidates": len(cands),
        "scores": [
            {"user_id": uid, "name": f"{u.name.first_name} {u.name.last_name}", "score": round(sc, 3)}
            for sc, uid, u in scored[:3]
        ],
    }
    if not scored or scored[0][0] < ACCEPT:
        return None, info
    if len(scored) > 1 and scored[0][0] - scored[1][0] < MARGIN and scored[1][0] >= ACCEPT:
        info["ambiguous"] = True
        return None, info
    return scored[0][1], info


# ---------------------------------------------------------------- logging ---
_LOG_LOCK = threading.Lock()


def _log(event: dict) -> None:
    path = os.environ.get("TAUBABEL_NORM_LOG")
    if not path:
        return
    event["ts"] = time.time()
    line = json.dumps(event, ensure_ascii=False)
    with _LOG_LOCK:
        with open(path, "a", encoding="utf-8") as fp:
            fp.write(line + "\n")


# ------------------------------------------------------------- environment ---
def get_norm_environment(db=None, solo_mode: bool = False):
    """Standard retail environment with the normalization layer installed."""
    from tau2.domains.retail.environment import get_environment

    env = get_environment(db=db, solo_mode=solo_mode)
    tools = env.tools
    orig_use = tools.use_tool

    def use_tool(tool_name: str, **kwargs):
        folded = {
            k: fold_digits(v) if isinstance(v, str) else v for k, v in kwargs.items()
        }
        if folded != kwargs:
            _log({
                "event": "digit_fold",
                "tool": tool_name,
                "before": {k: v for k, v in kwargs.items() if isinstance(v, str)},
                "after": {k: v for k, v in folded.items() if isinstance(v, str)},
            })
        try:
            return orig_use(tool_name=tool_name, **folded)
        except Exception as exc:
            if tool_name == "find_user_id_by_name_zip" and "User not found" in str(exc):
                first = str(folded.get("first_name", ""))
                last = str(folded.get("last_name", ""))
                zip_code = str(folded.get("zip", ""))
                uid, info = translit_match(tools.db, first, last, zip_code)
                _log({
                    "event": "fallback_hit" if uid else "fallback_miss",
                    "tool": tool_name,
                    "query": {"first_name": first, "last_name": last, "zip": zip_code},
                    "matched_user_id": uid,
                    **info,
                })
                if uid is not None:
                    return uid
            raise

    tools.use_tool = use_tool
    return env
