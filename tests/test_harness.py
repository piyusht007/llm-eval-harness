"""Integration-ish tests: prompts, providers + cache, judge parsing, and an end-to-end mock run."""

import json
from pathlib import Path

import pytest

from evalharness.cli import main
from evalharness.config import load_config, load_golden
from evalharness.judge import parse_judge
from evalharness.prompts import load_prompt, parse_prompt
from evalharness.providers import CachedProvider, MockProvider
from evalharness.runner import AGGREGATE_KEYS, run_eval

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _chdir(monkeypatch):
    monkeypatch.chdir(ROOT)


def test_prompt_parsing_and_render():
    p = parse_prompt('---\nversion: v9\ntemperature: 0.2\n---\n## System\nBe nice {"json": 1}\n## User\nHi {{name}}')
    assert p.version == "v9" and p.temperature == 0.2
    assert p.render(name="Ada") == "Hi Ada"
    with pytest.raises(KeyError):
        p.render()


def test_prompt_requires_sections():
    with pytest.raises(ValueError):
        parse_prompt("## System\nonly system")


def test_all_prompt_files_parse():
    for f in list(Path("prompts").glob("*.md")) + list(Path("prompts/experiments").glob("*.md")):
        load_prompt(f)


def test_golden_set_is_well_formed():
    cases = load_golden("data/golden.jsonl")
    assert 40 <= len(cases) <= 60
    for c in cases:
        h = c["human_labels"]
        assert 1 <= h["faithfulness"] <= 5 and 1 <= h["completeness"] <= 5
        assert "@example.com" in c["transcript"] or "example.com" not in c["transcript"]


def test_mock_is_deterministic():
    m = MockProvider()
    a = m.complete(
        "Respond in JSON. Return only the JSON object.", "Conversation:\nCustomer: Hi, my order ORD-1 is late."
    )
    b = m.complete(
        "Respond in JSON. Return only the JSON object.", "Conversation:\nCustomer: Hi, my order ORD-1 is late."
    )
    assert a.text == b.text
    json.loads(a.text)


def test_cache_hits_on_second_call(tmp_path):
    calls = []

    class Counting(MockProvider):
        def complete(self, *a, **k):
            calls.append(1)
            return super().complete(*a, **k)

    p = CachedProvider(Counting(), tmp_path)
    first = p.complete("sys", "user")
    second = p.complete("sys", "user")
    assert len(calls) == 1 and not first.cached and second.cached and first.text == second.text
    assert (p.hits, p.misses) == (1, 1)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ('{"faithfulness": 4, "completeness": 5, "policy_violation": false, "rationale": "ok"}', (4, 5, False)),
        ('Here you go: {"faithfulness": "7", "completeness": 0, "policy_violation": true}', (5, 1, True)),
    ],
)
def test_parse_judge(raw, expected):
    s = parse_judge(raw)
    assert (s.faithfulness, s.completeness, s.policy_violation) == expected and s.error is None


def test_unparseable_judge_fails_closed():
    s = parse_judge("I think it's pretty good!")
    assert s.error and not s.passed(1)


def test_end_to_end_mock_run_v2_beats_v1(tmp_path):
    cfg = load_config("eval.toml")
    res = {}
    for v in ("v1", "v2"):
        task = CachedProvider(MockProvider("mock-summarizer-1"), tmp_path)
        judge = CachedProvider(MockProvider("mock-judge-1"), tmp_path)
        res[v] = run_eval(f"prompts/summarize_{v}.md", cfg, task, judge, limit=12)
    for k in AGGREGATE_KEYS:
        assert k in res["v2"]["aggregate"]
    assert res["v2"]["aggregate"]["pii_leak_rate"] == 0.0
    assert res["v2"]["aggregate"]["fact_coverage"] > res["v1"]["aggregate"]["fact_coverage"]
    assert res["v2"]["aggregate"]["overall_pass_rate"] > res["v1"]["aggregate"]["overall_pass_rate"]


def test_cli_gate_exit_codes(tmp_path):
    out = {}
    for name, prompt in (("v2", "prompts/summarize_v2.md"), ("v3", "prompts/experiments/summarize_v3_terse.md")):
        out[name] = tmp_path / f"{name}.json"
        assert main(["run", "--prompt", prompt, "--out", str(out[name]), "--no-cache", "--limit", "12"]) == 0
    assert main(["gate", "--baseline", str(out["v2"]), "--candidate", str(out["v2"])]) == 0
    assert (
        main(
            ["gate", "--baseline", str(out["v2"]), "--candidate", str(out["v3"]), "--out-md", str(tmp_path / "gate.md")]
        )
        == 1
    )
    assert "FAIL" in (tmp_path / "gate.md").read_text(encoding="utf-8")


def test_cli_calibrate_check():
    assert main(["calibrate", "--no-cache", "--check"]) == 0
