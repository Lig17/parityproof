# ParityBench and data provenance

## Dataset

500 synthetic cases: 100 development, 400 evaluation. Each has a chart, a value domain, accessible text, a task, gold constraints and a label.

| Split | Answerable | Ambiguous | Contradictory |
|---|---|---|---|
| Development | 34 | 33 | 33 |
| Evaluation | 134 | 133 | 133 |

- Generated from seed 20261223 by `benchmark/generator/generate.py`. `--check` confirms the saved file is reproduced byte for byte.
- Charts have 3 to 6 categories, with ties, negative temperatures, decimals and several numerical ranges.
- 60 answerable cases are reserved for answers that need several statements combined, because random drafts rarely produce them.
- In the evaluation split, about a quarter of statements use paraphrases that never appear in development.

## Ground truth

`benchmark/ground_truth/enumerator.py` enumerates every dataset in the domain (up to 200,000) with NumPy. It does not import the application or Z3. It also gives the true minimum L1 distance.

## Metrics

- Abstentions count as misses in recall and macro-F1.
- False assurance rate is the share of ambiguous or contradictory cases labelled answerable.
- Counterexamples are validated against the *gold* constraints, not the parsed ones.
- Repairs are judged by re-parsing the proposed text and enumerating.
- Latency is measured in one process without HTTP. Many abstentions finish without calling the solver, so solver-only latency is reported separately.

## Baselines

1. Alt-text presence. 2. Keyword coverage. 3. LLM-only review. 4. LLM-only question answering with abstention. 5. Parser-only ablation, with the same parser and truth check as the full system. 6. Full system. An extra row runs the solver on gold constraints to separate solver errors from parser gaps.

Baselines 3 and 4 were **not evaluated**: no API key was available. Run `scripts/run_benchmark.sh --with-llm` with credentials to add them. This makes two model calls per case, 800 in total.

## What the scores do not show

The generator, the parser and the paraphrases share one author. Common phrasings were written with the grammar in mind, so development scores of 1.0 only show consistency. The evaluation split was first scored after the parser was fixed, and the parser was not changed afterwards.

## External check: VisText

ParityProof was also run on the VisText test split (Tang, Boggust and Satyanarayan, ACL 2023), which pairs charts with human-written captions.

- 488 of 1,270 captions were used: bar charts whose flattened data table can be recovered exactly from axis labels.
- The offline parser gave no verdict on 487 of 488.
- With a complete table built from the same data, 976 of 976 maximum and minimum questions were determined.
- VisText has no answerability labels, so no accuracy is claimed.

## Real captions

`benchmark/real/` holds a second benchmark built from captions that people wrote.

**Split.** Development used the VisText validation split. The held-out sample is 110 charts from the test split, one caption each, drawn with seed 20261223. 22 test captions seen during earlier diagnosis were excluded, along with their charts. `sample.json` stores the hash of the reader and solver at the moment of drawing.

**Annotation.** Claims were written per sentence from the caption and chart data before any reader was run on the sample. Hedged numbers mean within 10%, and unhedged numbers must agree to the last digit written. The annotations were drafted by the AI assistant that also wrote the reader. **They have not been audited by a person.** The review workflow is described below.

**Labels.** `oracle.py` derives them with integer programming (HiGHS). It imports neither Z3 nor the application, and matches exhaustive enumeration on 360 random small problems. Each chart has four seeded questions: highest, lowest, one comparison and one value.

| Determined | Ambiguous | Contradicted | Excluded as unclear |
|---|---|---|---|
| 98 | 141 | 96 | 105 |

A caption is evidence of what someone wrote, not of what is complete. 24 of the 110 captions contain a statement judged false for the chart data under these rules.

**Scores**, with 95% intervals from resampling captions:

