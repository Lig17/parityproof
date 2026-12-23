# Release notes

## 1.0.0, 23 December 2026 (final)

- **Model readings are checked harder.** A phrase is rejected if it looks like a different category or has no visible link to the one the model chose. "The rest", "both", ties, superlatives, steady trends and left-out claims have their own checks.
- **Values read from an image are blocked until a person confirms them.** The server enforces this on every endpoint.
- **The reader was frozen, then run on ten held-out captions** with a free local model. The other 100 were not run, because the computer ran out of memory. Results are provisional. See [BENCHMARK.md](docs/BENCHMARK.md).
- **Clearer interface.** Four-step guide, a label saying whether AI is in use, progress indicators, and optional fields folded away.
- **Screen reader.** Progress is no longer spoken twice. The silent first Tab was traced to the test set-up, not the app.
- **Local model about 2.6 times faster at reading prompts**, with identical answers.
- Fixed: a crash when a model reply used certain constraint types, and an interrupted model run that could not continue.
- New: figures drawn from saved results, subtitles, accessibility notes, third-party notices and a Render blueprint.

## 0.3.0

Adapters for Gemini, Groq and Ollama. First live model runs, on development captions. Orca smoke test.

## 0.2.1

Shared spending cap, wider offline reader, two-person label review page.

## 0.2.0

Several readings per sentence, real-caption benchmark, Challenge page, checkable proof records.

## 0.1.0

Counterexample search, independent checking, repairs, ParityBench and Docker.
