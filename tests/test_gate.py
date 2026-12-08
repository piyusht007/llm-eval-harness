import pytest

from evalharness.gate import COMMENT_MARKER, check_metric, compare, gate_markdown

RULES = {
    "metrics": {
        "fact_coverage": {"direction": "higher", "max_regression": 0.02, "floor": 0.8},
        "pii_leak_rate": {"direction": "lower", "max_regression": 0.0, "ceiling": 0.0},
        "judge_faithfulness": {"direction": "higher", "max_regression": 0.1},
    }
}


def run(cov=0.95, pii=0.0, faith=4.8, cases=None, golden="abc"):
    return {
        "run": {
            "prompt_path": "p.md",
            "prompt_version": "v",
            "golden_sha": golden,
            "judge_rubric_sha": "r",
            "judge_model": "j",
            "judge_pass_threshold": 4,
        },
        "aggregate": {"n_cases": 2, "fact_coverage": cov, "pii_leak_rate": pii, "judge_faithfulness": faith},
        "cases": cases or [],
    }


def test_identical_runs_pass():
    r = compare(run(), run(), RULES)
    assert r.passed and not r.warnings


def test_improvement_passes():
    assert compare(run(cov=0.85), run(cov=0.99), RULES).passed


def test_regression_within_tolerance_passes_at_boundary():
    # exactly at tolerance (float noise must not flip the verdict)
    assert compare(run(cov=0.95), run(cov=0.93), RULES).passed


def test_regression_beyond_tolerance_fails():
    r = compare(run(cov=0.95), run(cov=0.92), RULES)
    assert not r.passed
    bad = [c for c in r.checks if not c.passed]
    assert [c.name for c in bad] == ["fact_coverage"] and "regressed" in bad[0].reasons[0]


def test_lower_is_better_direction():
    r = compare(run(pii=0.0), run(pii=0.02), RULES)
    chk = next(c for c in r.checks if c.name == "pii_leak_rate")
    assert not chk.passed and chk.regression == pytest.approx(0.02)
    assert any("ceiling" in x for x in chk.reasons)


def test_floor_enforced_even_without_regression():
    r = compare(run(cov=0.70), run(cov=0.70), RULES)
    chk = next(c for c in r.checks if c.name == "fact_coverage")
    assert not chk.passed and chk.reasons == ["below floor 0.8"]


def test_missing_metric_in_candidate_fails():
    cand = run()
    del cand["aggregate"]["judge_faithfulness"]
    assert not compare(run(), cand, RULES).passed


def test_missing_metric_in_baseline_warns_only():
    base = run()
    del base["aggregate"]["judge_faithfulness"]
    r = compare(base, run(), RULES)
    assert r.passed and any("missing from baseline" in w for w in r.warnings)


def test_golden_set_mismatch_warns():
    r = compare(run(golden="aaa"), run(golden="bbb"), RULES)
    assert any("golden set differs" in w for w in r.warnings)


def test_case_level_diff():
    base = run(cases=[{"id": "a", "passed": True, "failures": []}, {"id": "b", "passed": False, "failures": ["pii"]}])
    cand = run(
        cases=[
            {"id": "a", "passed": False, "failures": ["facts"], "missing_facts": ["x|y"]},
            {"id": "b", "passed": True, "failures": []},
        ]
    )
    r = compare(base, cand, RULES)
    assert [n["id"] for n in r.newly_failing] == ["a"] and r.newly_passing == ["b"]
    md = gate_markdown(r, base, cand)
    assert md.startswith(COMMENT_MARKER)
    assert "x or y" in md  # '|' would break the markdown table


def test_markdown_verdict_and_rows():
    r = compare(run(cov=0.95), run(cov=0.5), RULES)
    md = gate_markdown(r, run(cov=0.95), run(cov=0.5))
    assert "FAIL" in md and "`fact_coverage`" in md and "-0.450" in md


def test_invalid_direction_rejected():
    with pytest.raises(ValueError):
        check_metric("x", 1, 1, {"direction": "sideways"})


def test_empty_rules_rejected():
    with pytest.raises(ValueError):
        compare(run(), run(), {})
