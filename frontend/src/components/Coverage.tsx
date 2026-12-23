import type { Constraint, Dataset, Result } from '../api'
import { describe } from '../language'
import { StatusBadge } from './ui'

const GAP: Record<string, string> = {
  DETERMINED: 'None', AMBIGUOUS: 'The text also fits a chart with a different answer.',
  CONTRADICTED: 'The text says something false.', UNVERIFIED: 'Not all of the text was interpreted.',
}

export function CoverageMatrix({ results }: { results: Result[] }) {
  if (results.length < 2) return null
  return (
    <div className="panel overflow-x-auto"><table className="data">
      <caption>Question coverage: {results.filter((r) => r.status === 'DETERMINED').length} of {results.length} determined</caption>
      <thead><tr><th scope="col">Question</th><th scope="col">Verdict</th><th scope="col">Chart says</th><th scope="col">Text also allows</th><th scope="col">Gap</th></tr></thead>
      <tbody>{results.map((r) => (
        <tr key={r.task.id}><th scope="row" className="!font-medium">{r.question}</th><td><StatusBadge status={r.status} /></td><td>{r.original_answer.text}</td>
          <td>{r.witness ? r.witness.answer.text : r.status === 'DETERMINED' ? 'Nothing else' : 'Not established'}</td><td>{GAP[r.status]}</td></tr>
      ))}</tbody>
    </table></div>
  )
}

/** The whole argument in reading order, with no reliance on charts, colour or layout. */
export function ProofText({ dataset, constraints, result, open }: { dataset: Dataset; constraints: Constraint[]; result: Result; open?: boolean }) {
  const w = result.witness
  const unit = dataset.unit && ` ${dataset.unit}`
  const old = Object.fromEntries(dataset.points.map((p) => [p.name, p.value]))
  const passed = w?.verification.checks.filter((c) => c.passed).length
  return (
    <details className="mt-3" open={open}>
      <summary className="cursor-pointer text-sm font-medium">Read this result as text<span className="sr-only">: {result.question}</span></summary>
      <ol className="mt-2 max-w-3xl list-decimal space-y-1 pl-5 text-sm">
        <li>The question is: {result.question}</li>
        <li>The source chart answers: {result.original_answer.text}.</li>
        <li>{constraints.length ? `The text was read as ${constraints.length} ${constraints.length === 1 ? 'statement' : 'statements'}: ${constraints.map(describe).join('; ')}.` : 'The text makes no statement that was interpreted.'}</li>
        {result.status === 'DETERMINED' && <li>No allowed chart keeps those statements true and changes the answer, so the text is enough. This step relies on the Z3 solver.</li>}
        {result.status === 'CONTRADICTED' && <li>{result.violated.map((c) => `“${describe(c)}” is false for the source chart`).join('; ')}. A reader would be misinformed, so no further check is made.</li>}
        {result.status === 'UNVERIFIED' && <li>No conclusion is drawn, for the {result.reasons.length === 1 ? 'reason' : 'reasons'} listed with the verdict.</li>}
        {w && <>
          <li>Now change the chart: {w.values.filter((p) => w.changed.includes(p.name)).map((p) => `${p.name} from ${old[p.name]} to ${p.value}`).join('; ')}. Leave every other value as it is.</li>
          <li>Every statement is still true, but the changed chart answers: {w.answer.text}.</li>
          <li>A reader who has only the text cannot tell these two charts apart, so the text does not settle the question.</li>
          <li>The total change is {w.l1_distance}{unit}. Code that does not use the solver confirmed {passed} of {w.verification.checks.length} checks.</li>
        </>}
      </ol>
    </details>
  )
}
