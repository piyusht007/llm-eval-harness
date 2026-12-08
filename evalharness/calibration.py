"""Judge calibration: how well does the LLM judge agree with human labels?

Pure-Python implementations (no numpy/scipy) of:
  * Cohen's kappa (unweighted, linear- and quadratic-weighted)
  * Spearman rank correlation (average ranks for ties)
  * confusion matrices
  * pass/fail threshold sweep and selection
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import mean

from .judge import judge_summary
from .prompts import Prompt
from .providers import Provider

SCALE = [1, 2, 3, 4, 5]


def confusion_matrix(human: Sequence, judge: Sequence, labels: Sequence) -> list[list[int]]:
    """Rows = human label, columns = judge label."""
    if len(human) != len(judge):
        raise ValueError("rating lists must have the same length")
    idx = {lab: i for i, lab in enumerate(labels)}
    m = [[0] * len(labels) for _ in labels]
    for h, j in zip(human, judge, strict=True):
        m[idx[h]][idx[j]] += 1
    return m


def cohen_kappa(a: Sequence, b: Sequence, labels: Sequence | None = None, weights: str | None = None) -> float:
    """Cohen's kappa between two raters. weights: None | 'linear' | 'quadratic' (labels must be ordinal)."""
    if not a:
        raise ValueError("need at least one rating")
    labels = list(labels) if labels is not None else sorted(set(a) | set(b))
    k, n = len(labels), len(a)
    obs = confusion_matrix(a, b, labels)
    row = [sum(r) for r in obs]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def w(i: int, j: int) -> float:
        if weights is None:
            return 0.0 if i == j else 1.0
        d = abs(i - j) / (k - 1) if k > 1 else 0.0
        if weights == "linear":
            return d
        if weights == "quadratic":
            return d * d
        raise ValueError(f"unknown weights '{weights}'")

    num = sum(w(i, j) * obs[i][j] / n for i in range(k) for j in range(k))
    den = sum(w(i, j) * row[i] * col[j] / (n * n) for i in range(k) for j in range(k))
    if den == 0:
        return 1.0 if num == 0 else 0.0
    return 1.0 - num / den


