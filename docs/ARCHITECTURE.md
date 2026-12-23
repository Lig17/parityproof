# Architecture

```
React app ──JSON──> FastAPI ──> parsing ──> typed constraints ──> audit
                                                                   │
                     ┌─────────────────────────────────────────────┤
                     v                                             v
        validation/evaluator (pure Python)            constraints/encoder + solvers/engine (Z3)
                     ^                                             │
                     └──────── witnesses/verifier <── witness ─────┘
```

Several readings of one sentence take a longer route:

```
text ──> parsing/readings (offline) ──┐
text ──> parsing/llm_readings ────────┴─> reading set ──> person edits ──> server re-validates
                                                                                  │
      one finding per question <── combine, no voting <── solve each combination <┘
```

The API stores nothing by default. An optional folder can cache validated model output.

| Path | Role |
|---|---|
| `backend/app/schema` | Strict Pydantic models. 17 constraint types and 7 task types; unknown fields and types are rejected. |
| `backend/app/parsing/offline.py` | Restricted-language parser. A sentence matches a rule in full or is left unresolved. |
| `backend/app/parsing/llm.py` | Optional provider. Checks every quote, name and number the model returns. |
| `backend/app/parsing/readings.py`, `quantities.py` | Wider offline reader. Returns up to four readings per sentence and abstains on words the chart does not mention. |
| `backend/app/parsing/llm_readings.py` | Several readings per sentence from a model. One bad constraint rejects the whole sentence. |
| `backend/app/parsing/wording.py`, `providers.py` | Checks that model output agrees with the words around each number. One adapter for Anthropic, Gemini, Groq and Ollama. |
| `backend/app/parsing/llm_support.py` | Output shape checks, validated cache, token ledger and spending cap. |
| `backend/app/solvers/robust.py` | Solves every combination of readings, up to 64, and combines the verdicts. |
| `backend/app/parsing/review.py` | Re-validates constraints after a person edits them in the browser. |
| `backend/app/constraints/encoder.py` | Typed constraints to Z3 integer arithmetic. |
| `backend/app/solvers` | Counterexample search, L1 minimisation and the four-way decision. |
| `backend/app/validation`, `witnesses` | Second implementation of the semantics, without Z3. |
| `backend/app/repair` | Candidate facts, coverage, selection and re-verification. |
| `backend/app/api` | Upload handling and exports. |
| `benchmark/real/` | Real captions: sample, annotations, integer-programming oracle and runner. |
| `benchmark/` | Generator, NumPy oracle, baselines and runner. |

## Decisions

- **Two implementations of the semantics.** The evaluator never imports Z3. Tests compare it with the encoder for every constraint type on every point of a small grid. The benchmark oracle is a third implementation.
- **Exact numbers.** Values travel as decimal strings and become integer multiples of the declared step. Floating point is used only to draw charts.
- **Edits cannot hide text.** If a reviewed parse drops a sentence, the server adds it back as unresolved. Edited constraints are relabelled as user-made.
- **Exports are recomputed.** The export endpoint reruns the audit, so a record cannot contain results supplied by the client.
- **One Z3 context per solve.** Z3 contexts are not thread-safe. A semaphore caps concurrent solves.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/datasets/validate` | CSV or JSON to a validated dataset and a suggested value range |
| `POST /api/chart/extract` | Chart image to unconfirmed data (needs a provider and consent) |
| `POST /api/constraints/parse` | Text to typed constraints |
| `POST /api/audit` | Verdict for up to 12 tasks |
| `POST /api/interpretations` | Text to a set of readings |
| `POST /api/robust` | Findings across every combination of readings |
| `POST /api/robust/record` | The same, recomputed as a checkable record |
| `POST /api/witness` | Verdict and counterexample for one task |
| `POST /api/repair` | Truthful repair and before/after verdicts |
| `POST /api/verify` | Independent check of any supplied witness |
| `POST /api/export` | Accessible table, description, JSON record and CSV files |
| `GET /api/examples`, `/api/benchmark/results`, `/api/health` | Samples, saved results, status |

Errors have the form `{"error": {"code", "message", "details"}}`. OpenAPI documentation is served at `/docs`.
