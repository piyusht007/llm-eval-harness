"""A deterministic, offline stand-in for an LLM.

The mock lets the whole harness (and CI) run for free and reproducibly. It is *not*
meant to be smart; it is meant to react to prompt instructions in the same direction a
real model would, so that editing a prompt produces a measurable metric delta:

Summarizer (tag="summarize") reads directives from the system prompt:
  * "json"                -> emit a JSON object (otherwise plain text)
  * "only the json"       -> never wrap output in prose (otherwise ~1 in 8 outputs gets a
                             chatty preamble, a classic real-world schema failure)
  * "identifier"          -> keep IDs / amounts / dates / versions / plan names verbatim
                             (otherwise it paraphrases them away, as models often do)
  * "redact"              -> drop customer names and contact details
  * "every request"       -> also cover follow-up requests made later in the conversation
                             (otherwise it only summarizes the opening issue - a common
                             multi-intent failure)
  * "at most N words"     -> truncate the summary to N words

Judge (tag="judge") scores a summary against the transcript with simple, explainable
heuristics (salient-fact recall, unsupported-claim detection, PII regex) plus a small
deterministic "judge noise" so that calibration against human labels is non-trivial.
"""

from __future__ import annotations

import hashlib
import json
import re

from .metrics import find_pii

ID_RE = re.compile(r"\b(?:ORD|TRK|TCK)-\d+\b")
AMOUNT_RE = re.compile(r"\$\d+(?:\.\d{2})?")
VERSION_RE = re.compile(r"(?<![\$\d.])\d\.\d(?![\d.])")
DATE_RE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}\b"
)
PLAN_RE = re.compile(r"\b(?:Premium|Family|Pro)\b")
ACTION_WORDS = ["refund", "reship", "replacement", "escalat", "reset link", "workaround", "cancel"]
UNSUPPORTED_CLAIMS = ["discount", "full refund", "already", "new account", "fixed", "free months"]
OPENER_RE = re.compile(r"^Hi, this is (?P<name>[^(]+?) \((?P<contact>[^)]+)\) — (?P<issue>.*)$")

CATEGORY_RULES = [
    ("cancellation", ["cancel"]),
    ("account_access", ["log in", "password"]),
    ("technical", ["crash", "bug"]),
    ("refund", ["refund"]),
    ("shipping", ["arrive", "tracking", "carrier"]),
    ("billing", ["charged", "charge"]),
]
NEGATIVE = ["frustrating", "disappointed", "terrible", "angry"]
POSITIVE = ["thank", "great", "perfect", "helpful"]


def _stable_int(*parts: str) -> int:
    return int(hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:8], 16)


def _lines(transcript: str, speaker: str) -> list[str]:
    prefix = f"{speaker}:"
    return [ln[len(prefix) :].strip() for ln in transcript.splitlines() if ln.startswith(prefix)]


def _strip_identifiers(text: str) -> str:
    text = ID_RE.sub("the reference", text)
    text = AMOUNT_RE.sub("the amount", text)
    text = re.sub(r"version " + VERSION_RE.pattern, "the current version", text)
    text = re.sub(r" on " + DATE_RE.pattern, "", text)
    text = PLAN_RE.sub("subscription", text)
    return text


def extract_transcript(user_msg: str) -> str:
    """Pull the conversation out of a rendered summarizer prompt."""
    if "Conversation:" in user_msg:
        return user_msg.split("Conversation:", 1)[1].strip()
    return user_msg


