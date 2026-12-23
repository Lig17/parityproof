# Results tables

Written by `frontend/demo/figures.mjs` from the saved result files. Ranges are 95% bootstrap intervals over captions. For real captions, labels were drafted by AI and have not been reviewed by people, so those results are provisional.

## Real captions, held out

110 captions, 335 scored questions.

| System | Macro-F1 | Answered | Wrong when answered | No verdict | False assurance | Median time per caption |
| --- | --- | --- | --- | --- | --- | --- |
| Alt text is present | 0.151 (0.125 to 0.177) | 100.0% (100.0% to 100.0%) | 237 of 335 | 0.0% | 237 (100.0%) | not timed |
| Keyword coverage | 0.428 (0.380 to 0.469) | 100.0% (100.0% to 100.0%) | 148 of 335 | 0.0% | 40 (16.9%) | not timed |
| Strict offline parser + solver | 0.018 (0.000 to 0.053) | 1.2% (0.0% to 3.6%) | 0 of 4 | 98.8% | 0 (0.0%) | 2 ms |
| Wider offline reader + solver | 0.088 (0.000 to 0.168) | 6.0% (1.2% to 11.4%) | 4 of 20 | 94.0% | 0 (0.0%) | 204.2 ms |
| Annotated claims + solver | 0.916 (0.865 to 0.953) | 87.2% (80.0% to 92.6%) | 0 of 292 | 12.8% | 0 (0.0%) | 3.7 ms |

## Real captions with a live language model, held out

10 of the captions above, 27 scored questions. Every system is scored on the same ones.

| System | Macro-F1 | Answered | Wrong when answered | No verdict | False assurance | Median time per caption |
| --- | --- | --- | --- | --- | --- | --- |
| Alt text is present | 0.167 (0.078 to 0.263) | 100.0% (100.0% to 100.0%) | 18 of 27 | 0.0% | 18 (100.0%) | not timed |
| Keyword coverage | 0.437 (0.236 to 0.561) | 100.0% (100.0% to 100.0%) | 12 of 27 | 0.0% | 1 (5.6%) | not timed |
| Strict offline parser + solver | 0.000 (0.000 to 0.000) | 0.0% (0.0% to 0.0%) | 0 of 0 | 100.0% | 0 (0.0%) | 2.3 ms |
| Wider offline reader + solver | 0.000 (0.000 to 0.000) | 0.0% (0.0% to 0.0%) | 0 of 0 | 100.0% | 0 (0.0%) | 232 ms |
| Language model alone | 0.420 (0.147 to 0.618) | 100.0% (100.0% to 100.0%) | 15 of 27 | 0.0% | 4 (22.2%) | 19.81 s |
| Model, one reading + solver | 0.000 (0.000 to 0.000) | 14.8% (0.0% to 38.1%) | 4 of 4 | 85.2% | 0 (0.0%) | 81.34 s |
| Model, first of several + solver | 0.549 (0.121 to 0.843) | 48.1% (16.1% to 84.6%) | 2 of 13 | 51.9% | 0 (0.0%) | as all readings |
| Model, all readings + solver | 0.549 (0.121 to 0.843) | 48.1% (16.1% to 84.6%) | 2 of 13 | 51.9% | 0 (0.0%) | 82.9 s |
| Annotated claims + solver | 0.788 (0.333 to 0.933) | 74.1% (40.0% to 94.1%) | 0 of 20 | 25.9% | 0 (0.0%) | 2.5 ms |

## Synthetic cases, held out

400 generated cases labelled by exhaustive enumeration.

| System | Macro-F1 | No verdict | False assurance |
| --- | --- | --- | --- |
| Alt-text presence check | 0.167 | 0.0% | 266 of 266 (100.0%) |
| Keyword coverage | 0.376 | 0.0% | 97 of 266 (36.5%) |
| LLM-only accessibility review | not evaluated |  |  |
| LLM-only question answering | not evaluated |  |  |
| Parser-only ablation | 0.635 | 37.3% | 0 of 266 (0.0%) |
| Full ParityProof (offline parser) | 0.769 | 37.3% | 0 of 266 (0.0%) |
| Solver with gold constraints | 1.000 | 0.0% | 0 of 266 (0.0%) |
