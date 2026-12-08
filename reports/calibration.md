# Judge calibration report

- **Judge model:** `mock-judge-1`  
- **Rubric:** `prompts/judge_rubric.md`  
- **Labeled items:** 48 (synthetic human labels, see README)  
- **Verdict:** ✅ judge is calibrated (min weighted κ 0.6, min pass/fail κ 0.6)

## Agreement per dimension

| Dimension | Cohen's κ | Weighted κ (quadratic) | Spearman ρ | Exact agree | Within ±1 | Judge bias |
|---|---:|---:|---:|---:|---:|---:|
| faithfulness | 0.287 | 0.886 | 0.616 | 73% | 98% | +0.08 |
| completeness | 0.266 | 0.820 | 0.837 | 42% | 96% | +0.12 |

### Confusion matrix — faithfulness (rows = human, columns = judge)

| human \ judge | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|
| **1** | 2 | · | 1 | · | · |
| **2** | 3 | · | · | · | · |
| **3** | · | · | · | · | · |
| **4** | · | · | · | · | 7 |
| **5** | · | · | · | 2 | 33 |

### Confusion matrix — completeness (rows = human, columns = judge)

| human \ judge | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|
| **1** | 6 | · | · | · | · |
| **2** | 8 | · | · | · | 2 |
| **3** | · | 4 | 3 | 1 | · |
| **4** | · | · | · | · | 12 |
| **5** | · | · | · | 1 | 11 |

## Pass/fail threshold selection

Judge passes an item when `min(faithfulness, completeness) >= t` and no policy violation.

| t | Judge pass rate | Precision | Recall | F1 | Accuracy | κ (pass/fail) | |
|---:|---:|---:|---:|---:|---:|---:|---|
| 2 | 52% | 0.72 | 1.00 | 0.84 | 85% | 0.711 |  |
| 3 | 46% | 0.82 | 1.00 | 0.90 | 92% | 0.830 |  |
| 4 | 42% | 0.90 | 1.00 | 0.95 | 96% | 0.913 | ⭐ recommended ⚙️ configured |
| 5 | 33% | 0.94 | 0.83 | 0.88 | 92% | 0.818 |  |

Pass/fail confusion at t=4: TP=18, FP=2, FN=0, TN=28.

## Largest disagreements (review these to improve the rubric)

| Case | Summary quality | Faith. human→judge | Compl. human→judge | Judge rationale |
|---|---|---|---|---|
| case-013 | hallucinated | 2→1 | 2→5 | 3/3 salient facts present; unsupported '$698.00', unsupported claim 'discount' |
| case-037 | partial | 5→5 | 2→5 | 3/3 salient facts present |
| case-003 | hallucinated | 2→1 | 2→1 | 0/1 salient facts present; unsupported 'ORD-00000', unsupported claim 'new account' |
| case-035 | missing_facts | 4→5 | 2→1 | 0/2 salient facts present |
| case-041 | hallucinated | 1→3 | 3→3 | 1/2 salient facts present; unsupported claim 'fixed' |
| case-046 | hallucinated | 2→1 | 2→1 | 1/3 salient facts present; unsupported 'TCK-61553', unsupported claim 'already' |
| case-001 | good | 5→5 | 4→5 | 3/3 salient facts present |
| case-002 | missing_facts | 5→5 | 2→1 | 0/3 salient facts present |
