# llm-eval-harness

**A test suite for LLM prompts. It scores every prompt change against a fixed set of examples, uses a second LLM as a judge (checked against human labels first), and blocks the pull request if quality drops.**

[![CI](https://github.com/piyusht007/llm-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/piyusht007/llm-eval-harness/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

> **All data here is synthetic.** The 48 support chats are about a made-up online shop ("Lumen Goods"), with `@example.com` emails and `555-01xx` phone numbers. Everything runs offline with a built-in mock model, so you need **no API key** to try it.

---

## What is this?

Teams change prompts all the time: "make it shorter", "add a rule about privacy", "try the new model". Each change *looks* fine on the two examples someone checked by hand. Then, a week later, summaries start leaking phone numbers or dropping order IDs.

This project treats **prompts like code**. A prompt change gets the same safety net a code change gets: tests, a review report and a red ❌ in CI when it makes things worse.

| The problem | What this harness does |
|---|---|
| "It looked fine on my two examples" | Runs every prompt on the same **48 golden examples** and reports pass rates |
| Hard to say *why* a summary is bad | Six **plain checks** (facts kept, length, personal data, JSON format, category, judge score) per example |
| "Use an LLM to grade it" — but can you trust the grader? | The **judge is calibrated**: its scores are compared with human labels and must agree (Cohen's κ ≥ 0.60) |
| Regressions slip into `main` | A **GitHub Actions gate** compares the PR's prompt with `main`'s and fails the check on any regression |
| Real API calls are slow and cost money | Every response is **cached**; the default **mock model** runs offline and is fully deterministic |

The example task is **summarizing customer-support chats into JSON** (summary, category, resolution, sentiment), but the harness itself is generic.

## The big picture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/big-picture-dark.svg">
  <img src="docs/diagrams/big-picture.svg" alt="Dataset of 48 golden chats flows into the runner, which calls the model under test (mock, OpenAI or Azure OpenAI) with a versioned prompt; scorers and an LLM judge grade each answer; results become a report and a CI gate verdict" width="100%">
</picture>

- **Python 3.11+** — the whole harness is plain Python with **zero runtime dependencies** (the `openai` package is optional).
- **Model under test** — a deterministic **mock** (default, offline), **OpenAI** or **Azure OpenAI**, chosen with one setting.
- **Judge model** — a second LLM that grades *faithfulness* and *completeness* from 1 to 5 using a written rubric ([`prompts/judge_rubric.md`](prompts/judge_rubric.md)). Ideally a different, stronger model than the one being tested.
- **Scorers** — simple, explainable code checks in [`evalharness/metrics.py`](evalharness/metrics.py).
- **Response cache** — keyed by provider, model, prompt and settings, so re-runs are free.
- **GitHub Actions** — runs the gate on every pull request that touches `prompts/` and posts the result as a PR comment.

## How it works

1. **Golden set** — [`data/golden.jsonl`](data/golden.jsonl) holds 48 support chats. Each one lists the facts a good summary *must* keep (order ID, refund amount, …) and a human's 1–5 ratings.
2. **Run** — the runner sends every chat through the prompt under test, in parallel, using the configured model.
3. **Score** — each answer gets the six checks. An example **passes** only if *all* of them pass.
4. **Report** — pass rates per check, the overall pass rate, and the failing examples, as Markdown and JSON in [`reports/`](reports).
5. **Gate** — the candidate's results are compared with the baseline's. Any metric that drops beyond its tolerance, or any example that newly fails, means **exit 1** (a red CI check).

### A worked example

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/worked-example-dark.svg">
  <img src="docs/diagrams/worked-example.svg" alt="One support chat (case-007) scored by each check for prompt v1 and v2: v1 leaks a phone number and drops the order ID; v2 keeps the identifiers and redacts personal data but misses the follow-up request about a delivery address" width="100%">
</picture>

Note the bottom line: the judge gave v2 a good score, yet the **fact check** caught that it missed the customer's second request. That is why the harness never relies on the judge alone.

## Comparing prompt versions

Three versions of the same prompt, all scored on the same 48 chats (mock model, from the committed [`reports/`](reports)):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/prompt-versions-dark.svg">
  <img src="docs/diagrams/prompt-versions.svg" alt="Bar chart of overall pass rate: v1 12.5%, v2 79.2%, v3-terse 0%, with per-check breakdown" width="100%">
</picture>

| Prompt | What changed | Facts kept | Personal-data leaks | Valid JSON | Overall pass |
|---|---|---:|---:|---:|---:|
| [`v1`](prompts/summarize_v1.md) | basic instructions | 52.8% | 54.2% | 91.7% | **12.5%** |
| [`v2`](prompts/summarize_v2.md) (production) | keep identifiers, redact personal data, JSON only | 94.8% | 0% | 100% | **79.2%** |
| [`v3-terse`](prompts/experiments/summarize_v3_terse.md) | "at most 10 words" to save tokens | 36.3% | 0% | 100% | **0%** |

`v3-terse` is a realistic "cost optimization" that quietly wrecks quality. It is exactly what the gate is for.

## The pull-request gate

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/pr-gate-dark.svg">
  <img src="docs/diagrams/pr-gate.svg" alt="A pull request changes a prompt; GitHub Actions evaluates the baseline prompt from main and the candidate prompt from the PR, compares them, then posts a sticky PR comment and passes or fails the check" width="100%">
</picture>

[`.github/workflows/prompt-eval-gate.yml`](.github/workflows/prompt-eval-gate.yml) runs on every pull request that changes `prompts/**`, `eval.toml`, `data/golden.jsonl` or `evalharness/**`:

- **v1 → v2:** ✅ passes, with 32 examples newly passing ([`reports/gate_v1_to_v2.md`](reports/gate_v1_to_v2.md)).
- **v2 → v3-terse:** ❌ blocked, with 38 examples newly failing ([`reports/gate_v2_to_v3_terse.md`](reports/gate_v2_to_v3_terse.md)).

Tolerances live in [`eval.toml`](eval.toml), so a team can decide how much wobble is acceptable for each metric.

## Can we trust the judge?

An LLM judge is only useful if it agrees with people. The harness checks this with **calibration**: it compares the judge's scores with human labels on the same examples.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/calibration-dark.svg">
  <img src="docs/diagrams/calibration.svg" alt="Judge versus human agreement: weighted kappa 0.886 for faithfulness and 0.820 for completeness, above the 0.60 minimum; pass-mark sweep shows threshold 4 gives the best agreement at 0.913" width="100%">
</picture>

- **Agreement (weighted κ):** faithfulness **0.886**, completeness **0.820**. The minimum is 0.60; `calibrate --check` fails CI below that.
- **Pass mark:** trying every threshold shows that "score ≥ 4 passes" matches the humans best (κ 0.913), so that is the setting in `eval.toml`.

Full numbers: [`reports/calibration.md`](reports/calibration.md).

## Quickstart

Requires Python 3.11+. No API key needed.

```bash
git clone https://github.com/piyusht007/llm-eval-harness.git
cd llm-eval-harness
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Score the production prompt (mock model, offline)
python -m evalharness run --report reports/results_v2.md

# Check the judge against human labels
python -m evalharness calibrate --check

# Compare two prompt versions: exit 0 = ship it, exit 1 = regression
python -m evalharness gate --baseline reports/results_v1.json --candidate reports/results_v2.json
python -m evalharness gate --baseline reports/results_v2.json --candidate reports/results_v3_terse.json

pytest
```

## With a real model (OpenAI or Azure OpenAI)

```bash
pip install -e ".[dev,openai]"
cp .env.example .env      # fill in ONE provider; .env is git-ignored
python -m evalharness run --provider openai --workers 8
python -m evalharness run --provider azure  --workers 8
```

Set `EVAL_JUDGE_MODEL` (or `AZURE_OPENAI_JUDGE_DEPLOYMENT`) to grade with a different model from the one under test. All settings are listed in [`.env.example`](.env.example) and the [guide](docs/guide.md#using-a-real-model-openai--azure-openai).

## Want more detail?

[`docs/guide.md`](docs/guide.md) is the full reference: architecture, every metric and how it is computed, the CI gate step by step, how to add a golden example or a new prompt, and the design decisions.

## Testing

| What | How |
|---|---|
| Unit and end-to-end tests | `pytest` — **55 tests**, under 2 seconds, fully offline |
| Lint and format | `ruff check .` and `ruff format --check .` |
| CI | [`ci.yml`](.github/workflows/ci.yml): Python 3.11–3.13 on Ubuntu plus 3.12 on Windows; also runs a full offline evaluation, calibration, both gate examples and a "diagrams are up to date" check |

The tests cover fact matching, personal-data detection (without false alarms on order IDs or amounts), JSON validation, Cohen's κ and Spearman against textbook values, gate tolerances, the response cache, fail-closed judge parsing and CLI exit codes.

## Project layout

```
llm-eval-harness/
├── .github/workflows/      # ci.yml (tests + lint) and prompt-eval-gate.yml (PR gate)
├── data/golden.jsonl       # 48 synthetic chats with required facts + human labels
├── docs/                   # guide.md and diagrams/ (SVGs + their generator)
├── evalharness/            # runner, providers, metrics, judge, calibration, gate, CLI
├── prompts/                # v1, v2 (production), judge rubric, experiments/v3-terse
├── reports/                # committed sample results, calibration and gate reports
├── scripts/generate_golden.py
├── tests/
└── eval.toml               # which prompt, metric limits, judge pass mark, gate tolerances
```

## Roadmap

- [ ] Confidence intervals on pass rates, so noisy real-model runs don't trip the gate
- [ ] Several judge samples per answer, with a majority vote
- [ ] Side-by-side ("which is better?") judging
- [ ] Per-scenario gates, so a regression can't hide inside an average
- [ ] Cost and latency budgets per run
- [ ] More task types: classification, extraction, RAG answer grading

## License

[MIT](LICENSE) © 2026 Piyush Tiwari. All data in this repository is synthetic.