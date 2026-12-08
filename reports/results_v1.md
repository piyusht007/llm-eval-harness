# Eval run — `prompts/summarize_v1.md` (v1)

Provider `mock` · model `mock-summarizer-1` · judge `mock-judge-1` · golden set `data/golden.jsonl` (48 cases, sha `61d3e5f9e85a`) · prompt sha `54cb04d25cf3` · cache hits 0/96

| Metric | Value | Meaning |
|---|---:|---|
| Required-fact coverage (`fact_coverage`) | 52.8% | mean fraction of required facts in the summary |
| Schema-valid rate (`schema_valid_rate`) | 91.7% | output parses as JSON and matches the schema |
| PII leak rate (`pii_leak_rate`) | 54.2% | outputs containing an e-mail / phone / card number (lower is better) |
| Length OK rate (`length_ok_rate`) | 100.0% | summary word count within configured bounds |
| Category accuracy (`category_accuracy`) | 87.5% | issue_category matches the expected label |
| Judge faithfulness (`judge_faithfulness`) | 5.00 / 5 | LLM-judge score, 1-5 |
| Judge completeness (`judge_completeness`) | 2.92 / 5 | LLM-judge score, 1-5 |
| Judge pass rate (`judge_pass_rate`) | 14.6% | min(faith, compl) ≥ threshold and no policy violation |
| Overall pass rate (`overall_pass_rate`) | 12.5% | case passes every deterministic check AND the judge |

## By scenario

| Scenario | Cases | Pass rate | Fact coverage | Judge faith. | Judge compl. |
|---|---:|---:|---:|---:|---:|
| account_access | 8 | 38% | 100% | 5.00 | 5.00 |
| billing | 8 | 0% | 29% | 5.00 | 2.00 |
| cancellation | 8 | 0% | 45% | 5.00 | 2.38 |
| refund | 8 | 0% | 32% | 5.00 | 2.00 |
| shipping | 8 | 0% | 30% | 5.00 | 2.12 |
| technical | 8 | 38% | 80% | 5.00 | 4.00 |

## Failure reasons

| Check | Failing cases |
|---|---:|
| judge | 41 |
| facts | 37 |
| pii | 26 |
| schema | 4 |

## Sample failures (first 12 of 42)

| Case | Failed | Missing facts | Words | Summary (truncated) |
|---|---|---|---:|---|
| case-001 | pii, facts, judge | ORD-52445, $221.00 | 53 | Customer reports: I returned the standing desk from order the reference two weeks ago and still haven't bee… |
| case-002 | facts, judge | ORD-39260, TRK-151998 | 46 | Customer reports: My trail backpack from order the reference was supposed to arrive last Monday and it neve… |
| case-003 | pii, judge | — | 46 | Customer reports: I can't log in to my account and the password reset email never arrives (customer: Ibrahi… |
| case-004 | facts, judge | $330.00, TCK-25475 | 37 | Customer reports: I was charged the amount twice for my subscription this month. Agent: I can see the dupli… |
| case-005 | pii, facts, judge | 5.7 | 57 | Customer reports: The mobile app crashes every time I try exporting a report on the current version (custom… |
| case-006 | facts, judge | Premium, April 15 | 35 | Customer reports: I'd like to cancel my subscription plan, I'm not using it enough. Agent: No problem. I've… |
| case-007 | pii, facts, judge | ORD-20876, $96.49, address | 53 | Customer reports: I returned the standing desk from order the reference two weeks ago and still haven't bee… |
| case-008 | schema, facts, judge | ORD-62175, TRK-604913, address | 61 | Sure! Here is the summary you asked for: {"summary": "Customer reports: My smart thermostat from order the … |
| case-010 | schema, pii, facts, judge | $402.95, TCK-44702 | 56 | Sure! Here is the summary you asked for: {"summary": "Customer reports: I was charged the amount twice for … |
| case-011 | pii, facts, judge | 4.8 | 57 | Customer reports: The mobile app crashes every time I try syncing my calendar on the current version (custo… |
| case-012 | schema, facts, judge | Family, August 12 | 50 | Sure! Here is the summary you asked for: {"summary": "Customer reports: I'd like to cancel my subscription … |
| case-013 | pii, facts, judge | ORD-94296, $446.00 | 53 | Customer reports: I returned the espresso grinder from order the reference two weeks ago and still haven't … |
