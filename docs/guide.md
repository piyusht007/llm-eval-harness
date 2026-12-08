# Guide: how the harness works

The [README](../README.md) explains the idea in plain words. This page is the reference: the architecture, every metric, the CI gate, real-model setup, how to add cases and prompts, and the design decisions.

- [Architecture](#architecture)
- [The eval loop](#the-eval-loop)
- [Metrics](#metrics)
- [Sample results](#sample-results)
- [Quickstart](#quickstart)
- [Using a real model (OpenAI / Azure OpenAI)](#using-a-real-model-openai--azure-openai)
- [The PR gate in GitHub Actions](#the-pr-gate-in-github-actions)
- [How to add a golden case](#how-to-add-a-golden-case)
- [How to add / change a prompt](#how-to-add--change-a-prompt)
- [Design decisions](#design-decisions)

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
        P["prompts/*.md<br/>(versioned prompt files)"]
        G["data/golden.jsonl<br/>transcripts · required facts ·<br/>expected labels · human labels"]
        R["prompts/judge_rubric.md"]
        C["eval.toml<br/>thresholds & tolerances"]
    end

    subgraph Providers["Provider layer"]
        direction TB
        CACHE[("Response cache<br/>.eval_cache/<br/>sha256(provider, model, prompt)")]
        MOCK["MockProvider<br/>offline · deterministic"]
        OAI["OpenAIProvider"]
        AZ["AzureOpenAIProvider"]
        CACHE --> MOCK & OAI & AZ
    end

    subgraph Harness["evalharness"]
        RUN["runner<br/>render → generate → score"]
        DET["deterministic metrics<br/>facts · length · PII · schema · category"]
        JUDGE["LLM-as-judge<br/>faithfulness · completeness · policy"]
        CAL["calibration<br/>κ · weighted κ · Spearman ·<br/>confusion · threshold sweep"]
        GATE["gate<br/>baseline vs candidate"]
    end

    P --> RUN
    G --> RUN
    R --> JUDGE
    C --> RUN & GATE & CAL
    RUN <--> CACHE
    JUDGE <--> CACHE
    RUN --> DET --> JUDGE
    G --> CAL
    JUDGE --> CAL
    RUN -->|results.json| GATE
    GATE -->|"markdown + exit code"| CI["GitHub Actions<br/>job summary · PR comment · ✅/❌"]
    CAL -->|calibration.md| CI
```

## The eval loop

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant PR as Pull request
    participant CI as prompt-eval-gate.yml
    participant H as evalharness
    participant LLM as Provider (mock / OpenAI / Azure) + cache

    Dev->>PR: edit prompts/summarize_v2.md (or point eval.toml at v3)
    PR->>CI: pull_request (paths: prompts/**, data/**, eval.toml)
    CI->>CI: git show BASE:eval.toml → baseline prompt path<br/>git show BASE:prompt-path → .ci/baseline_prompt.md
    CI->>H: run baseline prompt on the PR's golden set
    H->>LLM: generate + judge (cache hit = free)
    CI->>H: run candidate prompt on the same golden set
    H->>LLM: generate + judge
    CI->>H: calibrate --check (judge still agrees with humans?)
    CI->>H: gate --baseline --candidate
    H-->>CI: gate.md + exit 0 / 1
    CI->>PR: sticky comment + job summary
    alt any metric regressed beyond tolerance
        CI-->>PR: ❌ check fails → merge blocked (branch protection)
    else
        CI-->>PR: ✅ check passes
    end
```

Two important properties:

1. **Baseline and candidate are scored on the same golden set and with the same judge** (the PR head's), so the delta isolates the prompt change. If the golden set, rubric, judge model or judge threshold differ between the two runs the gate prints a warning.
2. **The judge itself is under test.** Every gate run re-checks judge ↔ human agreement; if someone "improves" the rubric and agreement drops below the configured κ, CI fails.

## Metrics

| Metric (`results.json → aggregate`) | Type | Direction | Default gate rule (`eval.toml`) | Why it matters |
|---|---|:-:|---|---|
| `fact_coverage` | deterministic | ↑ | tol 0.02, floor 0.80 | Required facts (IDs, amounts, dates, actions) per case; `"a\|b"` accepts alternatives |
| `schema_valid_rate` | deterministic | ↑ | tol 0, floor 1.0 | Output must parse as JSON and match the schema (enums, required keys, no extras) |
| `pii_leak_rate` | deterministic | ↓ | tol 0, ceiling 0 | E-mail / phone / card-number regex on the raw output — a hard guardrail |
| `length_ok_rate` | deterministic | ↑ | tol 0.05 | Summary word count within `[min_words, max_words]` |
| `category_accuracy` | deterministic | ↑ | tol 0.03 | `issue_category` equals the labeled category |
| `judge_faithfulness` | LLM judge (1-5) | ↑ | tol 0.10 | No invented facts, amounts or outcomes |
| `judge_completeness` | LLM judge (1-5) | ↑ | tol 0.15 | Issue + identifiers + resolution captured |
| `judge_pass_rate` | LLM judge | ↑ | reported | `min(faith, compl) ≥ threshold` and no policy violation |
| `overall_pass_rate` | combined | ↑ | tol 0.03, floor 0.75 | A case passes **every** deterministic check **and** the judge |

Calibration metrics (judge vs. human, [`reports/calibration.md`](../reports/calibration.md)):

| Statistic | Used for |
|---|---|
| Cohen's κ (unweighted) | Exact-agreement beyond chance on the 1-5 scale |
| Quadratic-weighted κ | Ordinal agreement — a 4-vs-5 disagreement costs far less than 1-vs-5. **Gated** (`min_weighted_kappa`) |
| Spearman ρ | Does the judge rank summaries in the same order as humans? |
| Confusion matrix | *Where* the judge disagrees (too lenient? too harsh at the extremes?) |
| Threshold sweep (precision / recall / F1 / κ on pass-fail) | Picks the judge pass threshold that best reproduces human pass/fail. **Gated** (`min_pass_kappa`) |

## Sample results

All numbers below come from the committed reports in [`reports/`](../reports), produced offline with the mock provider.

**Prompt versions on the 48-case golden set**

| Prompt | Fact coverage | Schema valid | PII leak | Length OK | Judge faith. | Judge compl. | **Overall pass** |
|---|---:|---:|---:|---:|---:|---:|---:|
| [`summarize_v1`](../prompts/summarize_v1.md) — basic instructions | 52.8% | 91.7% | 54.2% | 100% | 5.00 | 2.92 | **12.5%** |
| [`summarize_v2`](../prompts/summarize_v2.md) — keep identifiers, redact PII, JSON only | 94.8% | 100% | 0.0% | 100% | 5.00 | 4.94 | **79.2%** |
| [`experiments/summarize_v3_terse`](../prompts/experiments/summarize_v3_terse.md) — "≤ 10 words" | 36.3% | 100% | 0.0% | 0% | 4.96 | 1.85 | **0.0%** |

Notice that **v2's judge pass rate is 100% but its overall pass rate is 79%**: ten transcripts contain a second, follow-up request (a delivery-address change) that v2 never summarizes. The judge didn't flag it; the deterministic `required_facts` check did. That is exactly why the harness runs both. (See [`reports/results_v2.md`](../reports/results_v2.md) — a natural next prompt, "summarize every request", is left as an exercise below.)

**Gate — one pass, one intentional fail**

| Scenario | Command | Result |
|---|---|---|
| v1 → v2 (real improvement) | `evalharness gate --baseline reports/results_v1.json --candidate reports/results_v2.json` | ✅ exit 0 — [`reports/gate_pass_v1_to_v2.md`](../reports/gate_pass_v1_to_v2.md) |
| v2 → v3-terse (token-saving "optimization") | `evalharness gate --baseline reports/results_v2.json --candidate reports/results_v3_terse.json` | ❌ exit 1 — [`reports/gate_fail_v2_to_v3_terse.md`](../reports/gate_fail_v2_to_v3_terse.md) |

What the PR comment looks like for the failing change (excerpt):

> ## 🧪 Prompt eval gate
> ❌ **FAIL** — candidate prompt regresses one or more metrics
>
> | Metric | Baseline | Candidate | Δ | Rule | Status |
> |---|---:|---:|---:|---|---|
> | `fact_coverage` | 0.948 | 0.363 | -0.585 | ↑ better, tol 0.02, floor 0.8 | ❌ regressed by 0.5851 (tolerance 0.02); below floor 0.8 |
> | `schema_valid_rate` | 1.000 | 1.000 | +0.000 | ↑ better, tol 0, floor 1 | ✅ |
> | `pii_leak_rate` | 0.000 | 0.000 | +0.000 | ↓ better, tol 0, ceiling 0 | ✅ |
> | `length_ok_rate` | 1.000 | 0.000 | -1.000 | ↑ better, tol 0.05 | ❌ regressed by 1 (tolerance 0.05) |
> | `judge_completeness` | 4.938 | 1.854 | -3.083 | ↑ better, tol 0.15 | ❌ regressed by 3.083 (tolerance 0.15) |
> | `overall_pass_rate` | 0.792 | 0.000 | -0.792 | ↑ better, tol 0.03, floor 0.75 | ❌ regressed by 0.7917 (tolerance 0.03); below floor 0.75 |
>
> ▸ ❌ 38 case(s) passed on baseline but fail on candidate *(collapsible table with failed checks and missing facts per case)*

**Judge calibration** ([`reports/calibration.md`](../reports/calibration.md))

| Dimension | Cohen's κ | Weighted κ | Spearman ρ | Exact agree | Within ±1 |
|---|---:|---:|---:|---:|---:|
| faithfulness | 0.287 | **0.886** | 0.616 | 73% | 98% |
| completeness | 0.266 | **0.820** | 0.837 | 42% | 96% |

| Pass threshold *t* | Precision | Recall | F1 | κ (pass/fail) |
|---:|---:|---:|---:|---:|
| 2 | 0.72 | 1.00 | 0.84 | 0.711 |
| 3 | 0.82 | 1.00 | 0.90 | 0.830 |
| **4** ⭐ | **0.90** | **1.00** | **0.95** | **0.913** |
| 5 | 0.94 | 0.83 | 0.88 | 0.818 |

Low *unweighted* κ next to high *weighted* κ is the classic signature of a judge that is "off by one" a lot but rarely badly wrong — worth knowing before you trust exact score equality anywhere. The report also lists the largest disagreements (e.g. a hallucinated summary the judge rated complete), which is the to-do list for the next rubric iteration.

## Quickstart

Requires Python 3.11+.

```bash
git clone https://github.com/piyusht007/llm-eval-harness.git
cd llm-eval-harness
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1. Evaluate the production prompt (from eval.toml) offline with the mock provider
python -m evalharness run --out reports/results_v2.json --report reports/results_v2.md

# 2. Evaluate another prompt version
python -m evalharness run --prompt prompts/summarize_v1.md --out reports/results_v1.json --report reports/results_v1.md

# 3. Calibrate the judge against human labels (exit 1 with --check if κ is below the configured minimum)
python -m evalharness calibrate --report reports/calibration.md --check

# 4. Gate: exit 0 = ship it, exit 1 = regression
python -m evalharness gate --baseline reports/results_v1.json --candidate reports/results_v2.json --out-md gate.md
echo $?

# 5. Tests
pytest
```

A second run is served entirely from `.eval_cache/` (`cache 96 hits / 0 misses`).

CLI reference: `python -m evalharness {run,calibrate,gate,prompt-path} --help`. Useful flags: `--provider`, `--judge-provider`, `--limit`, `--workers`, `--no-cache`, `--summary-md $GITHUB_STEP_SUMMARY`.

## Using a real model (OpenAI / Azure OpenAI)

```bash
pip install -e ".[dev,openai]"
cp .env.example .env    # fill in ONE provider; .env is git-ignored and auto-loaded
```

```bash
# OpenAI
python -m evalharness run --provider openai --workers 8 --out reports/results_v2_openai.json

# Azure OpenAI (uses deployment names); judge on a different, stronger deployment
python -m evalharness run --provider azure --workers 8 --out reports/results_v2_azure.json
```

| Variable | Purpose |
|---|---|
| `EVAL_PROVIDER` | `mock` (default) \| `openai` \| `azure` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`, `AZURE_OPENAI_DEPLOYMENT` | Azure OpenAI |
| `EVAL_JUDGE_MODEL` / `AZURE_OPENAI_JUDGE_DEPLOYMENT` | Separate judge model (recommended: different from the model under test) |
| `EVAL_CACHE_DIR` | Cache location (default `.eval_cache`) |

Calls use `temperature` from the prompt's front-matter (0 by default), JSON mode for the judge, and exponential-backoff retries. Because every response is cached by `sha256(provider, model, system, user, temperature, json_mode)`, you can **commit a cache produced by a real model** and CI will replay it for free; only prompts that actually changed hit the API.

> When you change the mock's code, clear `.eval_cache/` — the cache key covers the prompt and model name, not the simulator's implementation.

## The PR gate in GitHub Actions

[`.github/workflows/prompt-eval-gate.yml`](../.github/workflows/prompt-eval-gate.yml) runs on every pull request that touches `prompts/**`, `data/golden.jsonl`, `eval.toml` or `evalharness/**`:

1. Install, run `pytest` (metrics, calibration math, gate logic).
2. Restore `.eval_cache` via `actions/cache`.
3. **Resolve the baseline**: read `eval.toml` *from the base commit* to find the production prompt path, and `git show` that prompt into `.ci/baseline_prompt.md`. This works whether the PR edits the prompt in place or repoints `eval.toml` to a new version.
4. Run baseline and candidate on the PR's golden set.
5. `calibrate --check` and `gate`, capturing exit codes.
6. Append the gate verdict, the candidate run report and the calibration report to the **job summary**.
7. Create or update a single **sticky PR comment** (found via the `<!-- llm-eval-gate -->` marker) using `actions/github-script`. Skipped for forked PRs (read-only token) — the job summary still has everything.
8. Upload `.ci/` as an artifact and fail the job if the gate or calibration failed.

Make the `eval-gate` check **required** in branch protection and prompt regressions cannot merge.

By default CI uses the mock provider, so it costs nothing. To gate on a real model, set the repository variable `EVAL_PROVIDER=openai` (or `azure`) and the corresponding secrets/variables listed in the workflow's `env:` block.

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs ruff, the tests, an offline evaluation, calibration and both gate examples on Python 3.11–3.13 (Ubuntu) and 3.12 (Windows) for every push and PR.

## How to add a golden case

Append one JSON object per line to `data/golden.jsonl` (or extend [`scripts/generate_golden.py`](../scripts/generate_golden.py) and regenerate):

```json
{
  "id": "case-049",
  "scenario": "refund",
  "transcript": "Agent: Thanks for contacting Lumen Goods support...\nCustomer: Hi, I returned order ORD-12345...\nAgent: I've issued a refund of $42.00...",
  "required_facts": ["ORD-12345", "$42.00", "refund|refunded"],
  "expected": {"issue_category": "refund", "resolution_status": "resolved", "customer_sentiment": "neutral"},
  "labeled_summary": {"text": "Customer returned ORD-12345; agent refunded $42.00.", "quality": "good"},
  "human_labels": {"faithfulness": 5, "completeness": 4, "pass": true, "annotator": "your_name"}
}
```

Guidelines:

- **`required_facts`** are case-insensitive substrings; `"a|b"` accepts either alternative. Keep them atomic (one fact each) so coverage is meaningful.
- **`labeled_summary` + `human_labels`** are optional per case but power calibration. Label against the rubric in [`prompts/judge_rubric.md`](../prompts/judge_rubric.md); `pass` = faithfulness ≥ 4, completeness ≥ 4 and no contact details. Deliberately include *bad* summaries (hallucinated, vague, PII) — a judge can only be calibrated on the full range.
- Use only synthetic data: `@example.com` e-mails, `555-01xx` phone numbers, fictional names.
- Adding cases changes the golden set hash; the gate warns if baseline and candidate were scored on different sets (CI always scores both on the PR head, so this only matters for hand-run comparisons).

## How to add / change a prompt

Prompts are Markdown files with front-matter, a `## System` section and a `## User` template using `{{placeholders}}`:

```markdown
---
id: support-summary
version: v4
temperature: 0
changelog: Cover follow-up requests, not just the opening issue.
---
## System
...instructions...
Make sure the summary covers every request the customer made, including follow-ups.

## User
Conversation:
{{transcript}}
```

1. Copy `prompts/summarize_v2.md` to `prompts/summarize_v4.md` and edit it.
2. Evaluate locally: `python -m evalharness run --prompt prompts/summarize_v4.md --out reports/results_v4.json --report reports/results_v4.md`.
3. Compare: `python -m evalharness gate --baseline reports/results_v2.json --candidate reports/results_v4.json`.
4. Promote it by pointing `[task].prompt` in `eval.toml` at the new file and open a PR — the workflow evaluates the base branch's prompt vs. yours and comments the diff.

*Exercise:* the mock understands "every request"; a v4 with the line above should lift `overall_pass_rate` from 79% toward 100% and pass the gate.

## Design decisions

| Decision | Rationale |
|---|---|
| **Deterministic metrics first, judge second** | Regex/schema/fact checks are exact, free and explainable; the judge covers what they can't (faithfulness, nuance). The v2 follow-up-request example shows each catches failures the other misses. |
| **Calibrate the judge, and gate on calibration** | An uncalibrated judge is just a second unvalidated prompt. Reporting κ, Spearman and confusion matrices — and failing CI if agreement drops — makes judge drift visible. |
| **Quadratic-weighted κ as the gated agreement metric** | Rubric scores are ordinal; plain κ treats 4-vs-5 as badly as 1-vs-5. Plain κ and exact agreement are still reported. |
| **Threshold chosen from data, not vibes** | The pass threshold is selected by maximizing pass/fail κ against human labels (ties → higher F1 → stricter threshold) and recorded in `eval.toml`. |
| **Judge fails closed** | Unparseable judge output becomes score 1 + policy violation, so a broken judge can never wave a regression through. |
| **Tolerances + absolute floors/ceilings per metric** | Tolerances absorb run-to-run noise from real models; floors/ceilings (e.g. PII leak rate = 0) enforce non-negotiables even if the baseline was already bad. |
| **Baseline computed in CI from the base commit** | No stale "baseline.json" to forget to update; the comparison always reflects what's actually on the target branch. |
| **Mock provider that reacts to instructions** | CI must be free, fast and reproducible, yet prompt edits must move the metrics. The mock is a transparent rule-based simulator ([`mock_model.py`](../evalharness/mock_model.py)) — not a claim about real model quality. |
| **Content-addressed response cache** | Same prompt + same input + same model ⇒ same cached answer, so re-runs and CI replays cost nothing and are reproducible even with real models. |
| **Zero-dependency core** | `tomllib` + stdlib only; stats implemented directly (and unit-tested against textbook / SciPy values). Easy to vendor into any repo. |
| **Case-level diff in the PR comment** | Aggregate deltas say *that* something regressed; "38 cases newly failing, missing `$221.00`, `refund`" says *what* to fix. |

### About the data and labels

Everything in `data/golden.jsonl` is generated by [`scripts/generate_golden.py`](../scripts/generate_golden.py) (seeded, reproducible). The "human" labels come from **simulated annotators** following the rubric, with deliberate ±1 noise on ~1 in 8 labels so that calibration numbers are realistic rather than perfect. For a real deployment, replace them with labels from your own annotators (ideally ≥ 2 per item, reporting inter-annotator κ as the ceiling the judge can reach).
