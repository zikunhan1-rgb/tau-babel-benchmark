"""Generate the README figure from the same saved pairs as reproduce.py."""

from pathlib import Path

if __package__:
    from .reproduce import DOMAINS, LANGUAGES, MODELS, compute
else:
    from reproduce import DOMAINS, LANGUAGES, MODELS, compute

LABELS = {"gpt5mini": "GPT-5-mini", "dsv4flash": "DeepSeek-V4-Flash", "qwen37plus": "Qwen3.7-Plus"}
HEADERS = {"zh": "ZH", "es": "ES", "hi": "HI", "ar": "AR"}
OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "message-gaps.svg"


def shade(gap):
    if gap == 0:
        return "#f2f4f6", "#4c5867"
    # A single scale for both domains. Chroma increases with the absolute gap.
    limit = (10, 90, 104) if gap > 0 else (177, 77, 18)
    intensity = min(abs(gap) / 20, 1)
    color = "#" + "".join(f"{round(250 * (1 - intensity) + c * intensity):02x}" for c in limit)
    return color, "#ffffff" if intensity >= 0.76 else "#04151b"


def label(x, y, value, size=17, weight=400, color="#192e40", align="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{align}">{value}</text>')


def figure():
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="310" '
        'viewBox="0 0 1080 310" role="img" aria-labelledby="title caption">',
        '<title id="title">Database-state pass rates by model and message language</title>',
        '<desc id="caption">English minus target in percentage points. '
        'Eleven positive gaps and one tie in retail. Effects vary in airline tasks.</desc>',
        '<rect width="1080" height="310" fill="#ffffff"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
        label(24, 30, "English minus target language", 21, 700),
        label(1054, 30, "Difference in pass rates (percentage points)", 16, 400, "#425d70", "end"),
        '<path d="M24 47 H1056 M540 62 V242" stroke="#d2dce1"/>',
    ]
    for index, domain in enumerate(DOMAINS):
        left = 24 + index * 536
        data = compute(domain)
        parts.append(label(left, 82, domain.title(), 21, 700))
        parts.append(label(left, 103, f"{data['tasks']} paired tasks", 15, 400, "#425d70"))
        for col, lang in enumerate(LANGUAGES):
            x = left + 189 + 77 * col
            parts.append(label(x + 36, 100, HEADERS[lang], 16, 700, "#425d70", "middle"))
        for row, model in enumerate(MODELS):
            y = 113 + 45 * row
            parts.append(label(left, y + 27, LABELS[model], 17))
            for col, lang in enumerate(LANGUAGES):
                cell = data["cells"][row * len(LANGUAGES) + col]
                assert f"_en_{lang}_{model}" in cell["target_run"]
                gap = cell["gap_pp"]
                fill, ink = shade(gap)
                x = left + 189 + 77 * col
                parts.append(f'<rect x="{x}" y="{y}" width="72" height="40" rx="4" fill="{fill}"/>')
                text = f"{gap:+.1f}" if gap else "0.0"
                parts.append(label(x + 36, y + 27, text, 18, 700, ink, "middle"))
    parts.extend([
        '<path d="M24 263 H1056" stroke="#d2dce1"/>',
        label(24, 291, "+  Higher in English", 16, 700, "#0a5a68"),
        label(215, 291, "−  Higher in target language", 16, 700, "#98400c"),
        label(1054, 291, "ZH  Chinese      ES  Spanish      HI  Hindi      AR  Arabic", 16, 400, "#425d70", "end"),
        "</g></svg>",
    ])
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(figure(), encoding="utf-8", newline="\n")
