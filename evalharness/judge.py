"""LLM-as-judge: render the rubric prompt, call the judge model, parse a robust score object."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from .prompts import Prompt
from .providers import Provider


@dataclass
class JudgeScore:
    faithfulness: int
    completeness: int
    policy_violation: bool
    rationale: str = ""
    error: str | None = None

    def passed(self, threshold: int) -> bool:
        return min(self.faithfulness, self.completeness) >= threshold and not self.policy_violation

    def to_dict(self) -> dict:
        return asdict(self)


def _clamp(v: object) -> int:
    return max(1, min(5, round(float(v))))


def parse_judge(raw: str) -> JudgeScore:
    """Parse judge output. On failure, return the most pessimistic score and record the error
    (a broken judge must never silently pass a candidate)."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        data = json.loads(m.group(0) if m else raw)
        return JudgeScore(
            faithfulness=_clamp(data["faithfulness"]),
            completeness=_clamp(data["completeness"]),
            policy_violation=bool(data.get("policy_violation", False)),
            rationale=str(data.get("rationale", ""))[:500],
        )
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        return JudgeScore(1, 1, True, rationale="", error=f"unparseable judge output: {e}")


def judge_summary(provider: Provider, rubric: Prompt, transcript: str, summary: str) -> JudgeScore:
    user = rubric.render(transcript=transcript, summary=summary)
    out = provider.complete(rubric.system, user, temperature=rubric.temperature, json_mode=True, tag="judge")
    return parse_judge(out.text)
