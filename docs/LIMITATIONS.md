# Limitations and future work

## Limitations

1. **Offline reading covers little real text.** The strict parser declined 487 of 488 real captions. The wider reader understood 15 of 206 claim sentences in the held-out sample, and 16 after further work.
2. **Live model evidence is thin.** One local 4B model read ten held-out captions. With the solver it answered 13 of 27 questions, 2 wrongly. That is too few to generalise from, and using several readings showed no benefit over one. Gemini, Groq and Anthropic have been tested with simulated replies only. A model can still match a phrase to the wrong category in ways the checks miss. Image reading worked on two of three charts and invented names on the third.
3. **Verdicts depend on the declared range.** A narrower range can turn Ambiguous into Determined. The interface shows the range but cannot judge whether it is realistic.
4. **Determined relies on Z3.** Counterexamples are independently checked. UNSAT answers are not.
5. **Readers may infer differently.** The method models literal meaning. "The most" excludes ties here, which some readers may not assume.
6. **No people were involved.** There was no testing with blind or low-vision people, and no evidence yet that repairs help them.
7. **Repairs are plain.** Sentences such as "Center A exceeds Center B." are accurate but mechanical. Edit them for style, then check again.
8. **Scope is narrow.** Single-series bar and line charts, up to 30 categories and 12 questions. No averages, shares, sums of a subset, correlations or multi-series claims.
9. **Large charts may hit the time limit.** With 20 or more categories and little information, the final tie-break can remain unfinished. The result says so.
10. **ParityBench is synthetic** and shares an author with the parser.
11. **Real-caption labels are AI-drafted.** No person has audited them. They use one natural reading per sentence, and other annotators may disagree.
12. **The real sample is selective.** It covers English bar charts whose data table could be rebuilt. 105 of 440 questions were excluded because of claims the method cannot express.
13. **Listed readings may be incomplete.** Agreement among them does not show that any one is right.

## Future work

- Study repairs with blind and low-vision participants, as paid collaborators.
- Emit and check solver proofs for Determined verdicts.
- Add multi-series charts, percentages of a total and subset sums.
- Complete the two-person review of the real captions and report agreement.
