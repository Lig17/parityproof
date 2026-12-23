# Release readiness, 1.0.0

Checked 23 December 2026. PASS means tested here and met. FAIL means tested and not met, or known to be missing. UNVERIFIED means not tested, or no evidence.

The software is final. **The hackathon entry is not ready** until the first four rows are settled, and only people can settle them.

## Before submission

| Requirement | Status | What it needs |
|---|---|---|
| Event still open, and both team members eligible as students | UNVERIFIED | Read the official page. Public listings disagree. |
| Team contributions written | **FAIL** | Each person writes their own |
| Narrated demo video | **FAIL** | A person to record the voice. The silent video, script and subtitles are ready. |
| Public source repository | **FAIL** | Permission to publish. Nothing has been committed or pushed. |

## Core product

| Requirement | Status | Evidence |
|---|---|---|
| Full workflow without a key: load, describe, ask, check, repair, recheck, export | PASS | Browser tests and walkthrough against the Docker image |
| Counterexamples checked without Z3 | PASS | Tests; 78 of 78 synthetic and 141 of 141 real |
| Repairs true and rechecked | PASS | 145 of 145 attempted synthetic repairs; 44 of 44 complete real ones. 8 more real ones were partial. |
| Refuses when text is not understood | PASS | Tests and demo step |
| Several meanings of one sentence checked separately | PASS | Tests match brute force |
| Image values blocked until a person confirms them | PASS | Tests on every endpoint |
| Interface says whether AI is in use, and that nothing is precomputed | PASS | Browser review |
| All 339 earlier tests still pass | PASS | 362 in total: 330 backend, 15 component, 17 browser |

## AI

| Requirement | Status | Evidence |
|---|---|---|
| Live model works end to end at no cost | PASS | Local qwen3.5 4B |
| Wrong category matches seen in development are rejected | PASS | `test_wording.py`. Other wrong matches may still get through. |
| Live model scored on all 110 held-out captions | **FAIL** | 10 done. The computer ran out of memory. |
| Several readings beat one | **FAIL** | Same scores in the held-out runs, with and without a model |
| Good enough to use without a person checking | **FAIL** | 2 of 13 answers wrong, 14 of 27 questions unanswered. The app always asks for confirmation. |
| Chart-image reading | **FAIL** | Two of three charts usable; the third had 9 invented names |
| Gemini, Groq and Anthropic | UNVERIFIED | Simulated replies only |
| Spending cap kept across restarts and parallel calls | PASS | Tests. $0 spent. |

## Evaluation

| Requirement | Status | Evidence |
|---|---|---|
| Synthetic benchmark reproduces | PASS | Every prediction and score identical apart from timing |
| Frozen real-caption score reproduces | PASS | Identical predictions |
| Solver agrees with a separate oracle | PASS | 268 of 268 |
| Offline reading good enough for ordinary captions | **FAIL** | Answers 6% of questions |
| Labels reviewed by people | **FAIL** | AI-drafted. The review page is ready. |
| Language-model rows on the synthetic benchmark | UNVERIFIED | Not run, and reported as not evaluated |

## Accessibility

| Requirement | Status | Evidence |
|---|---|---|
| Automated rules, keyboard, focus, phone width | PASS | axe and Playwright, Chrome only |
| Orca smoke test | PASS, with a note | 22 of 24 steps. The silent first Tab also occurs on a plain page. |
| Other screen readers and browsers | UNVERIFIED | Not tested |
| Tested by blind or low-vision people | UNVERIFIED | None took part |

## Security and release

| Requirement | Status | Evidence |
|---|---|---|
| No secrets, `eval`, `exec` or generated code | PASS | Source scan |
| npm audit | PASS | 0 known vulnerabilities |
| pip-audit | **FAIL** | One moderate Pillow advisory. No fixed version is published. This code does not reach it. |
| Docker image builds and is healthy | PASS | Every demo step passed against it |
| Clean install from the source archive | PASS | Unpacked to an empty folder, installed with `scripts/setup.sh`: all 362 tests and every demo step passed. Docker built from it too. |
| Archive matches the tested source, checksum valid | PASS | Compared file by file after packaging |
| Hosted deployment | UNVERIFIED | None exists. Steps and a Render file are included. |
| GitHub Actions | UNVERIFIED | Never run on GitHub |
| Nothing published, committed or submitted | PASS | No commits exist |