def _ranks(x: Sequence[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    ranks = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for t in range(i, j + 1):
            ranks[order[t]] = avg
        i = j + 1
    return ranks


def pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("need two equal-length sequences with >= 2 items")
    mx, my = mean(x), mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return None
    return sxy / (sx * sy)


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    return pearson(_ranks(x), _ranks(y))


def binary_metrics(human: Sequence[bool], judge: Sequence[bool]) -> dict:
    tp = sum(1 for h, j in zip(human, judge, strict=True) if h and j)
    tn = sum(1 for h, j in zip(human, judge, strict=True) if not h and not j)
    fp = sum(1 for h, j in zip(human, judge, strict=True) if not h and j)
    fn = sum(1 for h, j in zip(human, judge, strict=True) if h and not j)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": (tp + tn) / len(human) if human else 0.0,
        "kappa": cohen_kappa(list(human), list(judge), labels=[False, True]),
    }


def threshold_sweep(
    judge_overall: Sequence[int],
    policy_violation: Sequence[bool],
    human_pass: Sequence[bool],
    thresholds: Sequence[int] = (2, 3, 4, 5),
) -> list[dict]:
    """For each threshold t, the judge passes an item when overall >= t and there is no policy violation."""
    rows = []
    for t in thresholds:
        jp = [o >= t and not pv for o, pv in zip(judge_overall, policy_violation, strict=True)]
        rows.append(
            {"threshold": t, "judge_pass_rate": mean(1.0 if p else 0.0 for p in jp), **binary_metrics(human_pass, jp)}
        )
    return rows


def select_threshold(sweep: list[dict]) -> dict:
    """Max kappa; ties -> higher F1; then the stricter (higher) threshold."""
    return max(sweep, key=lambda r: (round(r["kappa"], 6), round(r["f1"], 6), r["threshold"]))


def calibrate(cases: list[dict], judge_provider: Provider, rubric: Prompt) -> dict:
    rows = []
    for c in cases:
        if "labeled_summary" not in c or "human_labels" not in c:
            continue
        s = judge_summary(judge_provider, rubric, c["transcript"], c["labeled_summary"]["text"])
        h = c["human_labels"]
        rows.append(
            {
                "id": c["id"],
                "quality": c["labeled_summary"].get("quality", ""),
                "human_faithfulness": int(h["faithfulness"]),
                "judge_faithfulness": s.faithfulness,
                "human_completeness": int(h["completeness"]),
                "judge_completeness": s.completeness,
                "human_pass": bool(h["pass"]),
                "judge_policy_violation": s.policy_violation,
                "judge_overall": min(s.faithfulness, s.completeness),
                "rationale": s.rationale,
            }
        )
    if not rows:
        raise ValueError("no labeled cases to calibrate on")

    dims = {}
    for d in ("faithfulness", "completeness"):
        hum = [r[f"human_{d}"] for r in rows]
        jud = [r[f"judge_{d}"] for r in rows]
        dims[d] = {
            "kappa": cohen_kappa(hum, jud, SCALE),
            "weighted_kappa": cohen_kappa(hum, jud, SCALE, weights="quadratic"),
            "spearman": spearman(hum, jud),
            "exact_agreement": mean(1.0 if a == b else 0.0 for a, b in zip(hum, jud, strict=True)),
            "within_one": mean(1.0 if abs(a - b) <= 1 else 0.0 for a, b in zip(hum, jud, strict=True)),
            "bias": mean(b - a for a, b in zip(hum, jud, strict=True)),
            "confusion": confusion_matrix(hum, jud, SCALE),
        }

    sweep = threshold_sweep(
        [r["judge_overall"] for r in rows], [r["judge_policy_violation"] for r in rows], [r["human_pass"] for r in rows]
    )
    best = select_threshold(sweep)
    return {
        "n": len(rows),
        "dimensions": dims,
        "threshold_sweep": sweep,
        "recommended_threshold": best["threshold"],
        "rows": rows,
    }


def _f(x: float | None, nd: int = 3) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def calibration_markdown(
    cal: dict,
    *,
    judge_model: str,
    rubric_path: str,
    configured_threshold: int,
    min_weighted_kappa: float,
    min_pass_kappa: float,
) -> str:
    dims = cal["dimensions"]
    best = next(r for r in cal["threshold_sweep"] if r["threshold"] == cal["recommended_threshold"])
    ok = calibration_passed(
        cal,
        configured_threshold=configured_threshold,
        min_weighted_kappa=min_weighted_kappa,
        min_pass_kappa=min_pass_kappa,
    )

    out = [
        "# Judge calibration report",
        "",
        f"- **Judge model:** `{judge_model}`  ",
        f"- **Rubric:** `{rubric_path}`  ",
        f"- **Labeled items:** {cal['n']} (synthetic human labels, see README)  ",
        f"- **Verdict:** {'✅ judge is calibrated' if ok else '❌ judge is NOT calibrated'} "
        f"(min weighted κ {min_weighted_kappa}, min pass/fail κ {min_pass_kappa})",
        "",
        "## Agreement per dimension",
        "",
        "| Dimension | Cohen's κ | Weighted κ (quadratic) | Spearman ρ | Exact agree | Within ±1 | Judge bias |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, d in dims.items():
        out.append(
            f"| {name} | {_f(d['kappa'])} | {_f(d['weighted_kappa'])} | {_f(d['spearman'])} | "
            f"{d['exact_agreement']:.0%} | {d['within_one']:.0%} | {d['bias']:+.2f} |"
        )

    for name, d in dims.items():
        out += [
            "",
            f"### Confusion matrix — {name} (rows = human, columns = judge)",
            "",
            "| human \\ judge | " + " | ".join(str(s) for s in SCALE) + " |",
            "|---|" + "---:|" * len(SCALE),
        ]
        for s, row in zip(SCALE, d["confusion"], strict=True):
            out.append(f"| **{s}** | " + " | ".join(str(v) if v else "·" for v in row) + " |")

    out += [
        "",
        "## Pass/fail threshold selection",
        "",
        "Judge passes an item when `min(faithfulness, completeness) >= t` and no policy violation.",
        "",
        "| t | Judge pass rate | Precision | Recall | F1 | Accuracy | κ (pass/fail) | |",
        "|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in cal["threshold_sweep"]:
        marks = []
        if r["threshold"] == cal["recommended_threshold"]:
            marks.append("⭐ recommended")
        if r["threshold"] == configured_threshold:
            marks.append("⚙️ configured")
        out.append(
            f"| {r['threshold']} | {r['judge_pass_rate']:.0%} | {r['precision']:.2f} | {r['recall']:.2f} | "
            f"{r['f1']:.2f} | {r['accuracy']:.0%} | {r['kappa']:.3f} | {' '.join(marks)} |"
        )
    out += [
        "",
        f"Pass/fail confusion at t={best['threshold']}: TP={best['tp']}, FP={best['fp']}, "
        f"FN={best['fn']}, TN={best['tn']}.",
    ]

    disagreements = sorted(
        cal["rows"],
        key=lambda r: (
            -(
                abs(r["human_faithfulness"] - r["judge_faithfulness"])
                + abs(r["human_completeness"] - r["judge_completeness"])
            )
        ),
    )
    disagreements = [
        r
        for r in disagreements
        if (r["human_faithfulness"], r["human_completeness"]) != (r["judge_faithfulness"], r["judge_completeness"])
    ][:8]
    if disagreements:
        out += [
            "",
            "## Largest disagreements (review these to improve the rubric)",
            "",
            "| Case | Summary quality | Faith. human→judge | Compl. human→judge | Judge rationale |",
            "|---|---|---|---|---|",
        ]
        for r in disagreements:
            out.append(
                f"| {r['id']} | {r['quality']} | {r['human_faithfulness']}→{r['judge_faithfulness']} | "
                f"{r['human_completeness']}→{r['judge_completeness']} | {r['rationale']} |"
            )
    out.append("")
    return "\n".join(out)


def calibration_passed(
    cal: dict, *, configured_threshold: int, min_weighted_kappa: float, min_pass_kappa: float
) -> bool:
    row = next((r for r in cal["threshold_sweep"] if r["threshold"] == configured_threshold), None)
    return (
        all(d["weighted_kappa"] >= min_weighted_kappa for d in cal["dimensions"].values())
        and row is not None
        and row["kappa"] >= min_pass_kappa
    )
