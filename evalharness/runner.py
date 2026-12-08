"""Run a prompt over the golden set: generate -> deterministic metrics -> LLM judge -> aggregate."""

from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from .config import file_sha256, load_golden
from .judge import judge_summary
from .metrics import deterministic_metrics
from .prompts import Prompt, load_prompt
from .providers import Provider

AGGREGATE_KEYS = [
    "fact_coverage",
    "schema_valid_rate",
    "pii_leak_rate",
    "length_ok_rate",
    "category_accuracy",
    "judge_faithfulness",
    "judge_completeness",
    "judge_pass_rate",
    "overall_pass_rate",
]


def evaluate_case(
    case: dict, prompt: Prompt, task_provider: Provider, judge_provider: Provider, rubric: Prompt, cfg: dict
) -> dict:
    m_cfg = cfg.get("metrics", {})
    threshold = int(cfg.get("judge", {}).get("pass_threshold", 4))
    user = prompt.render(transcript=case["transcript"])
    out = task_provider.complete(prompt.system, user, temperature=prompt.temperature, json_mode=False, tag="summarize")

    det = deterministic_metrics(
        out.text, case, min_words=int(m_cfg.get("min_words", 12)), max_words=int(m_cfg.get("max_words", 90))
    )
    score = judge_summary(judge_provider, rubric, case["transcript"], det["summary"])
    judge_pass = score.passed(threshold)

    failures = []
    if not det["schema_valid"]:
        failures.append("schema")
    if det["pii_leak"]:
        failures.append("pii")
    if not det["length_ok"]:
        failures.append("length")
    if det["fact_coverage"] < float(m_cfg.get("min_case_coverage", 1.0)):
        failures.append("facts")
    if not judge_pass:
        failures.append("judge")

    return {
        "id": case["id"],
        "scenario": case.get("scenario"),
        "output": out.text,
        "cached": out.cached,
        **det,
        "judge": score.to_dict(),
        "judge_pass": judge_pass,
        "passed": not failures,
        "failures": failures,
    }


def aggregate(cases: list[dict]) -> dict:
    def rate(key: str) -> float:
        return round(mean(1.0 if c[key] else 0.0 for c in cases), 4) if cases else 0.0

    cat = [c["category_correct"] for c in cases if c.get("category_correct") is not None]
    return {
        "n_cases": len(cases),
        "fact_coverage": round(mean(c["fact_coverage"] for c in cases), 4) if cases else 0.0,
        "schema_valid_rate": rate("schema_valid"),
        "pii_leak_rate": rate("pii_leak"),
        "length_ok_rate": rate("length_ok"),
        "category_accuracy": round(mean(1.0 if x else 0.0 for x in cat), 4) if cat else 0.0,
        "judge_faithfulness": round(mean(c["judge"]["faithfulness"] for c in cases), 4) if cases else 0.0,
        "judge_completeness": round(mean(c["judge"]["completeness"] for c in cases), 4) if cases else 0.0,
        "judge_pass_rate": rate("judge_pass"),
        "overall_pass_rate": rate("passed"),
    }


def run_eval(
    prompt_path: str,
    cfg: dict,
    task_provider: Provider,
    judge_provider: Provider,
    *,
    golden_path: str | None = None,
    limit: int | None = None,
    workers: int = 1,
    prompt_label: str | None = None,
) -> dict:
    task_cfg = cfg.get("task", {})
    golden_path = golden_path or task_cfg.get("golden_set", "data/golden.jsonl")
    prompt = load_prompt(prompt_path)
    rubric = load_prompt(task_cfg.get("judge_rubric", "prompts/judge_rubric.md"))
    cases = load_golden(golden_path)[:limit] if limit else load_golden(golden_path)

    def work(c: dict) -> dict:
        return evaluate_case(c, prompt, task_provider, judge_provider, rubric, cfg)

    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(work, cases))
    else:
        results = [work(c) for c in cases]

    return {
        "run": {
            "prompt_path": prompt_label or prompt.path,
            "prompt_version": prompt.version,
            "prompt_sha": prompt.sha256,
            "judge_rubric_sha": rubric.sha256,
            "golden_set": str(golden_path).replace("\\", "/"),
            "golden_sha": file_sha256(golden_path),
            "provider": task_provider.name,
            "model": task_provider.model,
            "judge_model": judge_provider.model,
            "judge_pass_threshold": int(cfg.get("judge", {}).get("pass_threshold", 4)),
            "cache_hits": getattr(task_provider, "hits", 0) + getattr(judge_provider, "hits", 0),
            "cache_misses": getattr(task_provider, "misses", 0) + getattr(judge_provider, "misses", 0),
            "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        },
        "aggregate": aggregate(results),
        "cases": results,
    }
