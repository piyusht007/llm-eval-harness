# Eval run — `prompts/experiments/summarize_v3_terse.md` (v3-terse)

Provider `mock` · model `mock-summarizer-1` · judge `mock-judge-1` · golden set `data/golden.jsonl` (48 cases, sha `61d3e5f9e85a`) · prompt sha `80fc5db7474b` · cache hits 0/96

| Metric | Value | Meaning |
|---|---:|---|
| Required-fact coverage (`fact_coverage`) | 36.3% | mean fraction of required facts in the summary |
| Schema-valid rate (`schema_valid_rate`) | 100.0% | output parses as JSON and matches the schema |
| PII leak rate (`pii_leak_rate`) | 0.0% | outputs containing an e-mail / phone / card number (lower is better) |
| Length OK rate (`length_ok_rate`) | 0.0% | summary word count within configured bounds |
| Category accuracy (`category_accuracy`) | 95.8% | issue_category matches the expected label |
| Judge faithfulness (`judge_faithfulness`) | 4.96 / 5 | LLM-judge score, 1-5 |
| Judge completeness (`judge_completeness`) | 1.85 / 5 | LLM-judge score, 1-5 |
| Judge pass rate (`judge_pass_rate`) | 0.0% | min(faith, compl) ≥ threshold and no policy violation |
| Overall pass rate (`overall_pass_rate`) | 0.0% | case passes every deterministic check AND the judge |

## By scenario

| Scenario | Cases | Pass rate | Fact coverage | Judge faith. | Judge compl. |
|---|---:|---:|---:|---:|---:|
| account_access | 8 | 0% | 29% | 5.00 | 1.00 |
| billing | 8 | 0% | 29% | 4.88 | 2.00 |
| cancellation | 8 | 0% | 65% | 5.00 | 3.00 |
| refund | 8 | 0% | 32% | 5.00 | 2.12 |
| shipping | 8 | 0% | 30% | 4.88 | 2.00 |
| technical | 8 | 0% | 32% | 5.00 | 1.00 |

## Failure reasons

| Check | Failing cases |
|---|---:|
| length | 48 |
| facts | 48 |
| judge | 48 |

## Sample failures (first 12 of 48)

| Case | Failed | Missing facts | Words | Summary (truncated) |
|---|---|---|---:|---|
| case-001 | length, facts, judge | $221.00, refund | 10 | Customer reports: I returned the standing desk from order ORD-52445 |
| case-002 | length, facts, judge | TRK-151998, reship or replacement | 10 | Customer reports: My trail backpack from order ORD-39260 was supposed |
| case-003 | length, facts, judge | reset link, typo or corrected | 10 | Customer reports: I can't log in to my account and |
| case-004 | length, facts, judge | TCK-25475, escalat | 10 | Customer reports: I was charged $330.00 twice for my subscription |
| case-005 | length, facts, judge | 5.7, workaround or web app | 10 | Customer reports: The mobile app crashes every time I try |
| case-006 | length, facts, judge | April 15 | 10 | Customer reports: I'd like to cancel my Premium plan, I'm |
| case-007 | length, facts, judge | $96.49, refund, address | 10 | Customer reports: I returned the standing desk from order ORD-20876 |
| case-008 | length, facts, judge | TRK-604913, reship or replacement, address | 10 | Customer reports: My smart thermostat from order ORD-62175 was supposed |
| case-009 | length, facts, judge | reset link, typo or corrected, address | 10 | Customer reports: I can't log in to my account and |
| case-010 | length, facts, judge | TCK-44702, escalat | 10 | Customer reports: I was charged $402.95 twice for my subscription |
| case-011 | length, facts, judge | 4.8, workaround or web app | 10 | Customer reports: The mobile app crashes every time I try |
| case-012 | length, facts, judge | August 12 | 10 | Customer reports: I'd like to cancel my Family plan, I'm |