| System | Macro-F1 | Answered | Wrong when answered | False assurance |
|---|---|---|---|---|
| Presence | 0.151 (0.125–0.178) | 100% | 70.7% (63.7–76.9) | 100% |
| Keywords | 0.428 (0.380–0.469) | 100% | 44.2% (36.3–53.4) | 16.9% (12.2–21.8) |
| Strict parser + solver | 0.018 (0–0.053) | 1.2% (0–3.6) | 0 of 4 | 0 of 237 |
| Wider reader, first reading | 0.088 (0–0.168) | 6.0% (1.2–11.4) | 4 of 20 | 0 of 237 |
| Wider reader, all readings | 0.088 (0–0.168) | 6.0% (1.2–11.4) | 4 of 20 | 0 of 237 |
| Annotated claims + solver | 0.916 (0.865–0.953) | 87.2% (80.0–92.6) | 0 of 292 | 0 of 237 |

Zero counts give a degenerate resampling interval of 0 to 0. Do not read that as certainty. A system that rarely answers also has few chances to be wrong.

| Component | Result |
|---|---|
| Claim sentences read by the wider reader | 15 of 206 |
| Of those, matching the annotation | 14 of 15 |
| Conditional verdicts, all on questions labelled determined | 6 of 6 |
| Solver against oracle, captions with no inexpressible claim | 268 of 268 |
| Valid counterexamples | 141 of 141 |
| Repairs from annotated claims | 44 complete, 8 partial, of 52 |
| Median time per caption | 159 ms for all readings, 1.0 s for a repair |

**Error analysis.** All 4 wrong answers came from caption 4618_01. The chart is in thousands of euros and the caption writes "2,000,000,000 euros" in full. The reader took it as chart units and reported a contradiction. It now abstains on such numbers.

**Later reruns are kept separate.** They are not held-out results: the annotator had read these captions, and the first fix came from one of them. `frozen/` holds the original reader and parser. Put back in place, they reproduce the original predictions exactly.

| Wider reader, all readings | Macro-F1 | Answered | Wrong | Claim sentences read | File |
|---|---|---|---|---|---|
| **Held-out score, frozen** | **0.088** (0–0.168) | 20 of 335 | 4 | 15 of 206 | `results.json` |
| After the number-scale fix (0.2.0) | 0.090 (0–0.170) | 16 of 335 | 0 | 14 of 206 | `results_after_fix.json` |
| After more development-split work (0.2.1) | 0.109 (0.022–0.189) | 20 of 335 | 0 | 16 of 206 | `results_0.2.1.json` |

The 0.2.1 wordings came from the validation split only. The gain is small: offline rules do not solve free-form reading. Using one reading or all readings still gives identical scores.

In 0.2.1, all 10 counterexamples behind the reader's Ambiguous verdicts satisfy the annotated claims. The oracle also confirmed that all 44 complete repairs settle every question.

**Why sentences are not read.** Approximate counts from the development split, found with regular expressions (`failure_modes.json`), for 932 unread sentences of 1,018:

| Category | Sentences |
|---|---|
| Superlative or rank in unsupported wording | 299 |
| Trend over a loosely described period | 180 |
| Other sentence with a number | 115 |
| Pronoun or back-reference | 111 |
| Derived measure such as a ratio, average or change | 105 |
| No recognisable claim, opinion or fragment | 69 |
| Comparison | 53 |

The same sentences by feature. One sentence can have several:

| Feature | Sentences |
|---|---|
| Approximate quantities | 205 |
| Units or scale words | 203 |
| Implicit comparisons ("the rest", "followed by") | 138 |
| Percentages | 96 |
| Numbers written as words | 78 |
| Ties ("same", "equal") | 32 |
| Multi-series wording | 16 |
| None of these | 422 |

Unsupported statements need judgement, so they are not counted by pattern. In the held-out sample, 49 of 206 claim sentences contain a claim outside the constraint language.

A language model has been run on 10 of these captions. See "Held-out run with a live model" below.

### Live pilot (development captions)

