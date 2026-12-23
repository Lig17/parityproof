# Mathematical method

## Problem

- `D`: source dataset, one value per category in a fixed order.
- `V`: declared domain. Every value lies in `[min, max]` on a grid of size `step`.
- `T`: all accessible content, compiled to constraints `C(T)`.
- `q`: reasoning task, a function from datasets to answers.

`T` determines `q` at `D` when every `X` in `V` satisfying `C(T)` has `q(X) = q(D)`. This is an instance-level form of query determinacy. The full notion ranges over all databases; here `D` is fixed.

A counterexample is an `X` with `X ∈ V`, `X ⊨ C(T)` and `q(X) ≠ q(D)`.

## Decision procedure

1. If any constraint is false for `D`: **CONTRADICTED**.
2. If any text is unresolved, or model-proposed constraints are unconfirmed: **UNVERIFIED**.
3. Ask Z3 whether `V ∧ C(T) ∧ q(X) ≠ q(D)` is satisfiable.
   - Unsatisfiable: **DETERMINED**.
   - Satisfiable, and the witness passes the independent verifier: **AMBIGUOUS**.
   - Unknown, timeout, or a failed witness check: **UNVERIFIED**.

Step 1 precedes step 2 because a false statement is false whatever the remaining text says.

## Encoding

Each value is `x_i = step · k_i` with integer `k_i`. A constant `c` with `c / step = p / r` becomes `r · expr OP p`, so every formula is integer arithmetic. If `c` is not on the grid, equality is unsatisfiable rather than rounded.

Task answers:

| Task | Answer | Answer differs when |
|---|---|---|
| maximum, minimum | set of categories attaining the extreme | the set changes, so a new tie counts |
| lookup, difference | number | the absolute change exceeds the tolerance |
| ordering | greater, less or equal | the label changes |
| threshold | yes or no | the label changes |
| trend | strictly up, strictly down, constant, up with plateau, down with plateau, mixed | the label changes |

Interpretation choices, each made to avoid false assurance:

- "The most" means a unique maximum.
- "Rounded to the nearest r" becomes `|x − v| ≤ r/2` with both ends included, because the rounding rule at ties is unknown.
- "The difference between A and B is d" does not say which is larger, so it becomes `|A − B| = d`.
- "Between a and b" includes both ends.

## Several interpretations

A sentence can have several admissible readings. Let `I` be the set of combinations that take one reading per sentence, with constraints `C_i`. Each combination goes through the decision procedure above on its own.

| Finding | Condition |
|---|---|
| Determined under every reading | every `i` in `I` is DETERMINED and no text is unread |
| Ambiguous under every reading | every `i` is AMBIGUOUS and no text is unread |
| Contradicted under every reading | every `i` is CONTRADICTED |
| Depends on the reading | the combinations give different verdicts |
| Determined, if the unread text is true | every `i` is DETERMINED but some text is unread |
| Unverified | anything else, more than 64 combinations, or the time budget ran out |

- If two combinations are both DETERMINED they fix the same answer, `q(D)`, so agreement across readings needs no further test.
- The conditional finding is sound because adding true constraints can only shrink the set of matching datasets. Unread text can still be false, so it is not reported as determined.
- One disagreeing combination is enough to withhold a verdict. Counts are shown but never used as evidence.
- `I` holds only the readings that were listed. A person may take one that is missing.

## Minimality

With `k_i = k0_i + p_i − n_i` and `p_i, n_i ≥ 0`, the L1 distance is at most `d` exactly when `Σ(p_i + n_i) ≤ d` has a solution. Binary search on `d` ends with a satisfiable `d*` and an unsatisfiable `d* − 1`. That unsatisfiable answer certifies the minimum.

Ties are broken by fewest changed categories, then by the lexicographically smallest values in chart order. This phase has its own cap of one fifth of the time budget. If the minimum or the tie-break is not finished, the result says so and reports the proven lower bound.

The option to prefer a single winner restricts the search to untied alternatives when one exists. Minimality is then stated within that set. It never changes the verdict.

## Independent verification

Every witness is re-checked with exact rationals in code that does not import Z3: same categories, valid domain and unit, all constraints true of `X` and of `D`, a changed answer, and the recomputed distance.

DETERMINED has no such witness to check. It rests on Z3's UNSAT answer, which is not independently re-proved at run time. On the 400 benchmark evaluation cases, it matched exhaustive enumeration whenever constraints were given correctly.

## Repair

1. Remove false sentences and correct false table rows.
2. Generate sentences from the source data. Keep those that parse back to constraints true of `D`.
3. For each sentence and ambiguous task, test whether adding it alone makes the task determined.
4. Choose a minimum-word cover: exact dynamic programming for up to 12 tasks, greedy beyond that.
5. If no single sentence settles a task, start from all candidates and drop each one not needed. The result has no superfluous sentence, but may not be the shortest combination.
6. Re-run the full audit.

The cover is optimal only among sets where each task is settled by one sentence. Combinations that work together could be shorter.
A data table is recommended when the text repair exceeds 3 statements or 30 words.