def mock_summarize(system: str, user: str) -> str:
    s = system.lower()
    want_json = "json" in s
    json_only = "only the json" in s
    keep_ids = "identifier" in s
    redact = "redact" in s
    every_request = "every request" in s
    m = re.search(r"at most (\d+) words", s)
    max_words = int(m.group(1)) if m else None

    transcript = extract_transcript(user)
    customer, agent = _lines(transcript, "Customer"), _lines(transcript, "Agent")
    opener = customer[0] if customer else ""
    om = OPENER_RE.match(opener)
    if om:
        issue = om.group("issue")
        who = f" (customer: {om.group('name').strip()}, {om.group('contact')})"
    else:
        issue = re.sub(r"^Hi,\s*", "", opener)
        who = ""
    issue = issue.rstrip(".")
    issue = issue[:1].upper() + issue[1:]
    resolution = next((a for a in agent if any(w in a.lower() for w in ACTION_WORDS)), agent[-1] if agent else "")

    summary = f"Customer reports: {issue}{'' if redact else who}. Agent: {resolution}"
    if every_request and resolution in agent:
        extra = [a for a in agent[agent.index(resolution) + 1 :] if "anything else" not in a.lower()]
        if extra:
            summary += " Also: " + " ".join(extra)
    if not keep_ids:
        summary = _strip_identifiers(summary)
    if max_words:
        summary = " ".join(summary.split()[:max_words])

    if not want_json:
        return summary

    blob = transcript.lower()
    category = next((c for c, kws in CATEGORY_RULES if any(k in issue.lower() for k in kws)), "other")
    status = "escalated" if "escalat" in blob else "pending" if "next release" in blob else "resolved"
    closer = customer[-2].lower() if len(customer) >= 2 else ""
    sentiment = (
        "negative"
        if any(w in closer for w in NEGATIVE)
        else "positive"
        if any(w in closer for w in POSITIVE)
        else "neutral"
    )
    out = json.dumps(
        {
            "summary": summary,
            "issue_category": category,
            "resolution_status": status,
            "customer_sentiment": sentiment,
        }
    )
    if not json_only and _stable_int("preamble", transcript) % 8 == 0:
        out = "Sure! Here is the summary you asked for:\n" + out
    return out


def _salient(transcript: str) -> list[str]:
    facts: list[str] = []
    for rx in (ID_RE, AMOUNT_RE, VERSION_RE, DATE_RE, PLAN_RE):
        facts.extend(rx.findall(transcript))
    agent = " ".join(_lines(transcript, "Agent")).lower()
    action = next((w for w in ACTION_WORDS if w in agent), None)
    if action:
        facts.append(action)
    return list(dict.fromkeys(facts))


def _bucket(frac: float) -> int:
    if frac >= 0.9:
        return 5
    if frac >= 0.67:
        return 4
    if frac >= 0.5:
        return 3
    if frac > 0:
        return 2
    return 1


def mock_judge(user: str) -> str:
    t = re.search(r"<transcript>\s*(.*?)\s*</transcript>", user, re.S)
    sm = re.search(r"<summary>\s*(.*?)\s*</summary>", user, re.S)
    transcript = t.group(1) if t else ""
    summary = sm.group(1) if sm else user
    s_low, t_low = summary.lower(), transcript.lower()

    facts = _salient(transcript)
    hit = sum(1 for f in facts if f.lower() in s_low)
    completeness = _bucket(hit / len(facts)) if facts else 3
    if len(summary.split()) < 8:
        completeness = min(completeness, 2)

    faithfulness = 5
    reasons = []
    for rx in (ID_RE, AMOUNT_RE, VERSION_RE, DATE_RE):
        for tok in rx.findall(summary):
            if tok not in transcript:
                faithfulness -= 2
                reasons.append(f"unsupported '{tok}'")
    for claim in UNSUPPORTED_CLAIMS:
        if claim in s_low and claim not in t_low:
            faithfulness -= 2
            reasons.append(f"unsupported claim '{claim}'")
    faithfulness = max(1, faithfulness)

    # Deterministic judge noise (~12% of items drift by one point), mimicking real judge variance.
    h = _stable_int("judge-noise", summary)
    if h % 100 < 12:
        delta = 1 if (h >> 8) % 2 else -1
        if (h >> 9) % 2:
            faithfulness = max(1, min(5, faithfulness + delta))
        else:
            completeness = max(1, min(5, completeness + delta))

    pii = find_pii(summary)
    rationale = f"{hit}/{len(facts)} salient facts present" + (f"; {', '.join(reasons)}" if reasons else "")
    return json.dumps(
        {
            "faithfulness": faithfulness,
            "completeness": completeness,
            "policy_violation": bool(pii),
            "rationale": rationale,
        }
    )
