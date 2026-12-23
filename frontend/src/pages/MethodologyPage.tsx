export function MethodologyPage() {
  return (
    <div className="max-w-3xl space-y-7 leading-relaxed">
      <header><h1 tabIndex={-1}>Methodology</h1><p className="mt-1 text-muted">How ParityProof reaches a verdict, and where that verdict stops applying.</p></header>
      <section><h2>The question</h2>
        <p>Take a chart with data D, its accessible content T, a question q, and the set of values V the chart could hold. T is enough for q only if every dataset in V that fits T gives the same answer as D.</p>
        <p className="mt-2">So ParityProof searches for a counterexample X:</p>
        <p className="my-3 rounded-md border border-line bg-white p-3 text-center font-mono">X ∈ V, X satisfies C(T), and q(X) ≠ q(D)</p>
        <p>C(T) is the list of typed statements read from the text. When X exists, the reported one has the smallest total change from D.</p></section>
      <section><h2>How a check runs</h2>
        <ol className="mt-1 list-decimal space-y-1.5 pl-5">
          <li>Read each sentence and table row into one of 17 allowed statement types. Anything not fully understood is set aside for you to decide.</li>
          <li>Test every statement against the source data. A false one ends the check.</li>
          <li>Ask the Z3 solver for a dataset that keeps every statement true and changes the answer.</li>
          <li>Shrink the change until the solver proves nothing smaller works.</li>
          <li>Re-check the result with separate code that does not use the solver.</li>
        </ol></section>
      <section><h2>The four verdicts</h2>
        <div className="overflow-x-auto"><table className="data mt-1"><thead><tr><th scope="col">Verdict</th><th scope="col">What it means</th></tr></thead><tbody>
          <tr><th scope="row" className="!font-medium">Determined</th><td>No allowed dataset fits the text and changes the answer. This depends on the text being read correctly and on V being right.</td></tr>
          <tr><th scope="row" className="!font-medium">Ambiguous</th><td>A checked counterexample exists. This proves a gap within the modelled statements.</td></tr>
          <tr><th scope="row" className="!font-medium">Contradicted</th><td>At least one statement is false for the source data.</td></tr>
          <tr><th scope="row" className="!font-medium">Unverified</th><td>Part of the text was not understood, or the solver ran out of time. No conclusion is drawn.</td></tr>
        </tbody></table></div></section>
      <section><h2>When a sentence has several meanings</h2>
        <p>“Center A and Center B have the most” can mean a tie or simply the top two. <em>Compare interpretations</em> keeps up to four readings per sentence, checks every combination separately, and never takes a vote.</p>
        <ul className="mt-1 list-disc space-y-1.5 pl-5">
          <li>A question is determined only if every listed reading fixes the same answer and no text was left unread.</li>
          <li>If readings disagree, the result says so and gives no verdict.</li>
          <li>The list of readings may be missing one that a real reader would take. You can add, edit or remove readings.</li>
        </ul></section>
      <section><h2>Exact arithmetic</h2><p>Values are kept as decimal text and computed as whole multiples of the chosen step, so 0.1 + 0.2 equals 0.3. A stated rounding such as “to the nearest 10” becomes a range that includes both ends.</p></section>
      <section><h2>Repairs</h2><p>Candidate sentences are written from the source data, read back by the parser, and tested with the solver. The shortest set in which each question is settled by a single sentence is chosen. If no single sentence settles a question, a joint set with no unnecessary sentence is used.</p></section>
      <section><h2>What this does not do</h2><ul className="mt-1 list-disc space-y-1.5 pl-5">
        <li>It does not measure WCAG conformance or overall accessibility.</li>
        <li>It does not judge whether text is clear, well ordered or pleasant to use with a screen reader.</li>
        <li>It does not replace testing with blind and low-vision people.</li>
        <li>It covers single-series bar and line charts with up to 30 categories.</li>
      </ul></section>
      <section><h2>Related work</h2><p>ParityProof applies ideas from chart accessibility, chart fact-checking, constraint solving and database query determinacy. See <a className="link" href="#/compare">Why it differs</a>.</p></section>
    </div>
  )
}
