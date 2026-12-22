"""Entity protection for translation.

Opaque identifiers (order ids, emails, payment ids, ...) must survive
translation byte-identically: they have no natural translation, the gold
actions reference them verbatim, and digit-script conversion (e.g. Eastern
Arabic numerals) would corrupt them. We lock them behind placeholders before
machine translation and restore them afterwards.

Deliberately NOT protected (they are part of the measured phenomenon —
the agent must map localized mentions back to English-locked API values):
- product descriptors / attribute values ("mechanical keyboard", "clicky")
- dates and relative dates ("May 17", "next Monday")
- city / location names ("New York" -> airport codes)

Placeholder format ⟦E<n>⟧ uses rare CJK brackets that MT systems pass through;
restoration is verified and any unrestored placeholder is reported.
"""

import re
from dataclasses import dataclass, field

# Global patterns: opaque identifiers that appear in tau2 retail/airline
# user scenarios. Order matters: longer/more specific first.
PATTERNS: dict[str, re.Pattern] = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "order_id": re.compile(r"#?W\d{6,}"),
    "payment_id": re.compile(r"\b(?:credit_card|gift_card|paypal)_\d+\b"),
    "user_id": re.compile(r"\b[a-z]+_[a-z]+_\d+\b"),
    "flight_no": re.compile(r"\bHAT\d{2,}\b"),
    "long_number": re.compile(r"\b\d{7,}\b"),  # product/item ids etc.
    # 6-char airline reservation codes with at least one digit (avoids
    # catching ordinary all-caps words like "PLEASE").
    "reservation_id": re.compile(r"\b(?=[A-Z0-9]{6}\b)(?:[A-Z]*\d[A-Z0-9]*)\b"),
    "zip": re.compile(r"\b\d{5}\b"),
}

PLACEHOLDER = "⟦E{i}⟧"
PLACEHOLDER_RE = re.compile(r"⟦E\d+⟧")


@dataclass
class Protected:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder -> original


def gold_literals(task: dict) -> list[str]:
    """Mine proper-noun literals from a task's gold actions.

    Names used as exact database keys are protected when they occur in the scenario.
    """
    literals: list[str] = []
    criteria = task.get("evaluation_criteria") or {}
    for action in criteria.get("actions") or []:
        args = action.get("arguments") or {}
        for key, value in args.items():
            if key in ("first_name", "last_name") and isinstance(value, str):
                literals.append(value)
            # airline book_reservation / update_reservation_passengers carry
            # passengers=[{first_name, last_name, dob}, ...]; these names ARE
            # API write values, so they must stay Latin like top-level names
            # (else the agent books with a transliterated name -> DB mismatch).
            elif key == "passengers" and isinstance(value, list):
                for p in value:
                    if isinstance(p, dict):
                        for nk in ("first_name", "last_name"):
                            if isinstance(p.get(nk), str):
                                literals.append(p[nk])
    # longest first so "Rossi-Smith" wins over "Rossi"
    return sorted(set(literals), key=len, reverse=True)


def gold_address_literals(task: dict) -> tuple[list[str], list[str]]:
    """Mine address strings from gold actions: (street, city_state).

    `modify_*_address` actions take address1/address2/city/state/zip as the
    exact values the agent must write back. When the user utters a street
    address in the scenario, the whole block must stay English (the agent
    can't recover an arbitrary street string from a Chinese rendering). City
    and state are returned separately so the caller can protect them only
    alongside a street address. Other city mentions may be translated.
    """
    street, city_state = set(), set()
    for action in (task.get("evaluation_criteria") or {}).get("actions") or []:
        for key, value in (action.get("arguments") or {}).items():
            if not isinstance(value, str):
                continue
            if key in ("address1", "address2"):
                street.add(value)
            elif key in ("city", "state"):
                city_state.add(value)
    # A US state may appear as a full name in the scenario but an abbreviation
    # in the gold action (or vice versa). Protect both forms so e.g. "Texas"
    # in the text locks when the gold action carries state="TX".
    abbr_to_name = {
        "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
        "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
        "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
        "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
        "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
        "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
        "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
        "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
        "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
        "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
        "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
        "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
        "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
    }
    name_to_abbr = {v: k for k, v in abbr_to_name.items()}
    expanded = set(city_state)
    for s in list(city_state):
        if s in abbr_to_name:
            expanded.add(abbr_to_name[s])
        if s in name_to_abbr:
            expanded.add(name_to_abbr[s])
    by_len = lambda s: sorted(s, key=len, reverse=True)
    return by_len(street), by_len(expanded)


def gold_id_literals(task: dict) -> list[str]:
    """Opaque gold IDs the generic PATTERNS may miss — currently airline
    reservation codes.

    Reservation codes are 6-char alphanumerics; the reservation_id pattern
    requires at least one digit (to avoid catching ordinary all-caps words),
    so all-letter codes can slip through and would be
    corrupted by MT. Protecting the exact gold values is deterministic and
    covers them regardless of shape.
    """
    ids: list[str] = []
    for action in (task.get("evaluation_criteria") or {}).get("actions") or []:
        for key, value in (action.get("arguments") or {}).items():
            if key == "reservation_id" and isinstance(value, str) and value:
                ids.append(value)
    return sorted(set(ids), key=len, reverse=True)


def protect(text: str, extra_literals: list[str] | None = None) -> Protected:
    """Replace protected spans with ⟦En⟧ placeholders."""
    mapping: dict[str, str] = {}
    counter = 0

    def _sub(match: re.Match) -> str:
        nonlocal counter
        original = match.group(0)
        # reuse placeholder for identical values (keeps mapping small and
        # makes repeated mentions translate consistently)
        for ph, val in mapping.items():
            if val == original:
                return ph
        ph = PLACEHOLDER.format(i=counter)
        counter += 1
        mapping[ph] = original
        return ph

    out = text
    if extra_literals:
        for lit in extra_literals:
            if lit and lit in out:
                # Require a non-Latin-letter (or string edge) on both sides so a
                # short literal isn't matched inside a longer Latin word
                # A protected literal must match a complete token.
                out = re.sub(rf"(?<![A-Za-z]){re.escape(lit)}(?![A-Za-z])", _sub, out)
    for pattern in PATTERNS.values():
        out = pattern.sub(_sub, out)
    return Protected(text=out, mapping=mapping)


def restore(text: str, mapping: dict[str, str]) -> tuple[str, list[str]]:
    """Put original values back. Returns (restored_text, issues)."""
    issues: list[str] = []
    out = text
    for ph, original in mapping.items():
        if ph not in out:
            issues.append(f"placeholder lost in translation: {ph} -> {original!r}")
        out = out.replace(ph, original)
    for leftover in PLACEHOLDER_RE.findall(out):
        issues.append(f"unknown placeholder in output: {leftover}")
    return out, issues


def roundtrip_identity(text: str, extra_literals: list[str] | None = None) -> bool:
    """protect() then restore() must reproduce the input exactly."""
    prot = protect(text, extra_literals)
    restored, issues = restore(prot.text, prot.mapping)
    return restored == text and not issues
