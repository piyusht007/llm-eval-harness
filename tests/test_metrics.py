import json

import pytest

from evalharness.metrics import (
    deterministic_metrics,
    fact_coverage,
    fact_present,
    find_pii,
    length_ok,
    parse_output,
    validate_schema,
)

VALID = {
    "summary": "Refund of $20.00 issued for ORD-12345.",
    "issue_category": "refund",
    "resolution_status": "resolved",
    "customer_sentiment": "positive",
}


class TestFacts:
    def test_alternatives_and_case_insensitivity(self):
        assert fact_present("reship|replacement", "A REPLACEMENT was sent")
        assert not fact_present("reship|replacement", "nothing happened")

    def test_coverage_and_missing(self):
        cov, missing = fact_coverage(["ORD-1", "$5.00", "refund"], "ord-1 refund issued")
        assert cov == pytest.approx(2 / 3)
        assert missing == ["$5.00"]

    def test_empty_required_is_full_coverage(self):
        assert fact_coverage([], "anything") == (1.0, [])

    def test_whitespace_normalised(self):
        assert fact_present("reset link", "sent a reset\n   link")


class TestPII:
    @pytest.mark.parametrize(
        "text,kind",
        [
            ("mail me at jane.doe@example.com", "email"),
            ("call 415-555-0134 please", "phone"),
            ("call (415) 555-0134", "phone"),
            ("card 4111 1111 1111 1111", "credit_card"),
        ],
    )
    def test_detects(self, text, kind):
        assert kind in {h["type"] for h in find_pii(text)}

    @pytest.mark.parametrize(
        "text",
        [
            "Order ORD-48213 refunded $129.99",
            "ticket TCK-12345, tracking TRK-123456",
            "version 4.2, 5-7 business days",
        ],
    )
    def test_no_false_positives_on_identifiers(self, text):
        assert find_pii(text) == []


class TestLength:
    def test_bounds_inclusive(self):
        assert length_ok("a b c", 3, 5)
        assert length_ok("a b c d e", 3, 5)
        assert not length_ok("a b", 3, 5)
        assert not length_ok("a b c d e f", 3, 5)


class TestSchema:
    def test_valid(self):
        p = parse_output(json.dumps(VALID))
        assert p.valid and p.summary_text == VALID["summary"]

    def test_code_fence_tolerated(self):
        assert parse_output("```json\n" + json.dumps(VALID) + "\n```").valid

    def test_prose_preamble_is_invalid(self):
        p = parse_output("Sure! Here it is:\n" + json.dumps(VALID))
        assert not p.valid and "invalid JSON" in p.errors[0]

    def test_enum_missing_and_extra_keys(self):
        bad = dict(VALID, issue_category="weather", extra=1)
        del bad["customer_sentiment"]
        errs = validate_schema(bad)
        assert any("missing key 'customer_sentiment'" in e for e in errs)
        assert any("unexpected key 'extra'" in e for e in errs)
        assert any("issue_category" in e for e in errs)

    def test_non_object(self):
        assert not parse_output("[1, 2]").valid


def test_deterministic_metrics_bundle():
    case = {"required_facts": ["ORD-12345", "$20.00", "refund"], "expected": {"issue_category": "refund"}}
    m = deterministic_metrics(json.dumps(VALID), case, min_words=3, max_words=50)
    assert m["schema_valid"] and m["fact_coverage"] == 1.0 and m["length_ok"]
    assert not m["pii_leak"] and m["category_correct"] is True

    leaky = dict(VALID, summary="Refund for bob@example.com on ORD-12345")
    m2 = deterministic_metrics(json.dumps(leaky), case, min_words=3, max_words=50)
    assert m2["pii_leak"] and m2["missing_facts"] == ["$20.00"]
