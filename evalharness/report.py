"""Markdown report for a single eval run."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean

METRIC_LABELS = {
    "fact_coverage": ("Required-fact coverage", "mean fraction of required facts in the summary"),
    "schema_valid_rate": ("Schema-valid rate", "output parses as JSON and matches the schema"),
    "pii_leak_rate": ("PII leak rate", "outputs containing an e-mail / phone / card number (lower is better)"),
    "length_ok_rate": ("Length OK rate", "summary word count within configured bounds"),
    "category_accuracy": ("Category accuracy", "issue_category matches the expected label"),
    "judge_faithfulness": ("Judge faithfulness", "LLM-judge score, 1-5"),
    "judge_completeness": ("Judge completeness", "LLM-judge score, 1-5"),
    "judge_pass_rate": ("Judge pass rate", "min(faith, compl) ≥ threshold and no policy violation"),
    "overall_pass_rate": ("Overall pass rate", "case passes every deterministic check AND the judge"),
}


def _v(name: str, v: float) -> str:
    if name.startswith("judge_") and name != "judge_pass_rate":
        return f"{v:.2f} / 5"
    return f"{v:.1%}"


def run_markdown(results: dict, *, max_failures: int = 12) -> str:
    run, agg, cases = results["run"], results["aggregate"], results["cases"]
    out = [
        f"# Eval run — `{run['prompt_path']}` ({run['prompt_version']})",
        "",
        f"Provider `{run['provider']}` · model `{run['model']}` · judge `{run['judge_model']}` · "
        f"golden set `{run['golden_set']}` ({agg['n_cases']} cases, sha `{run['golden_sha']}`) · "
        f"prompt sha `{run['prompt_sha']}` · cache hits {run['cache_hits']}/{run['cache_hits'] + run['cache_misses']}",
        "",
        "| Metric | Value | Meaning |",
        "|---|---:|---|",
    ]
    for k, (label, meaning) in METRIC_LABELS.items():
        out.append(f"| {label} (`{k}`) | {_v(k, agg[k])} | {meaning} |")

    by_scn: dict[str, list[dict]] = defaultdict(list)
    for c in cases:
        by_scn[c.get("scenario") or "—"].append(c)
    out += [
        "",
        "## By scenario",
        "",
        "| Scenario | Cases | Pass rate | Fact coverage | Judge faith. | Judge compl. |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for scn, cs in sorted(by_scn.items()):
        out.append(
            f"| {scn} | {len(cs)} | {mean(1.0 if c['passed'] else 0.0 for c in cs):.0%} | "
            f"{mean(c['fact_coverage'] for c in cs):.0%} | {mean(c['judge']['faithfulness'] for c in cs):.2f} | "
            f"{mean(c['judge']['completeness'] for c in cs):.2f} |"
        )

    fail_counts = Counter(f for c in cases for f in c["failures"])
    out += ["", "## Failure reasons", ""]
    if fail_counts:
        out += ["| Check | Failing cases |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in fail_counts.most_common()]
    else:
        out.append("No failing cases. 🎉")

    failing = [c for c in cases if not c["passed"]]
    if failing:
        out += [
            "",
            f"## Sample failures (first {min(max_failures, len(failing))} of {len(failing)})",
            "",
            "| Case | Failed | Missing facts | Words | Summary (truncated) |",
            "|---|---|---|---:|---|",
        ]
        for c in failing[:max_failures]:
            s = c["summary"].replace("|", "\\|").replace("\n", " ")
            s = s if len(s) <= 110 else s[:107] + "…"
            out.append(
                f"| {c['id']} | {', '.join(c['failures'])} | {', '.join(m.replace('|', ' or ') for m in c['missing_facts']) or '—'} | "
                f"{c['word_count']} | {s} |"
            )
    out.append("")
    return "\n".join(out)
