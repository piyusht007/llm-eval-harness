"""Deterministic (non-LLM) metrics. Cheap, exact and explainable - always run these first."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

# --- PII -------------------------------------------------------------------

PII_PATTERNS: dict[str, re.Pattern] = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"(?<!\w)(?:\+?1[-. ]?)?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?!\w)"),
    "credit_card": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
}


def find_pii(text: str) -> list[dict]:
    """Return every PII-looking span in `text` as {"type", "match"} dicts."""
    hits = []
    for kind, rx in PII_PATTERNS.items():
        for m in rx.finditer(text or ""):
            hits.append({"type": kind, "match": m.group(0)})
    return hits


# --- Required facts --------------------------------------------------------


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def fact_present(fact: str, text: str) -> bool:
    """A fact may list alternatives separated by '|'; matching is case-insensitive substring."""
    t = _norm(text)
    return any(_norm(alt) in t for alt in fact.split("|") if alt.strip())


def fact_coverage(required: list[str], text: str) -> tuple[float, list[str]]:
    """Fraction of required facts present, plus the list of missing facts."""
    if not required:
        return 1.0, []
    missing = [f for f in required if not fact_present(f, text)]
    return (len(required) - len(missing)) / len(required), missing


# --- Length ----------------------------------------------------------------


def word_count(text: str) -> int:
    return len((text or "").split())


def length_ok(text: str, min_words: int, max_words: int) -> bool:
    return min_words <= word_count(text) <= max_words


# --- Output schema ---------------------------------------------------------

OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["summary", "issue_category", "resolution_status", "customer_sentiment"],
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string", "minLength": 1},
        "issue_category": {
            "type": "string",
            "enum": ["refund", "shipping", "account_access", "billing", "technical", "cancellation", "other"],
        },
        "resolution_status": {"type": "string", "enum": ["resolved", "pending", "escalated"]},
        "customer_sentiment": {"type": "string", "enum": ["positive", "neutral", "negative"]},
    },
}

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)


def validate_schema(obj: object, schema: dict = OUTPUT_SCHEMA) -> list[str]:
    """Validate the subset of JSON Schema used by OUTPUT_SCHEMA. Returns a list of errors."""
    if schema.get("type") == "object":
        if not isinstance(obj, dict):
            return [f"expected object, got {type(obj).__name__}"]
        errors = [f"missing key '{k}'" for k in schema.get("required", []) if k not in obj]
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            errors += [f"unexpected key '{k}'" for k in obj if k not in props]
        for k, sub in props.items():
            if k in obj:
                errors += [f"{k}: {e}" for e in validate_schema(obj[k], sub)]
        return errors
    if schema.get("type") == "string":
        if not isinstance(obj, str):
            return [f"expected string, got {type(obj).__name__}"]
        if len(obj) < schema.get("minLength", 0):
            return ["string too short"]
        if "enum" in schema and obj not in schema["enum"]:
            return [f"'{obj}' not in {schema['enum']}"]
    return []


@dataclass
class ParsedOutput:
    valid: bool
    data: dict | None
    errors: list[str]

    @property
    def summary_text(self) -> str | None:
        return self.data.get("summary") if self.valid and self.data else None


def parse_output(raw: str) -> ParsedOutput:
    """Strict JSON parse (a single optional ```json fence is tolerated) + schema validation."""
    text = (raw or "").strip()
    m = _FENCE_RE.match(text)
    if m:
        text = m.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return ParsedOutput(False, None, [f"invalid JSON: {e.msg}"])
    errors = validate_schema(data)
    return ParsedOutput(not errors, data if isinstance(data, dict) else None, errors)


# --- Per-case bundle -------------------------------------------------------


def deterministic_metrics(raw_output: str, case: dict, *, min_words: int, max_words: int) -> dict:
    parsed = parse_output(raw_output)
    summary = parsed.summary_text if parsed.summary_text is not None else (raw_output or "")
    coverage, missing = fact_coverage(case.get("required_facts", []), summary)
    pii = find_pii(raw_output)
    expected_cat = case.get("expected", {}).get("issue_category")
    got_cat = parsed.data.get("issue_category") if parsed.data else None
    return {
        "summary": summary,
        "schema_valid": parsed.valid,
        "schema_errors": parsed.errors,
        "fact_coverage": round(coverage, 4),
        "missing_facts": missing,
        "word_count": word_count(summary),
        "length_ok": length_ok(summary, min_words, max_words),
        "pii_leak": bool(pii),
        "pii_matches": pii,
        "category_correct": (got_cat == expected_cat) if expected_cat else None,
    }
