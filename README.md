# ParityProof

**AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information.**

ParityProof checks whether a chart's accessible text answers the same questions as the chart. It searches for a *different* dataset that fits every accessible statement but changes the answer. If one exists, the text has left something out, and ParityProof shows the two charts side by side.

> "Three community centers received a total of 100 kits. Center C received the fewest."
>
> Which center received the most? The source data say Center A (45, 35, 20). The text also fits 40, 40, 20, where A and B tie. The solver finds that alternative, proves no smaller change works, and suggests adding "Center A exceeds Center B."

![Original and alternative charts side by side](docs/screenshots/02-counterexample.png)

![How ParityProof works](docs/figures/architecture.png)

## Run it

With Docker:

```bash
docker compose up --build        # http://localhost:8000
```

Without Docker (Python 3.11+, Node 24):

```bash
scripts/setup.sh
scripts/serve.sh                 # http://localhost:8000, API docs at /docs
```

No API key is needed. For frontend development, run `npm run dev` in `frontend/` alongside `scripts/serve.sh`.

## What the verdicts mean

| Verdict | Meaning |
|---|---|
| Determined | No allowed dataset fits the text and changes the answer. Depends on correct parsing and on the declared value range. |
| Ambiguous | An independently checked counterexample exists. This proves a gap within the modelled statements. |
| Contradicted | At least one accessible statement is false for the source data. |
| Unverified | Some text was not understood, or the solver ran out of time. No conclusion is drawn. |

**Compare interpretations** handles sentences with more than one meaning. Each reading is checked separately, and a question counts as determined only if every reading agrees and no text was left unread. There is no voting. The list of readings may still miss one that a person would take.

None of these is a WCAG conformance result, and none replaces testing with blind and low-vision people.

## Results on real captions

110 held-out captions written by people (VisText test split), four questions each. The reader was frozen and hashed before these captions were drawn. 335 questions could be scored; 105 were excluded because the caption makes a claim the method cannot express.

| System | Macro-F1 | Answered | Wrong when answered | False assurance |
|---|---|---|---|---|
| Alt-text presence check | 0.151 | 100% | 70.7% | 100% |
| Keyword coverage | 0.428 | 100% | 44.2% | 16.9% |
| Strict offline parser + solver | 0.018 | 1.2% | 0 of 4 | 0% |
| Wider offline reader + solver, one or all readings | 0.088 | 6.0% | 4 of 20 | 0% |
| Hand-annotated claims + solver | 0.916 | 87.2% | 0% | 0% |

- **Reading is the weak point.** The offline reader understood 15 of 206 sentences that make a claim. It answers too few questions to be useful alone on free text, and keyword matching has a higher F1.
- **The solving holds up.** With annotated claims it agreed with a separate integer-programming oracle on 268 of 268 questions, and 141 of 141 counterexamples were valid.
- All 4 wrong answers came from one caption and one bug in number scales. It is now fixed, but the score above is from before the fix. Later reruns are [reported separately](docs/BENCHMARK.md#real-captions).
- Comparing several readings gave the same scores as using only the first one. No benefit has been shown on real captions yet.
- The annotations were drafted by an AI assistant and **have not been audited by a person**.

## Results on synthetic cases

Measured on 400 held-out cases of ParityBench, a synthetic benchmark labelled by exhaustive enumeration. Raw output is in [`benchmark/results`](benchmark/results).

| System | Macro-F1 | False assurance | No verdict |
|---|---|---|---|
| Alt-text presence check | 0.167 | 100% | 0% |
| Keyword coverage | 0.376 | 36.5% | 0% |
| LLM-only review | not evaluated | | |
| LLM-only question answering | not evaluated | | |
| Parser only, no solver | 0.635 | 0% | 37.3% |
| **Full system, offline parser** | **0.769** | **0%** | **37.3%** |
| Solver with perfect parsing | 1.000 | 0% | 0% |

- False assurance means saying "answerable" when the text is ambiguous or false. The full system did so in 0 of 266 cases (95% interval 0% to 1.4%).
- All 78 counterexamples it reported were valid and at the true minimum distance.
- The LLM baselines are implemented but were not run on these 400 cases.

## Results with a live language model

Ten of those captions, 27 scored questions, were also read live by a free 4B model on a laptop. Everything below uses the same ten:

| System | Answered | Correct | Wrong | False assurance |
|---|---|---|---|---|
| Keyword coverage | 27 | 15 | 12 | 1 |
| Model answering alone | 27 | 12 | 15 | 4 |
| Model, one strict reading + solver | 4 | 0 | 4 | 0 |
| **Model, up to four readings + solver** | **13** | **11** | **2** | **0** |
| Annotated claims + solver | 20 | 20 | 0 | 0 |

This is a small, provisional test and cannot rank the systems. The run stopped after ten captions because the computer ran out of memory. Using all readings gave the same scores as using only the first. [Details, and the earlier runs on development captions](docs/BENCHMARK.md#held-out-run-with-a-live-model).

![Outcome of each system on the ten captions](docs/figures/live-model.png)

## Optional language model

```bash
cp .env.example .env
# choose ollama (local, free), gemini, groq or anthropic; the last three need your own key
```

See [Choosing a language model](docs/AI_PROVIDERS.md) for limits, privacy and setup. This enables free-form text parsing and reading values from chart images. The user must consent on each use. Source values are never sent with text, so the model cannot adjust a false description to match the chart. Its output must be confirmed by a person before any verdict is given.

Set `PARITYPROOF_LLM_BUDGET_USD` to cap spending, and `PARITYPROOF_LLM_LEDGER` to a file so the total survives restarts. Docker keeps that file for you. The scripts below share one total, so `--budget-usd` limits all of them together:

```bash
.venv/bin/python scripts/live_check.py --budget-usd 2
.venv/bin/python benchmark/real/pilot.py --budget-usd 2   # ten real development captions
.venv/bin/python benchmark/real/run.py --estimate         # makes no calls
```

## Test and benchmark

```bash
scripts/test.sh                  # backend, frontend and browser tests
scripts/run_benchmark.sh         # reproduces benchmark/results/summary.json
scripts/fetch_vistext.sh && .venv/bin/python benchmark/external_vistext.py
.venv/bin/python benchmark/real/run.py                    # real captions, after fetch_vistext.sh
.venv/bin/python scripts/verify_record.py examples/exports/proof-record.json
```

Local browser tests use an installed Google Chrome.

## Documentation

- [Release notes](CHANGELOG.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Mathematical method](docs/METHODOLOGY.md)
- [Benchmark and data provenance](docs/BENCHMARK.md)
- [Prior art](docs/PRIOR_ART.md)
- [Limitations and future work](docs/LIMITATIONS.md)
- [Security and responsible AI](docs/SECURITY.md)
- [Release readiness](docs/RELEASE_READINESS.md)
- [Choosing a language model](docs/AI_PROVIDERS.md)
- [Accessibility of the app](docs/ACCESSIBILITY.md) and [screen-reader smoke test](docs/SCREEN_READER_TEST.md)
- [Public deployment steps](docs/DEPLOYMENT.md)
- [Test and audit report](docs/AUDIT_REPORT.md)
- [Demo script](docs/DEMO_STORYBOARD.md) and [Devpost text](docs/DEVPOST.md)
- [Example proof and repair exports](examples/exports)

## Contribution

ParityProof is an applied neuro-symbolic framework for counterexample-based task answerability verification and repair of accessible chart representations. It builds on existing work in chart accessibility, chart fact-checking, constraint solving and database query determinacy.

MIT licensed. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
