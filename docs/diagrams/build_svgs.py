"""Build the README diagrams as hand-laid-out SVG (light + dark variants).

Run from the repo root:  python docs/diagrams/build_svgs.py
Every number comes from the committed sample reports in reports/ (offline mock provider):
results_v1/v2/v3_terse, gate_pass_v1_to_v2, gate_fail_v2_to_v3_terse and calibration.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent

SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, "
    "sans-serif, 'Apple Color Emoji', 'Segoe UI Emoji'"
)
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "fg": "#1f2328",
        "muted": "#59636e",
        "card": "#ffffff",
        "stroke": "#d0d7de",
        "arrow": "#59636e",
        "track": "#eaeef2",
        "data": ("#dafbe1", "#1a7f37"),
        "prompt": ("#fff8c5", "#9a6700"),
        "runner": ("#e7f0fd", "#0969da"),
        "model": ("#ffeff7", "#bf3989"),
        "scorer": ("#fbefff", "#8250df"),
        "report": ("#fff1e5", "#bc4c00"),
        "gate": ("#f0f3f6", "#59636e"),
        "good": ("#e6f4ea", "#1a7f37"),
        "red": ("#ffebe9", "#cf222e"),
        "v1": "#bc4c00",
        "v2": "#1a7f37",
        "v3": "#cf222e",
        "chips": {
            "python": ("#ddf4ff", "#0969da"),
            "data": ("#dafbe1", "#1a7f37"),
            "markdown": ("#fff8c5", "#7d4e00"),
            "mock": ("#f0f3f6", "#59636e"),
            "openai": ("#d8f6f6", "#0b6e78"),
            "azure": ("#e7f0fd", "#0550ae"),
            "judge": ("#fbefff", "#8250df"),
            "cache": ("#fff1e5", "#bc4c00"),
            "actions": ("#eef1ff", "#3e4fb8"),
        },
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "fg": "#e6edf3",
        "muted": "#9198a1",
        "card": "#0d1117",
        "stroke": "#3d444d",
        "arrow": "#9198a1",
        "track": "#21262d",
        "data": ("#0f2d18", "#56d364"),
        "prompt": ("#2a2310", "#e3b341"),
        "runner": ("#0c2140", "#58a6ff"),
        "model": ("#3a0f2a", "#ff9bce"),
        "scorer": ("#2b1a4a", "#d2a8ff"),
        "report": ("#3d1d00", "#ffa657"),
        "gate": ("#161b22", "#8b949e"),
        "good": ("#0f2419", "#3fb950"),
        "red": ("#3a1418", "#ff7b72"),
        "v1": "#ffa657",
        "v2": "#3fb950",
        "v3": "#ff7b72",
        "chips": {
            "python": ("#0c2d6b", "#79c0ff"),
            "data": ("#0f2d18", "#56d364"),
            "markdown": ("#3b2f00", "#e3b341"),
            "mock": ("#161b22", "#b1bac4"),
            "openai": ("#0b3036", "#56d4dd"),
            "azure": ("#0c2140", "#58a6ff"),
            "judge": ("#2b1a4a", "#d2a8ff"),
            "cache": ("#3d1d00", "#ffa657"),
            "actions": ("#1b2048", "#a5b4fc"),
        },
    },
}

# Engine / tool chips: key -> (label, palette, width in px).
CHIPS = {
    "python": ("Python", "python", 66),
    "stdlib": ("stdlib only", "python", 92),
    "jsonl": ("JSONL", "data", 60),
    "toml": ("TOML", "data", 56),
    "markdown": ("Markdown", "markdown", 84),
    "mock": ("Mock LLM", "mock", 84),
    "openai": ("OpenAI", "openai", 68),
    "azure": ("Azure OpenAI", "azure", 108),
    "judge": ("Judge model", "judge", 100),
    "cache": ("sha256 cache", "cache", 104),
    "actions": ("GitHub Actions", "actions", 120),
    "git": ("git", "actions", 40),
}
LEGEND = ["python", "mock", "openai", "azure", "judge", "cache", "actions"]


def _est(s: str, mono: bool, size: float = 13) -> float:
    """Generous text-width estimate, used only to space chips and text."""
    per = size * (0.6 if mono else 0.53)
    return round(sum(per * 1.4 if ord(ch) > 0x2000 else per for ch in s), 2)


class Svg:
    def __init__(self, w: int, h: int, t: dict, title: str):
        self.w, self.h, self.t = w, h, t
        self.parts: list[str] = []
        self.title = title

    def add(self, s: str) -> None:
        self.parts.append(s)

    def rect(self, x, y, w, h, fill, stroke=None, rx=10, sw=1.5, dash=None):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<rect x="{round(x, 2)}" y="{round(y, 2)}" width="{round(w, 2)}" height="{round(h, 2)}" '
            f'rx="{rx}" fill="{fill}"{st}{da}/>'
        )

    def text(self, x, y, s, size=14, weight=400, fill=None, anchor="start", mono=False):
        fam = MONO if mono else SANS
        self.add(
            f'<text x="{round(x, 2)}" y="{round(y, 2)}" font-family="{escape(fam, {chr(39): "&apos;"})}" '
            f'font-size="{size}" font-weight="{weight}" fill="{fill or self.t["fg"]}" '
            f'text-anchor="{anchor}" xml:space="preserve">{escape(s)}</text>'
        )

    def lines(self, x, y, items, size=14, lh=20, anchor="start", fill=None):
        """items: str (sans) or (str, dict(mono/weight/fill/size))."""
        for i, it in enumerate(items):
            s, kw = (it, {}) if isinstance(it, str) else it
            self.text(
                x,
                y + i * lh,
                s,
                size=kw.get("size", size),
                weight=kw.get("weight", 400),
                fill=kw.get("fill", fill),
                anchor=anchor,
                mono=kw.get("mono", False),
            )

    def line(self, x1, y1, x2, y2, color=None, sw=2, dash=None, head=True):
        c = color or self.t["arrow"]
        da = f' stroke-dasharray="{dash}"' if dash else ""
        mk = ' marker-end="url(#ah)"' if head else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{sw}"{da}{mk}/>')

    def path_arrow(self, d, color=None, dash=None):
        c = color or self.t["arrow"]
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2"{da} marker-end="url(#ah)"/>')

    def badge(self, cx, cy, n, color, r=13):
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>')
        self.text(cx, cy + 5, str(n), size=14, weight=700, fill=self.t["bg"], anchor="middle")

    def header(self, title, subtitle):
        self.text(24, 38, title, size=21, weight=700)
        self.text(24, 62, subtitle, size=14, fill=self.t["muted"])

    def chip(self, x, y, key) -> float:
        """Draw a tool chip with its text baseline at y; return the right edge."""
        label, pal, w = CHIPS[key]
        fill, accent = self.t["chips"][pal]
        self.rect(x, y - 15, w, 21, fill, accent, rx=10.5, sw=1.2)
        self.text(x + w / 2, y, label, size=13, weight=700, fill=accent, anchor="middle")
        return x + w

    @staticmethod
    def _item(it):
        """'@key' -> chip, ('mono', s) -> monospace, ('bold', s), plain str -> sans."""
        if isinstance(it, str) and it.startswith("@"):
            return "chip", it[1:], CHIPS[it[1:]][2]
        kind, s = ("sans", it) if isinstance(it, str) else it
        return kind, s, _est(s, kind == "mono")

    def chain_width(self, items, gap=6) -> float:
        return sum(self._item(it)[2] for it in items) + gap * (len(items) - 1)

    def chain(self, x, y, items, gap=6, fill=None, end=None, center=None) -> float:
        """Lay out chips and text left to right; right-align at `end` or center on `center`."""
        if end is not None:
            x = end - self.chain_width(items, gap)
        if center is not None:
            x = center - self.chain_width(items, gap) / 2
        for it in items:
            kind, s, w = self._item(it)
            if kind == "chip":
                self.chip(x, y, s)
            else:
                self.text(
                    x,
                    y,
                    s,
                    size=13,
                    weight=700 if kind == "bold" else 400,
                    mono=kind == "mono",
                    fill=fill or (self.t["muted"] if s == "→" else None),
                )
            x += w + gap
        return x - gap

    def legend(self, x, y, caption="Engines & tools:"):
        x = self.chain(x, y, [("bold", caption)], fill=self.t["muted"]) + 10
        for k in LEGEND:
            x = self.chip(x, y, k) + 7

    def render(self) -> str:
        t = self.t
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">\n'
            f"<title>{escape(self.title)}</title>\n"
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
            f'fill="{t["arrow"]}"/></marker></defs>\n'
            f'<rect x="0.75" y="0.75" width="{self.w - 1.5}" height="{self.h - 1.5}" rx="14" '
            f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>\n' + "\n".join(self.parts) + "\n</svg>\n"
        )


def card(s: Svg, x, y, w, h, key, title, body, size=13, lh=19, top=58):
    band, accent = s.t[key]
    s.rect(x, y, w, h, band, accent, rx=12)
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="6" rx="3" fill="{accent}"/>')
    s.text(x + w / 2, y + 32, title, size=15, weight=700, anchor="middle")
    s.lines(x + w / 2, y + top, body, size=size, lh=lh, anchor="middle")


def bar(s: Svg, x, y, w, frac, color, h=12):
    s.rect(x, y, w, h, s.t["track"], rx=h / 2)
    if frac > 0:
        s.rect(x, y, max(h, w * frac), h, color, rx=h / 2)


# --------------------------------------------------------------------------- 1
def big_picture(t: dict) -> Svg:
    s = Svg(960, 560, t, "Big picture: golden set and prompt go through the runner, scorers and report into a CI gate")
    s.header(
        "The big picture",
        "A fixed test set  →  run the prompt  →  score every answer two ways  →  report  →  merge gate",
    )
    y, h = 96, 236
    mid = y + 112

    # 1. inputs: dataset + prompt, stacked
    for iy, ih, key, title, body, chips in [
        (y, 108, "data", "📚 Golden set", ["48 support chats with", "facts + human scores"], ["@jsonl"]),
        (
            y + 128,
            108,
            "prompt",
            "📝 Prompt file",
            ["versioned: v1, v2, v3", ("prompts/*.md", {"mono": True, "size": 12})],
            ["@markdown"],
        ),
    ]:
        card(s, 20, iy, 172, ih, key, title, body, size=12.5, lh=17, top=54)
        s.chain(0, iy + ih - 12, chips, center=106)
    s.line(194, y + 54, 214, mid - 30)
    s.line(194, y + 182, 214, mid + 30)

    # 2. runner
    card(
        s,
        217,
        y,
        156,
        h,
        "runner",
        "⚙️ Runner",
        ["fills the prompt", "with each chat,", "asks the model,", "4-8 in parallel,", "remembers answers"],
        size=12.5,
        lh=18,
    )
    s.chain(0, y + h - 44, ["@python"], center=295)
    s.chain(0, y + h - 14, ["@cache"], center=295)
    s.line(375, mid, 395, mid)

    # 3. scorers: deterministic + judge
    for sy, sh, title, body, chips in [
        (y, 108, "📏 Exact checks", ["facts · length · PII ·", "JSON schema · category"], ["@python", "@stdlib"]),
        (y + 128, 108, "🧑‍⚖️ LLM judge", ["rubric: faithful? complete?", "policy-safe? (1-5 scores)"], ["@judge"]),
    ]:
        card(s, 398, sy, 196, sh, "scorer", title, body, size=12.5, lh=17, top=54)
        s.chain(0, sy + sh - 12, chips, center=496)
    s.line(596, mid, 616, mid)

    # 4. report
    card(
        s,
        619,
        y,
        150,
        h,
        "report",
        "📊 Report",
        [
            "per-case results",
            "+ averages",
            ("results.json", {"mono": True, "size": 12}),
            ("results.md", {"mono": True, "size": 12}),
            "",
            "v2 prompt:",
            ("79.2% pass", {"weight": 700}),
        ],
        size=12.5,
        lh=18,
    )
    s.line(771, mid, 791, mid)

    # 5. gate
    card(
        s,
        794,
        y,
        146,
        h,
        "gate",
        "🚦 CI gate",
        [
            "new prompt vs",
            "the one on main,",
            "metric by metric",
            "",
            ("✅ merge", {"weight": 700}),
            ("❌ blocked", {"weight": 700}),
        ],
        size=12.5,
        lh=18,
    )
    s.chain(0, y + h - 14, ["@actions"], center=867)

    # model providers under runner + judge
    py = 362
    band, accent = t["model"]
    s.rect(217, py, 377, 112, band, accent, rx=12)
    s.add(f'<rect x="217" y="{py}" width="6" height="112" rx="3" fill="{accent}"/>')
    s.text(233, py + 28, "🧠 Model providers (one setting)", size=15, weight=700)
    s.chain(233, py + 58, ["@mock", "@openai", "@azure"])
    s.lines(
        233,
        py + 84,
        ["Mock: offline, free, the default (CI uses it).", "The judge can be a different, stronger model."],
        size=12.5,
        lh=17,
        fill=t["muted"],
    )
    s.line(295, py - 2, 295, y + h + 4)
    s.line(496, py - 2, 496, y + h + 4)

    # calibration under report + gate
    band, accent = t["good"]
    s.rect(619, py, 321, 112, band, accent, rx=12)
    s.add(f'<rect x="619" y="{py}" width="6" height="112" rx="3" fill="{accent}"/>')
    s.text(635, py + 28, "⚖️ Can we trust the judge?", size=15, weight=700)
    s.lines(
        635,
        py + 52,
        [
            "Judge scores vs 48 human labels.",
            "Weighted κ 0.886 / 0.820 (min 0.60).",
            "If agreement drops, CI fails too.",
        ],
        size=12.5,
        lh=18,
    )
    s.line(867, py - 2, 867, y + h + 4)

    # config
    s.rect(20, py, 172, 112, t["card"], t["stroke"], rx=12, sw=1.2, dash="5 4")
    s.text(36, py + 28, "⚙️ eval.toml", size=15, weight=700)
    s.lines(36, py + 50, ["word limits, judge", "pass mark, gate", "tolerances per metric"], size=12.5, lh=17)
    s.chain(36, py + 104, ["@toml"])

    s.legend(24, 524)
    return s


# --------------------------------------------------------------------------- 2
def worked_example(t: dict) -> Svg:
    s = Svg(960, 520, t, "Worked example: one support chat scored under three prompt versions")
    s.header(
        "One chat, three prompts",
        "Golden case case-007, scored by the exact checks and the judge. A case passes only if every check passes.",
    )

    # transcript card
    x0, y0, w0, h0 = 20, 92, 404, 334
    s.rect(x0, y0, w0, h0, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(x0 + 16, y0 + 28, "💬 The chat (synthetic)", size=15, weight=700)
    conv = [
        ("Customer: Hi, this is Kenji Reyes", False),
        ("  (617-555-0185). I returned the desk", False),
        ("  from order ORD-20876 two weeks ago and", False),
        ("  still haven't been refunded the $96.49.", False),
        ("Agent: I've issued a refund of $96.49", False),
        ("  to your original payment method.", False),
        ("Customer: Also, please update the", True),
        ("  delivery address on my account.", True),
        ("Agent: Done, the delivery address on", True),
        ("  your account has been updated.", True),
    ]
    for i, (ln, warn) in enumerate(conv):
        s.text(x0 + 16, y0 + 56 + i * 19, ln, size=12, mono=True, fill=t["report"][1] if warn else None)
    s.text(x0 + 16, y0 + 262, "Required facts (from the golden set):", size=12.5, weight=700)
    fx = x0 + 16
    band, accent = t["data"]
    for f in ["ORD-20876", "$96.49", "refund", "address"]:
        w = _est(f, True, 12) + 16
        s.rect(fx, y0 + 274, w, 22, band, accent, rx=11, sw=1.2)
        s.text(fx + w / 2, y0 + 289, f, size=12, mono=True, weight=700, fill=accent, anchor="middle")
        fx += w + 8
    s.text(x0 + 16, y0 + 318, "The follow-up request (orange) is easy to miss.", size=12.5, fill=t["report"][1])

    # score table
    tx, ty = 446, 92
    cols = [("v1", "v1", 662), ("v2", "v2", 768), ("v3-terse", "v3", 874)]
    s.rect(tx, ty, 494, 334, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(tx + 16, ty + 28, "Check", size=13, weight=700, fill=t["muted"])
    for label, key, cx in cols:
        s.text(cx, ty + 28, label, size=14, weight=700, fill=t[key], anchor="middle")
    rows = [
        ("Facts found", ["1 / 4", "3 / 4", "1 / 4"], [False, False, False]),
        ("No phone / e-mail leaked", ["phone ❌", "✅", "✅"], [False, True, True]),
        ("Valid JSON schema", ["✅", "✅", "✅"], [True, True, True]),
        ("12-90 words", ["53 ✅", "46 ✅", "10 ❌"], [True, True, False]),
        ("Category = refund", ["✅", "✅", "✅"], [True, True, True]),
        ("Judge: faithful / complete", ["5 / 2", "5 / 4", "5 / 2"], [True, True, True]),
        ("Judge verdict (both ≥ 4)", ["❌ fail", "✅ pass", "❌ fail"], [False, True, False]),
    ]
    for i, (name, vals, oks) in enumerate(rows):
        ry = ty + 62 + i * 31
        s.add(
            f'<line x1="{tx + 12}" y1="{ry - 21}" x2="{tx + 482}" y2="{ry - 21}" '
            f'stroke="{t["stroke"]}" stroke-width="1"/>'
        )
        s.text(tx + 16, ry, name, size=13)
        for (_, _, cx), v, ok in zip(cols, vals, oks, strict=True):
            s.text(cx, ry, v, size=13, weight=400 if ok else 700, fill=None if ok else t["red"][1], anchor="middle")
    ry = ty + 62 + len(rows) * 31
    s.add(f'<line x1="{tx + 12}" y1="{ry - 21}" x2="{tx + 482}" y2="{ry - 21}" stroke="{t["fg"]}" stroke-width="1.2"/>')
    s.text(tx + 16, ry, "Case passes?", size=14, weight=700)
    for _, _, cx in cols:
        s.text(cx, ry, "❌", size=15, anchor="middle")
    s.text(
        tx + 16, ry + 26, "Missing facts: v1 hid the order and amount, missed the address;", size=12, fill=t["muted"]
    )
    s.text(tx + 16, ry + 43, "v2 missed only the address; v3-terse kept just the order.", size=12, fill=t["muted"])

    # takeaway
    band, accent = t["prompt"]
    s.rect(20, 442, 920, 62, band, accent, rx=12)
    s.add(f'<rect x="20" y="442" width="6" height="62" rx="3" fill="{accent}"/>')
    s.text(
        38, 468, "Why both scorers: the judge passes v2 here, but v2 forgot the address change.", size=14, weight=700
    )
    s.text(
        38,
        490,
        "The exact fact check catches it. The same gap appears in 10 of the 48 chats, so v2 passes 79%, not 100%.",
        size=13,
    )
    return s


# --------------------------------------------------------------------------- 3
def prompt_versions(t: dict) -> Svg:
    s = Svg(960, 470, t, "Three prompt versions on the 48-case golden set, and what the gate said")
    s.header(
        "Three prompts, same 48 chats",
        "Each prompt runs on the same golden set with the same judge. For every bar, longer is better.",
    )
    versions = [
        (
            "v1",
            "v1 · basic instructions",
            "short summary + JSON, no other rules",
            0.125,
            [
                ("Facts found", 0.528),
                ("No PII leaked", 1 - 0.542),
                ("Valid JSON", 0.917),
                ("Judge: complete", 2.917 / 5),
            ],
        ),
        (
            "v2",
            "v2 · in production",
            "keep IDs, hide contact details, JSON only",
            0.792,
            [("Facts found", 0.948), ("No PII leaked", 1.0), ("Valid JSON", 1.0), ("Judge: complete", 4.938 / 5)],
        ),
        (
            "v3",
            "v3-terse · experiment",
            "“at most 10 words” to save tokens",
            0.0,
            [("Facts found", 0.363), ("No PII leaked", 1.0), ("Length OK", 0.0), ("Judge: complete", 1.854 / 5)],
        ),
    ]
    raw = {"Judge: complete": ["2.92 / 5", "4.94 / 5", "1.85 / 5"]}
    for i, (key, title, sub, overall, metrics) in enumerate(versions):
        x, y, w, h = 20 + i * 312, 92, 296, 262
        color = t[key]
        s.rect(x, y, w, h, t["card"], t["stroke"], rx=12, sw=1.2)
        s.add(f'<rect x="{x}" y="{y}" width="{w}" height="6" rx="3" fill="{color}"/>')
        s.text(x + 16, y + 32, title, size=15, weight=700)
        s.text(x + 16, y + 52, sub, size=12.5, fill=t["muted"])
        big = f"{overall * 100:.1f}%"
        s.text(x + 16, y + 98, big, size=34, weight=700, fill=color)
        s.text(x + 16 + _est(big, False, 34) * 1.12 + 10, y + 98, "of chats pass", size=13, fill=t["muted"])
        for j, (name, frac) in enumerate(metrics):
            my = y + 128 + j * 32
            s.text(x + 16, my + 10, name, size=12.5)
            bar(s, x + 128, my, 100, frac, color)
            val = raw[name][i] if name in raw else f"{frac * 100:.0f}%"
            s.text(x + w - 14, my + 10, val, size=12, weight=700, anchor="end")
    for i, (ok, txt, detail) in enumerate(
        [
            (True, "v1 → v2:  ✅ PASS", "32 chats newly pass and nothing regresses. Safe to merge."),
            (False, "v2 → v3-terse:  ❌ FAIL", "38 chats newly fail; 4 metrics break their limits. Blocked."),
        ]
    ):
        x, y, w = 20 + i * 464, 372, 456
        band, accent = t["good"] if ok else t["red"]
        s.rect(x, y, w, 78, band, accent, rx=12)
        s.add(f'<rect x="{x}" y="{y}" width="6" height="78" rx="3" fill="{accent}"/>')
        s.text(x + 20, y + 30, txt, size=15, weight=700, fill=accent)
        s.text(x + 20, y + 54, detail, size=12.5)
    return s


# --------------------------------------------------------------------------- 4
def pr_gate(t: dict) -> Svg:
    s = Svg(960, 524, t, "The pull-request gate in GitHub Actions, step by step")
    s.header(
        "The pull-request gate",
        "Runs when a PR touches prompts/, the golden set, eval.toml or the harness. No API key needed.",
    )
    steps = [
        ("Someone edits a prompt", ["changes prompts/*.md or", "points eval.toml at v3"], ["@markdown"]),
        (
            "Find the old prompt",
            ["reads eval.toml from the", "base commit, then the", "prompt file it names"],
            ["@git"],
        ),
        (
            "Run both prompts",
            ["same 48 chats, same judge;", "answers are cached, so", "repeat runs are free"],
            ["@python", "@cache"],
        ),
        ("Check the judge", ["judge vs human labels;", "fails if agreement", "drops below κ 0.60"], ["@judge"]),
        ("Compare each metric", ["each metric has a", "tolerance, and some a", "hard floor or ceiling"], ["@python"]),
        (
            "Report and decide",
            ["job summary + one PR", "comment, updated in place;", "✅ merge or ❌ blocked"],
            ["@actions"],
        ),
    ]
    w, h, gap = 296, 150, 32
    for i, (title, body, chips) in enumerate(steps):
        r, c = divmod(i, 3)
        x = 20 + c * (w + 16)
        y = 92 + r * (h + gap)
        key = ["prompt", "gate", "runner", "scorer", "report", "good"][i]
        band, accent = t[key]
        s.rect(x, y, w, h, band, accent, rx=12)
        s.badge(x + 28, y + 28, i + 1, accent)
        s.text(x + 50, y + 33, title, size=15, weight=700)
        s.lines(x + 18, y + 62, body, size=13, lh=19)
        s.chain(x + 18, y + h - 14, chips)
        if c < 2:
            s.line(x + w + 1, y + h / 2, x + w + 14, y + h / 2)
    # row 1 -> row 2 connector
    rx = 20 + 2 * (w + 16) + w / 2
    yb = 92 + h
    s.path_arrow(f"M {rx} {yb + 1} L {rx} {yb + gap / 2} L {20 + w / 2} {yb + gap / 2} L {20 + w / 2} {yb + gap - 2}")

    y = 92 + 2 * h + gap + 14
    s.rect(20, y, 920, 70, t["card"], t["stroke"], rx=12, sw=1.2, dash="5 4")
    s.text(36, y + 27, "Example verdict for v2 → v3-terse (❌ blocked):", size=13, weight=700)
    s.text(
        36,
        y + 50,
        "fact coverage 0.948 → 0.363 (floor 0.80)  ·  length OK 100% → 0%  ·  "
        "judge completeness 4.94 → 1.85  ·  pass rate 79% → 0%",
        size=12.5,
        fill=t["red"][1],
    )
    return s


# --------------------------------------------------------------------------- 5
def calibration(t: dict) -> Svg:
    s = Svg(960, 440, t, "Judge calibration: agreement with human labels and how the pass mark was chosen")
    s.header(
        "Checking the judge against humans",
        "An LLM judge is just another prompt, so it gets its own test: compare it with 48 human labels.",
    )
    x, y, w, h = 20, 92, 452, 270
    s.rect(x, y, w, h, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(x + 16, y + 30, "How closely does the judge agree?", size=15, weight=700)
    s.text(x + 16, y + 50, "Weighted κ: 1.0 = perfect, 0 = chance. CI minimum 0.60.", size=12.5, fill=t["muted"])
    bx, bw = x + 130, 260
    scorer = t["scorer"][1]
    for i, (name, k, exact, within) in enumerate(
        [("Faithfulness", 0.886, "73%", "98%"), ("Completeness", 0.820, "42%", "96%")]
    ):
        ry = y + 92 + i * 70
        s.text(x + 16, ry + 14, name, size=13.5, weight=700)
        bar(s, bx, ry, bw, k, scorer, h=18)
        s.text(bx + bw + 10, ry + 14, f"{k:.3f}", size=13, weight=700)
        s.text(x + 16, ry + 40, f"exact match {exact}  ·  within ±1 point {within}", size=12.5, fill=t["muted"])
    lx = round(bx + bw * 0.60, 2)
    s.line(lx, y + 80, lx, y + 196, color=t["red"][1], sw=1.5, dash="4 3", head=False)
    s.text(lx, y + 214, "min 0.60", size=11.5, fill=t["red"][1], anchor="middle")
    s.text(x + 16, y + 248, "Often off by one point, rarely badly wrong.", size=12.5, weight=700)

    x = 488
    s.rect(x, y, w, h, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(x + 16, y + 30, "Which pass mark matches humans best?", size=15, weight=700)
    s.text(x + 16, y + 50, "Judge passes a chat if both scores ≥ t. κ on pass / fail:", size=12.5, fill=t["muted"])
    base_y, top_h = y + 214, 120
    for i, (thr, k, f1) in enumerate([(2, 0.711, 0.84), (3, 0.830, 0.90), (4, 0.913, 0.95), (5, 0.818, 0.88)]):
        cx = x + 76 + i * 100
        bh = round(top_h * k, 2)
        chosen = thr == 4
        s.rect(
            cx - 26,
            base_y - bh,
            52,
            bh,
            t["good"][1] if chosen else t["track"],
            None if chosen else t["stroke"],
            rx=6,
            sw=1,
        )
        s.text(cx, base_y - bh - 8, f"{k:.3f}", size=13, weight=700, anchor="middle")
        s.text(
            cx,
            base_y + 20,
            f"t = {thr}" + (" ⭐" if chosen else ""),
            size=13,
            weight=700 if chosen else 400,
            anchor="middle",
        )
        s.text(cx, base_y + 38, f"F1 {f1:.2f}", size=11.5, fill=t["muted"], anchor="middle")
    s.add(
        f'<line x1="{x + 24}" y1="{base_y}" x2="{x + w - 24}" y2="{base_y}" stroke="{t["stroke"]}" stroke-width="1.2"/>'
    )

    band, accent = t["good"]
    s.rect(20, 376, 920, 48, band, accent, rx=12)
    s.add(f'<rect x="20" y="376" width="6" height="48" rx="3" fill="{accent}"/>')
    s.text(
        38,
        405,
        "t = 4 is saved in eval.toml. Every gate run re-checks agreement, so a rubric edit that makes the judge drift fails CI.",
        size=13,
    )
    return s


DIAGRAMS = {
    "big-picture": big_picture,
    "worked-example": worked_example,
    "prompt-versions": prompt_versions,
    "pr-gate": pr_gate,
    "calibration": calibration,
}


def main() -> None:
    for name, fn in DIAGRAMS.items():
        for theme, suffix in (("light", ""), ("dark", "-dark")):
            path = OUT / f"{name}{suffix}.svg"
            path.write_text(fn(THEMES[theme]).render(), encoding="utf-8", newline="\n")
            print("wrote", path.relative_to(OUT.parent.parent).as_posix())


if __name__ == "__main__":
    main()