Ten hand-picked captions from the validation split, 25 scorable questions, run on 23 December 2026 with a local qwen3.5 4B model at no cost. The claims were AI-drafted before any model call. The captions cover approximate quantities, percentages, ties, implicit comparisons, units, ratios, a multi-series chart, numbers written in full, zeros and a false count.

**This is not a benchmark score.** The prompts and checks were improved by looking at these same ten captions, so later runs are tuned to them. Every run is kept.

| All readings + solver | Answered | Correct | Wrong | Macro-F1 | Sentences matching the annotation |
|---|---|---|---|---|---|
| Run 1, before any fix | 12 | 4 | 8 | 0.167 | 6 |
| Run 2 | 4 | 4 | 0 | 0.333 | 7 |
| Run 3 | 12 | 9 | 3 | 0.562 | 10 |
| Final: run 3 answers with one more check | 8 | 8 | 0 | 0.550 | 10 |

| Final state | Coverage | Wrong when answered | Macro-F1 | False assurance | Typical seconds per caption |
|---|---|---|---|---|---|
| Offline reader | 0% | | 0 | 0 | under 1 |
| Model answering alone | 100% | 16 of 25 | 0.307 | 0 | 20 |
| One reading + solver | 32% | 8 of 8 | 0 | 0 | 82 |
| First of several readings + solver | 48% | 4 of 12 | 0.439 | 0 | (same call) |
| All readings + solver | 32% | 0 of 8 | 0.550 | 0 | 114 |

How to read this:

- The 8 correct answers come from **two captions**. The other eight captions got no correct answer.
- No system gave false assurance, including the weakest. That says little with this few questions.
- Using all readings avoided 4 wrong answers that the first reading alone gave. All 4 come from one caption, where code added a second meaning ("the lowest were A and B" as a group, not only a tie). This is a first sign of a benefit, not evidence of one in general.
- The one-reading system is a separate, stricter design. It needs category names spelled exactly, so "USA" is refused. Its score does not isolate the effect of having one reading. The "first of several" row does.
- In runs 1 and 2 the one-reading system used the same saved replies because of a cache fault, since fixed. In run 1 the model alone got questions as codes, not in words, and scored 0 of 25.

| Verification | Result |
|---|---|
| Counterexamples that satisfy the annotated claims | 6 of 6 (run 3: 7 of 10, before the last check) |
| Repairs confirmed by the separate oracle | 1 of 1 that could be checked. A second could not, because its caption has claims the method cannot express. |

**What the model gets wrong.** Reversing a limit ("none has less than"), leaving out part of a sentence, keeping 0.8 as 0.8 on a percentage chart, and treating a named group as a tie. Code now corrects or rejects these. On a caption that was not scored, it also took "Sport memorabilia" to mean "Sporting goods". Release 1.0.0 rejects phrases like that, and the scores above did not change (`release` file). Other wrong but plausible matches may still get through, which is why a person must confirm readings in the product. The pilot skips that step.

**Chart images.** Three development charts:

| Chart | Names matched | Names invented | Values within 2% of the largest |
|---|---|---|---|
| 8780 | 14 of 14 | 0 | 14 |
| 3380 | 12 of 12 | 0 | 8 |
| 2872 | 10 of 16 | 9 | 2 |

Files: `pilot_ollama-qwen3.5-4b-text-{run1,run2,run3,final,release}.json` and `pilot_images_ollama-qwen3.5-4b.json`.

### Held-out run with a live model

**Provisional and small.** Run on 23 December 2026 with the local qwen3.5 4B model, at no cost. The reader was frozen first, and `llm_freeze.json` holds its hashes. Labels are AI-drafted and unreviewed. Readings were accepted without a person confirming them, which the product never allows.

**Why ten captions.** The plan was all 110, in blocks of ten in the order they were drawn at random. The system stopped the run in the second block because the computer was out of memory. Only the finished block is scored. Nobody had looked at any score when it stopped.

Ten of those captions, 27 scored questions, were also read live by a free 4B model on a laptop. Everything below uses the same ten:

