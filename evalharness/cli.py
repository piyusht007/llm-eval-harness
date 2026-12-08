"""Command-line interface.

evalharness run        --prompt prompts/summarize_v2.md --out reports/results_v2.json --report reports/results_v2.md
evalharness calibrate  --report reports/calibration.md [--check]
evalharness gate       --baseline A.json --candidate B.json --summary-md gate.md   (exit 1 on regression)
evalharness prompt-path --config eval.toml                                         (prints [task].prompt)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .calibration import calibrate, calibration_markdown, calibration_passed
from .config import load_config, load_dotenv, load_golden
from .gate import compare, gate_markdown
from .prompts import load_prompt
from .providers import get_provider
from .report import run_markdown


def _write(path: str | None, text: str) -> None:
    if path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def cmd_run(args: argparse.Namespace) -> int:
    from .runner import run_eval

    cfg = load_config(args.config)
    prompt = args.prompt or cfg["task"]["prompt"]
    task_p = get_provider(args.provider, role="task", use_cache=not args.no_cache)
    judge_p = get_provider(args.judge_provider or args.provider, role="judge", use_cache=not args.no_cache)
    results = run_eval(
        prompt,
        cfg,
        task_p,
        judge_p,
        golden_path=args.golden,
        limit=args.limit,
        workers=args.workers,
        prompt_label=args.prompt_label,
    )
    _write(args.out, json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    md = run_markdown(results)
    _write(args.report, md)
    agg = results["aggregate"]
    print(
        f"[run] {results['run']['prompt_path']} ({results['run']['prompt_version']}) on {agg['n_cases']} cases: "
        f"overall_pass_rate={agg['overall_pass_rate']:.1%} fact_coverage={agg['fact_coverage']:.1%} "
        f"pii_leak_rate={agg['pii_leak_rate']:.1%} schema_valid_rate={agg['schema_valid_rate']:.1%} "
        f"judge_faith={agg['judge_faithfulness']:.2f} judge_compl={agg['judge_completeness']:.2f} "
        f"(cache {results['run']['cache_hits']} hits / {results['run']['cache_misses']} misses)"
    )
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    rubric_path = cfg["task"].get("judge_rubric", "prompts/judge_rubric.md")
    judge_p = get_provider(args.judge_provider, role="judge", use_cache=not args.no_cache)
    cal = calibrate(load_golden(args.golden or cfg["task"]["golden_set"]), judge_p, load_prompt(rubric_path))
    c_cfg = cfg.get("calibration", {})
    kw = dict(
        configured_threshold=int(cfg.get("judge", {}).get("pass_threshold", 4)),
        min_weighted_kappa=float(c_cfg.get("min_weighted_kappa", 0.6)),
        min_pass_kappa=float(c_cfg.get("min_pass_kappa", 0.6)),
    )
    md = calibration_markdown(cal, judge_model=judge_p.model, rubric_path=rubric_path, **kw)
    _write(args.report, md)
    _write(args.out, json.dumps(cal, indent=2) + "\n")
    ok = calibration_passed(cal, **kw)
    d = cal["dimensions"]
    print(
        f"[calibrate] n={cal['n']} weighted_kappa faith={d['faithfulness']['weighted_kappa']:.3f} "
        f"compl={d['completeness']['weighted_kappa']:.3f} spearman faith={d['faithfulness']['spearman']:.3f} "
        f"compl={d['completeness']['spearman']:.3f} recommended_threshold={cal['recommended_threshold']} "
        f"configured={kw['configured_threshold']} -> {'CALIBRATED' if ok else 'NOT CALIBRATED'}"
    )
    if args.summary_md:
        with open(args.summary_md, "a", encoding="utf-8") as f:
            f.write(md + "\n")
    return 0 if ok or not args.check else 1


def cmd_gate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    candidate = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
    result = compare(baseline, candidate, cfg.get("gate", {}))
    md = gate_markdown(result, baseline, candidate)
    _write(args.out_md, md)
    _write(args.out_json, json.dumps(result.to_dict(), indent=2) + "\n")
    if args.summary_md:
        with open(args.summary_md, "a", encoding="utf-8") as f:
            f.write(md + "\n")
    failed = [c.name for c in result.checks if not c.passed]
    print(
        f"[gate] {'PASS' if result.passed else 'FAIL'}"
        + (f" - regressed: {', '.join(failed)}" if failed else "")
        + f" ({len(result.newly_failing)} newly failing, {len(result.newly_passing)} newly passing cases)"
    )
    return 0 if result.passed else 1


def cmd_prompt_path(args: argparse.Namespace) -> int:
    print(load_config(args.config)["task"]["prompt"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="evalharness", description="LLM prompt eval harness + CI gate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="evaluate a prompt on the golden set")
    r.add_argument("--config", default="eval.toml")
    r.add_argument("--prompt", help="prompt file (default: [task].prompt in config)")
    r.add_argument("--prompt-label", help="display name recorded in results (e.g. 'prompts/x.md @ base')")
    r.add_argument("--golden", help="golden set JSONL (default: [task].golden_set)")
    r.add_argument("--provider", help="mock | openai | azure (default: $EVAL_PROVIDER or mock)")
    r.add_argument("--judge-provider", help="provider for the judge (default: same as --provider)")
    r.add_argument("--out", help="write results JSON here")
    r.add_argument("--report", help="write a markdown report here")
    r.add_argument("--limit", type=int)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--no-cache", action="store_true")
    r.set_defaults(func=cmd_run)

    c = sub.add_parser("calibrate", help="measure judge agreement with human labels")
    c.add_argument("--config", default="eval.toml")
    c.add_argument("--golden")
    c.add_argument("--judge-provider")
    c.add_argument("--report", help="write markdown report here")
    c.add_argument("--out", help="write calibration JSON here")
    c.add_argument("--summary-md", help="append markdown to this file (e.g. $GITHUB_STEP_SUMMARY)")
    c.add_argument("--check", action="store_true", help="exit 1 if the judge is not calibrated")
    c.add_argument("--no-cache", action="store_true")
    c.set_defaults(func=cmd_calibrate)

    g = sub.add_parser("gate", help="compare candidate vs baseline results; exit 1 on regression")
    g.add_argument("--config", default="eval.toml")
    g.add_argument("--baseline", required=True)
    g.add_argument("--candidate", required=True)
    g.add_argument("--out-md", help="write markdown verdict here")
    g.add_argument("--out-json", help="write machine-readable verdict here")
    g.add_argument("--summary-md", help="append markdown to this file (e.g. $GITHUB_STEP_SUMMARY)")
    g.set_defaults(func=cmd_gate)

    p = sub.add_parser("prompt-path", help="print [task].prompt from a config file")
    p.add_argument("--config", default="eval.toml")
    p.set_defaults(func=cmd_prompt_path)
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    load_dotenv()
    args = build_parser().parse_args(argv)
    return args.func(args)
