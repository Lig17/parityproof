# Devpost submission text

**Not submitted.** Each heading is a Devpost field or section. Fill in the team part before use.

## Project name

ParityProof

## Tagline

AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information.

## Short description

ParityProof tests a chart's alt text by looking for a different chart that fits the same words but has a different answer. If it finds one, the description has a gap. It shows you both charts and suggests one true sentence to close it.

## Inspiration

Take a chart of relief kits: Center A got 45, B got 35, C got 20. Its alt text says, "Three community centers received a total of 100 kits. Center C received the fewest." Every word is true, and a checker that only looks for alt text would pass it. But if you rely on that text, you can't tell who received the most.

We wanted a tool that notices this. The question is not whether the text exists, or whether it is accurate. It is whether someone who can't see the chart can still answer the question the chart was made to answer.

## What it does

1. Load a chart as CSV or JSON, type it in, or read it from an image if you set up a model.
2. Paste its alt text, long description or data table, and pick a question.
3. ParityProof turns each sentence into a precise statement you can inspect and correct.
4. It searches for another chart that fits every statement but changes the answer.
5. If there is one, you see both charts side by side, with the same argument in plain text.
6. It suggests a short true addition, then checks again.

If a sentence can mean two things, it checks both and does not vote. If it doesn't understand a sentence, it says so and gives no verdict. You can download a record of the result and recheck its counterexamples without the solver.

## How we built it

Sentences become one of 17 fixed statement types. The Z3 solver looks for the smallest change to the chart that keeps every statement true and changes the answer. Separate Python code, which does not use Z3, then checks that chart with exact arithmetic. Repairs come from facts in the real data and go through the same check.

The backend is FastAPI and Pydantic. The frontend is React, TypeScript, Tailwind CSS and Apache ECharts. It runs in Docker with no key or account.

## How AI is used

A language model is optional. It suggests what a sentence means, or reads values from a chart image. It cannot give a verdict or supply code, and it never sees the chart's values while reading text. Code checks its quotes, names, numbers and scale, and a person confirms the reading before anything is decided. The tested setup is a free 4B model running on a laptop, so no text leaves the computer.

## Technical innovation

The parts are established: constraint solving, minimal counterexamples and query determinacy. What we did was apply them to chart descriptions for chosen questions, and connect them to language-model reading with independent checks and honest refusal. We don't claim to be first.

## Challenges

Reading ordinary language was much harder than the solving. "About half" has no exact meaning. "North and South had the most visits" could mean a tie or the top two. A small model will also happily match "sport memorabilia" to "sporting goods". We added a check for each fault we found, and we made "I don't know" a normal answer.

## Accomplishments

- On 110 real captions, given claims it can express, the solver agreed with a separate check on 268 of 268 questions. All 141 counterexamples were valid.
- On 400 generated cases it never called an incomplete description complete, in 266 chances. Keyword matching did so 36.5% of the time.
- Every result can be followed without seeing a chart.

## What we learned

A tool about honest descriptions has to be honest about itself. Our reader is the weak part, so the benchmark page shows that too.

## Benchmark

**Real captions.** 110 captions written by people, from VisText. Labels are AI-drafted and not yet reviewed, so this is provisional.

- Given claims it can express, the solver matched a separate check on 268 of 268 questions.
- Without AI, our offline reader answers only 6% of questions. It got 4 of 20 wrong, all from one bug that is now fixed.

**Live AI.** We ran a free 4B model on 10 of those captions, 27 questions, after freezing the reader.

- The model answering alone got 15 of 27 wrong, and said "you can tell" 4 times when you could not.
- The same model with our checks and solver answered 13. It got 11 right and 2 wrong, with no false assurance.
- This sample is far too small to rank systems, and checking several readings gave no gain over the first one. The run stopped early because the laptop ran out of memory.

**Generated cases.** 400 cases labelled by checking every possibility. No false assurance in 266 chances (95% interval 0 to 1.4%), and no verdict on 37% of cases. Macro-F1 0.769, against 0.376 for keyword matching.

## Limitations

- It handles single-series bar and line charts, not averages, shares or several series.
- "Determined" depends on correct reading, on the value range you set, and on Z3.
- The real-caption labels were drafted by an AI assistant, and no person has reviewed them. Those results are provisional.
- No blind or low-vision person has tested it. We have no evidence yet that the repairs help readers.

## Responsible AI

ParityProof shows no confidence scores and gives no compliance badge. It names what it could not read. Text is sent to an outside provider only if one is set up and the user agrees each time. Spending can be capped, and the cap survives restarts. An AI coding assistant wrote the code, tests and documents under our direction and drafted the benchmark labels.

## Accessibility and social impact

Charts are used to explain health, money, voting and services. When a description leaves out the answer, blind and low-vision readers lose it without being told that anything is missing. ParityProof shows authors the gap before they publish.

The app works by keyboard, passes automated axe checks on every page, and was driven with the Orca screen reader by script. That is not a substitute for testing with disabled people, which has not happened yet.

## What's next

Have people review the labels, and work with blind and low-vision readers to find out whether the repairs help.

## Built with

Python, FastAPI, Pydantic, Z3, NumPy, pandas, SciPy, React, TypeScript, Vite, Tailwind CSS, Apache ECharts, Ollama, Playwright, Docker

## Team

Lighittha PR and Prithivraj Selvakumar. **Contributions need confirmation.** See TEAM_CONTRIBUTIONS.md.

## Installation

```bash
docker compose up --build        # http://localhost:8000
```

Without Docker (Python 3.11 or later, Node 24): `scripts/setup.sh`, then `scripts/serve.sh`.

## Try the demo

1. Open **Examples** and choose **The missing maximum**.
2. Press **Check answers**. Compare the two charts.
3. Press **Suggest a repair**, then **Apply and check again**.
4. Open **Vague wording** to see it refuse to guess.
5. Open **Challenge** and try your own chart.

## References

- [VisText](https://vis.csail.mit.edu/pubs/vistext/), Tang, Boggust and Satyanarayan, ACL 2023. Source of the real captions.
- [ChartCheck](https://aclanthology.org/2024.findings-acl.828/), Findings of ACL 2024
- [Views and queries: determinacy and rewriting](https://dl.acm.org/doi/10.1145/1806907.1806913), Nash, Segoufin and Vianu, 2010
- [Chart4Blind](https://arxiv.org/abs/2403.06693), [VizAbility](https://arxiv.org/abs/2310.09611), [MAIDR](https://arxiv.org/abs/2403.00717) and [EmphasisChecker](https://arxiv.org/abs/2307.13858)
- [Z3](https://github.com/Z3Prover/z3)

Full comparison: PRIOR_ART_AND_NOVELTY.md.
