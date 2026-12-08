"""PR gate: compare a candidate run against a baseline run and decide pass/fail."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

EPS = 1e-9
COMMENT_MARKER = "<!-- llm-eval-gate -->"


@dataclass
class MetricCheck:
    name: str
    baseline: float | None
    candidate: float | None
    direction: str
    max_regression: float
    floor: float | None = None
    ceiling: float | None = None
    passed: bool = True
    reasons: list[str] = field(default_factory=list)

    @property
    def delta(self) -> float | None:
        if self.baseline is None or self.candidate is None:
            return None
        return self.candidate - self.baseline

    @property
    def regression(self) -> float | None:
        """Positive = got worse (in the metric's own direction)."""
        if self.delta is None:
            return None
        return -self.delta if self.direction == "higher" else self.delta


@dataclass
class GateResult:
    passed: bool
    checks: list[MetricCheck]
    newly_failing: list[dict]
    newly_passing: list[str]
    warnings: list[str]

    def to_dict(self) -> dict:
        d = asdict(self)
        for c, obj in zip(d["checks"], self.checks, strict=True):
            c["delta"], c["regression"] = obj.delta, obj.regression
        return d


def check_metric(name: str, baseline: float | None, candidate: float | None, rule: dict) -> MetricCheck:
    direction = rule.get("direction", "higher")
    if direction not in ("higher", "lower"):
        raise ValueError(f"gate.metrics.{name}.direction must be 'higher' or 'lower'")
    chk = MetricCheck(
        name,
        baseline,
        candidate,
        direction,
        float(rule.get("max_regression", 0.0)),
        rule.get("floor"),
        rule.get("ceiling"),
    )
    if candidate is None:
        chk.passed = False
        chk.reasons.append("metric missing from candidate run")
        return chk
    reg = chk.regression
    if reg is not None and reg > chk.max_regression + EPS:
        chk.passed = False
        chk.reasons.append(f"regressed by {reg:.4g} (tolerance {chk.max_regression:g})")
    if chk.floor is not None and candidate < chk.floor - EPS:
        chk.passed = False
        chk.reasons.append(f"below floor {chk.floor:g}")
    if chk.ceiling is not None and candidate > chk.ceiling + EPS:
        chk.passed = False
        chk.reasons.append(f"above ceiling {chk.ceiling:g}")
    return chk


def compare(baseline: dict, candidate: dict, gate_cfg: dict) -> GateResult:
    rules = gate_cfg.get("metrics", {})
    if not rules:
        raise ValueError("no [gate.metrics.*] rules configured")
    b_agg, c_agg = baseline.get("aggregate", {}), candidate.get("aggregate", {})
    checks = [check_metric(n, b_agg.get(n), c_agg.get(n), r) for n, r in rules.items()]

    warnings = []
    for n, chk in zip(rules, checks, strict=True):
        if chk.baseline is None:
            warnings.append(f"metric '{n}' missing from baseline run; only absolute bounds were checked")
    b_run, c_run = baseline.get("run", {}), candidate.get("run", {})
    for key, label in (
        ("golden_sha", "golden set"),
        ("judge_rubric_sha", "judge rubric"),
        ("judge_model", "judge model"),
        ("judge_pass_threshold", "judge threshold"),
    ):
        if b_run.get(key) != c_run.get(key):
            warnings.append(
                f"{label} differs between runs ({b_run.get(key)} vs {c_run.get(key)}); "
                "deltas may not be apples-to-apples"
            )

    b_cases = {c["id"]: c for c in baseline.get("cases", [])}
    newly_failing, newly_passing = [], []
    for c in candidate.get("cases", []):
        b = b_cases.get(c["id"])
        if b is None:
            continue
        if b["passed"] and not c["passed"]:
            newly_failing.append(
                {"id": c["id"], "failures": c["failures"], "missing_facts": c.get("missing_facts", [])}
            )
        elif not b["passed"] and c["passed"]:
            newly_passing.append(c["id"])

    return GateResult(all(c.passed for c in checks), checks, newly_failing, newly_passing, warnings)


def _fmt(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"


def gate_markdown(result: GateResult, baseline: dict, candidate: dict, *, max_cases: int = 15) -> str:
    b_run, c_run = baseline.get("run", {}), candidate.get("run", {})
    verdict = (
        "✅ **PASS** — no metric regressed beyond tolerance"
        if result.passed
        else "❌ **FAIL** — candidate prompt regresses one or more metrics"
    )
    out = [
        COMMENT_MARKER,
        "## 🧪 Prompt eval gate",
        "",
        verdict,
        "",
        "| | Baseline | Candidate |",
        "|---|---|---|",
        f"| Prompt | `{b_run.get('prompt_path')}` ({b_run.get('prompt_version')}, `{b_run.get('prompt_sha')}`) "
        f"| `{c_run.get('prompt_path')}` ({c_run.get('prompt_version')}, `{c_run.get('prompt_sha')}`) |",
        f"| Model / judge | {b_run.get('model')} / {b_run.get('judge_model')} | {c_run.get('model')} / {c_run.get('judge_model')} |",
        f"| Cases | {baseline.get('aggregate', {}).get('n_cases')} | {candidate.get('aggregate', {}).get('n_cases')} |",
        "",
        "| Metric | Baseline | Candidate | Δ | Rule | Status |",
        "|---|---:|---:|---:|---|---|",
    ]
    for c in result.checks:
        arrow = "↑" if c.direction == "higher" else "↓"
        rule = f"{arrow} better, tol {c.max_regression:g}"
        if c.floor is not None:
            rule += f", floor {c.floor:g}"
        if c.ceiling is not None:
            rule += f", ceiling {c.ceiling:g}"
        delta = "—" if c.delta is None else f"{c.delta:+.3f}"
        status = "✅" if c.passed else "❌ " + "; ".join(c.reasons)
        out.append(f"| `{c.name}` | {_fmt(c.baseline)} | {_fmt(c.candidate)} | {delta} | {rule} | {status} |")

    if result.newly_failing:
        out += [
            "",
            f"<details><summary>❌ {len(result.newly_failing)} case(s) passed on baseline but fail on candidate</summary>",
            "",
            "| Case | Failed checks | Missing facts |",
            "|---|---|---|",
        ]
        for nf in result.newly_failing[:max_cases]:
            out.append(
                f"| {nf['id']} | {', '.join(nf['failures'])} | {', '.join(m.replace('|', ' or ') for m in nf['missing_facts']) or '—'} |"
            )
        if len(result.newly_failing) > max_cases:
            out.append(f"| … | {len(result.newly_failing) - max_cases} more | |")
        out += ["", "</details>"]
    if result.newly_passing:
        out += [
            "",
            f"✨ {len(result.newly_passing)} case(s) newly passing: "
            + ", ".join(result.newly_passing[:max_cases])
            + (" …" if len(result.newly_passing) > max_cases else ""),
        ]
    if result.warnings:
        out += ["", "⚠️ **Warnings**", ""] + [f"- {w}" for w in result.warnings]
    out += [
        "",
        "<sub>Generated by llm-eval-harness. Tolerances live in <code>eval.toml</code> → <code>[gate.metrics.*]</code>.</sub>",
        "",
    ]
    return "\n".join(out)
