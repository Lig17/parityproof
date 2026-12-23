# Test and audit report

Final release 1.0.0, checked 23 December 2026 on Linux. Requirement-by-requirement status is in [RELEASE_READINESS.md](RELEASE_READINESS.md).

## Tests

| Suite | 0.1.0 | 0.2.0 | 0.2.1 | 0.3.0 | 1.0.0 |
|---|---|---|---|---|---|
| Backend (pytest), Python 3.12 | 164 passed | 233 passed | 263 passed | 307 passed | 330 passed |
| Backend, Python 3.11 | 164 passed | 233 passed | 263 passed | 307 passed | 330 passed |
| Frontend components (Vitest) | 11 passed | 14 passed | 14 passed | 15 passed | 15 passed |
| Browser workflows (Playwright, Chrome) | 12 passed | 17 passed | 17 passed | 17 passed | 17 passed |
| ParityBench rerun | | Same as 0.1.0 apart from timing | Same, apart from timing and version | Same, apart from timing and version | Same, apart from timing and version |
| Real-caption score from the archived reader | | Identical predictions | Identical predictions | Identical predictions | Identical predictions |
| Docker image | Healthy | Healthy, record verified | Healthy, all demo steps passed against it, spending total survived a restart | Healthy, all demo steps passed against it | Healthy, all demo steps passed against it |

1.0.0 has 362 tests in all: 23 new ones, and all 339 from 0.3.0. Two browser tests were adjusted because new help text contains the words "Load a file".

0.3.0 added 45 tests and kept all 294 from 0.2.1. One was changed: its stand-in for the model now checks the general output format, so that a later check is still exercised. The browser suite failed once on one accessibility test, then passed every later run, including 12 repeats. The cause was not found.

In 0.2.1, all 264 tests from 0.2.0 still passed and 30 were added. Two were changed. The model adapter test now builds the client normally and uses a matching schema, because replies are now checked against the schema. The browser axe and phone-width test covers two more pages.

Correctness checks worth noting:

- The Z3 encoder and the Python evaluator agree for every constraint type on all 64 points of a 4×4×4 grid.
- On 150 random problems, status, minimum distance and tie-break match brute force.
- The real-caption oracle matches exhaustive enumeration on 360 random problems.
- Verdicts for each interpretation match brute force on a small domain.
- A corrupted solver result is caught by the verifier and is never reported.
- Solver timeouts give Unverified, or an explicit "minimum not established".

## Accessibility

What was tested, all in Chrome on Linux:

- axe rules for WCAG 2.0 to 2.2 A and AA, plus best practices: no violations on six pages, or in the results, repair, editing and interpretation states.
- Keyboard only: skip link, running a check, comparing interpretations, and opening the editor for a reading. Focus moves to the new results heading.
- The accessibility tree that Chrome exposes for a result. It holds the verdict, the full argument as a list, chart values in image names, and the comparison table. See [accessibility-tree.txt](accessibility-tree.txt).
- Layout at 360 px without sideways scrolling.

- Orca 46.1 with Chrome, driven by a script in a private session with speech captured as text. 22 of 24 steps were heard as expected. The two misses are the same step, the very first Tab after a page opens. A bare page without this project's code is silent there too, so the app is not the cause. See [SCREEN_READER_TEST.md](SCREEN_READER_TEST.md).

**Not tested:** other screen readers, or how the app feels to use by ear. **No disabled people took part.**

## Security

- `npm audit`: no known vulnerabilities.
- `pip-audit`: one advisory, CVE-2026-137940 in Pillow 13.0.0 (moderate). No fixed release was available. It needs `ImageMath` on a crafted TIFF. ParityProof does not use `ImageMath` and accepts only PNG, JPEG and WebP. The advisory names 13.1.0 as the fix, but on 23 December 2026 neither PyPI nor the project's release page offered it. See [SECURITY.md](SECURITY.md).
- Hostile uploads are refused before any model call: oversized dimensions, TIFF, BMP, GIF, PDF, ZIP, SVG with external entities, and truncated PNG. Trailing bytes are stripped.
- No secrets, `eval`, `exec` or generated code in the source.

## Problems found and fixed

| Problem | Fix |
|---|---|
| Mixed trends and plateaus could not be repaired by any single sentence | Added a search for joint sets |
| Tie-breaking on 20 or more categories used the whole time budget | Given its own cap |
| Repair requests had no overall time limit | Added one |
| The audit page scrolled sideways on phones | Fixed grid sizing |
| Some button names could be read without a space | Fixed markup |
| Numbers written in full on a chart with scaled units were read as chart units. Found in the held-out run; caused all 4 wrong answers. | The reader abstains on them |
| The spending cap restarted with every web request | One shared total per server, optionally kept in a file |
| Timeouts, server errors and hidden SDK retries could be billed without being counted | Hidden retries are off, and such calls stay charged at their worst case |
| Two parallel calls could both pass the spending check | The cost is held under a lock before sending |
| The 800-call ParityBench model run did not require a cap | It now refuses to start without one |
| Docker ignored a spending cap set in `.env` | The settings are passed through, with the total kept in a volume |
| Correct model output was rejected when a caption wrote numbers in full or said "no" for zero | Both conversions are now accepted and noted |
| An initial inside a name, as in "Lyndon B. Johnson", split the sentence | Fixed |
| Correct model output was rejected when one category was named as leading | Converted to the equivalent constraint |
| The model could reverse a limit, or leave out a named category | Both are now rejected |
| Changing the local model's output limits still returned old cached answers | The cache now sees those limits |
| Moving by headings in a screen reader skipped the verdict | The verdict is part of the heading |
| The repair result was announced without saying what it was | The announcement starts with "Suggested repair" |
| The audit and interpretation results could be shown together and disagree | One is shown at a time |
| PRIOR_ART.md said ChartVoice could not be found | Corrected |
| Pinned NumPy could not install on Python 3.11 | Pinned per Python version |

| A phrase could be matched to the wrong category, as in "Sport memorabilia" read as "Sporting goods" | Rejected when it looks like another category or has no visible link to the chosen one |
| A model reply using some constraint types crashed the reader | Fixed, with a test |
| Values read from an image could be checked before a person had confirmed them, if the API was called directly | Every endpoint now refuses them |
| "Checking…" was spoken twice by Orca | Buttons keep their name while working |
| Internal codes such as `ambiguous_quantity` were shown to users | Replaced with plain words |

## Not verified

- Live calls to Anthropic, Gemini or Groq. Only a local model was run.
- The language-model baselines on ParityBench, and the language model on 100 of the 110 held-out captions.
- Human review of the real-caption labels. The workflow was tested with made-up answers, which were then discarded.
- The GitHub Actions workflow, which has not run on GitHub.
- Browsers other than Chrome.

## Originality

All code was written for this project. No code from EvidenceBudget or other earlier projects was opened or reused.
