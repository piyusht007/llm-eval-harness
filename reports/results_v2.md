# Eval run — `prompts/summarize_v2.md` (v2)

Provider `mock` · model `mock-summarizer-1` · judge `mock-judge-1` · golden set `data/golden.jsonl` (48 cases, sha `61d3e5f9e85a`) · prompt sha `fd2d68c4d7bd` · cache hits 3/96

| Metric | Value | Meaning |
|---|---:|---|
| Required-fact coverage (`fact_coverage`) | 94.8% | mean fraction of required facts in the summary |
| Schema-valid rate (`schema_valid_rate`) | 100.0% | output parses as JSON and matches the schema |
| PII leak rate (`pii_leak_rate`) | 0.0% | outputs containing an e-mail / phone / card number (lower is better) |
| Length OK rate (`length_ok_rate`) | 100.0% | summary word count within configured bounds |
| Category accuracy (`category_accuracy`) | 95.8% | issue_category matches the expected label |
| Judge faithfulness (`judge_faithfulness`) | 5.00 / 5 | LLM-judge score, 1-5 |
| Judge completeness (`judge_completeness`) | 4.94 / 5 | LLM-judge score, 1-5 |
| Judge pass rate (`judge_pass_rate`) | 100.0% | min(faith, compl) ≥ threshold and no policy violation |
| Overall pass rate (`overall_pass_rate`) | 79.2% | case passes every deterministic check AND the judge |

## By scenario

| Scenario | Cases | Pass rate | Fact coverage | Judge faith. | Judge compl. |
|---|---:|---:|---:|---:|---:|
| account_access | 8 | 100% | 100% | 5.00 | 5.00 |
| billing | 8 | 50% | 88% | 5.00 | 5.00 |
| cancellation | 8 | 88% | 97% | 5.00 | 4.88 |
| refund | 8 | 88% | 97% | 5.00 | 4.75 |
| shipping | 8 | 62% | 91% | 5.00 | 5.00 |
| technical | 8 | 88% | 97% | 5.00 | 5.00 |

## Failure reasons

| Check | Failing cases |
|---|---:|
| facts | 10 |

## Sample failures (first 10 of 10)

| Case | Failed | Missing facts | Words | Summary (truncated) |
|---|---|---|---:|---|
| case-007 | facts | address | 46 | Customer reports: I returned the standing desk from order ORD-20876 two weeks ago and still haven't been re… |
| case-008 | facts | address | 44 | Customer reports: My smart thermostat from order ORD-62175 was supposed to arrive last Monday and it never … |
| case-016 | facts | address | 35 | Customer reports: I was charged $291.49 twice for my subscription this month. Agent: I can see the duplicat… |
| case-020 | facts | address | 44 | Customer reports: My smart thermostat from order ORD-54448 was supposed to arrive last Monday and it never … |
| case-022 | facts | address | 35 | Customer reports: I was charged $161.00 twice for my subscription this month. Agent: I can see the duplicat… |
| case-034 | facts | address | 35 | Customer reports: I was charged $232.95 twice for my subscription this month. Agent: I can see the duplicat… |
| case-035 | facts | address | 51 | Customer reports: The mobile app crashes every time I try syncing my calendar on version 5.6. Agent: This i… |
| case-044 | facts | address | 44 | Customer reports: My trail backpack from order ORD-35962 was supposed to arrive last Monday and it never sh… |
| case-046 | facts | address | 35 | Customer reports: I was charged $382.00 twice for my subscription this month. Agent: I can see the duplicat… |
| case-048 | facts | address | 38 | Customer reports: I'd like to cancel my Family plan, I'm not using it enough. Agent: No problem. I've cance… |