| System | Answered | Correct | Wrong | False assurance |
|---|---|---|---|---|
| Keyword coverage | 27 | 15 | 12 | 1 |
| Model answering alone | 27 | 12 | 15 | 4 |
| Model, one strict reading + solver | 4 | 0 | 4 | 0 |
| **Model, up to four readings + solver** | **13** | **11** | **2** | **0** |
| Annotated claims + solver | 20 | 20 | 0 | 0 |

| | Macro-F1 (95% interval) | Coverage | Selective risk | Median time per caption |
|---|---|---|---|---|
| Model alone | 0.420 (0.147–0.618) | 100% | 55.6% | 20 s |
| One strict reading + solver | 0 | 14.8% | 100% | 81 s |
| First of several + solver | 0.549 (0.121–0.843) | 48.1% | 15.4% | (same call) |
| All readings + solver | 0.549 (0.121–0.843) | 48.1% | 15.4% | 83 s |

How to read this:

- **It cannot rank the systems.** The intervals overlap widely, and the 11 correct answers come from four captions.
- The solver systems made fewer wrong statements because they answered fewer questions. Model alone and all readings gave about the same number of correct answers, 12 and 11.
- **Several readings gave no benefit over the first one** here, as with the offline reader.
- Both wrong answers come from caption 3131_01, which calls two categories equally popular. The model read that as exactly equal, which is false for the data. The annotation marks the sentence as not expressible. It was not changed after the fact.
- All 8 counterexamples satisfy the annotated claims. The oracle could check 1 of 3 repairs, and it was valid.
- Times were measured while other work ran on the same computer, so they are rough.

Files: `results_llm.json` and `predictions_llm.csv`. To continue with the other 100 captions (about 170 seconds each here), run this with the model server on. Saved answers in the ignored `pilot/` folder are reused:

```bash
.venv/bin/python benchmark/real/run.py --with-llm --budget-usd 0
```

`run.py --estimate` gives planning figures for hosted models, about $11 for claude-opus-5-6. These rest on assumed token counts. Do not change the reader after seeing held-out results.

**All systems at a glance.** Tables: [figures/tables.md](figures/tables.md).

![Score and outcome of each system on 110 real captions](figures/real-captions.png)

![Score and outcome of each system on the ten captions read by a live model](figures/live-model.png)

### Human review (ready, not done)

1. `review.py build --images images.zip` writes a local page with each original chart, its data, the caption, four questions and the drafted claims.
2. Both reviewers label the same 30 random captions. The other 80 are split 40 and 40. Each person answers before the draft is shown, and those first answers are kept.
3. `review.py merge` reports agreement and Cohen's kappa. It lists every question where the reviewers differ, where a reviewer differs from the draft, or where a drafted reading was rejected.
4. The reviewers settle those together on a second page and give a reason for each. Neither the draft nor a majority can settle one.
5. `run.py --reviewed` scores only captions with finished labels.

The images and page stay in an ignored folder because VisText is GPL-3.0. Only 30 captions are seen by both people, so agreement will be measured on 120 questions.

## Other datasets considered

- **ChartQA** (GPL-3.0) has questions and tables but no captions, so there is no accessible text to test.
- **ChartCheck** has claims about chart images. Its repository page shows no licence, and exact data tables were not confirmed. It was not used.

## Licences

| Item | Licence | In this repository |
|---|---|---|
| ParityBench | MIT, generated here | Yes |
| VisText | GPL-3.0 | No. Downloaded by script. Caption text is never saved. The repository holds caption IDs, our annotations by category position, and scores. |
| ChartQA | GPL-3.0 | Not used |
| ChartCheck | None stated on its repository page | Not used |
| Z3, React, FastAPI, Pydantic, Tailwind CSS | MIT | Dependency |
| Apache ECharts | Apache-2.0 | Dependency |
| NumPy, pandas, SciPy | BSD-3-Clause | Dependency |

Example scenarios use invented data.
