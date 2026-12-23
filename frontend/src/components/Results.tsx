import type { Audit, Result } from '../api'
import { describe, plainReason } from '../language'
import { Chart, sharedRange } from './Chart'
import { ProofText } from './Coverage'
import { StatusBadge } from './ui'

const CHECKS: Record<string, string> = {
  same_categories: 'Same categories', valid_domain: 'Values are allowed', same_unit: 'Same unit',
  satisfies_accessible_constraints: 'Every accessible statement is true of the alternative',
  original_satisfies_constraints: 'Every accessible statement is true of the original',
  answer_changes: 'The answer changes', l1_distance_matches: 'Total change is as reported',
}

function Counterexample({ audit, result }: { audit: Audit; result: Result }) {
  const w = result.witness!
  const { dataset, parse } = audit
  const range = sharedRange(dataset.points, w.values)
  const unit = dataset.unit && ` ${dataset.unit}`
  return (
    <div className="mt-4 space-y-5">
      <p>Both charts fit the accessible content exactly, but they give different answers.</p>
      <div className="grid gap-5 md:grid-cols-2">
        {([['Original chart', dataset.points, [], result.original_answer.text], ['Alternative chart', w.values, w.changed, w.answer.text]] as const).map(([title, points, changed, answer]) => (
          <figure key={title} className="min-w-0 rounded-md border border-line p-3">
            <figcaption className="font-medium">{title}</figcaption>
            <Chart dataset={dataset} points={[...points]} changed={[...changed]} range={range} name={title} height={240} />
            <p className="mt-2 border-t border-line pt-2"><span className="hint">Answer: </span><strong className="font-semibold">{answer}</strong></p>
          </figure>
        ))}
      </div>
      <div className="grid gap-5 md:grid-cols-2">
        <div className="overflow-x-auto">
          <table className="data">
            <caption>Values side by side</caption>
            <thead><tr><th scope="col">{dataset.category_label}</th><th scope="col">Original</th><th scope="col">Alternative</th></tr></thead>
            <tbody>{dataset.points.map((p, i) => (
              <tr key={p.name}><th scope="row">{p.name}</th><td>{p.value}</td>
                <td className={w.changed.includes(p.name) ? 'font-semibold' : ''}>{w.values[i].value}{w.changed.includes(p.name) && <span className="font-normal text-changed"> ◆ changed</span>}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <div className="space-y-4">
          <div>
            <h4 className="font-medium">True of both charts</h4>
            {parse.constraints.length ? <ul className="mt-1 list-disc pl-5 text-sm">{parse.constraints.map((c, i) => <li key={i}>{describe(c)}</li>)}</ul> : <p className="hint">No statements were made.</p>}
          </div>
          <div>
            <h4 className="font-medium">{w.verification.valid ? 'Independently checked' : 'Failed independent check'}</h4>
            <ul className="mt-1 text-sm">{w.verification.checks.map((c) => (
              <li key={c.name}><span aria-hidden="true">{c.passed ? '\u2713' : '\u2715'} </span>{CHECKS[c.name] ?? c.name}<span className="sr-only">: {c.passed ? 'passed' : 'failed'}</span></li>
            ))}</ul>
          </div>
        </div>
      </div>
      <p className="hint">
        {w.minimality === 'proven'
          ? `This is the smallest total change possible, ${w.l1_distance}${unit}, ${w.minimality_scope}.`
          : `Total change: ${w.l1_distance}${unit}. The solver ran out of time, so a smaller change (down to ${w.l1_lower_bound}${unit}) may exist.`}
        {w.minimality === 'proven' && w.tie_break !== 'complete' && ' Other alternatives with the same total change may exist.'}
      </p>
    </div>
  )
}

export function ResultCard({ audit, result }: { audit: Audit; result: Result }) {
  return (
    <article className="panel" aria-label={result.question}>
      {/* The verdict is part of the heading: people who move by headings would otherwise skip it. */}
      <h3>{result.question}{'\u00a0'}<StatusBadge status={result.status} /></h3>
      <p className="mt-1 text-sm">{result.explanation}</p>
      <p className="mt-1 text-sm"><span className="text-muted">Answer from the source data:</span> <strong className="font-semibold">{result.original_answer.text}</strong></p>
      {result.violated.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">{result.violated.map((c, i) => <li key={i} className="border-l-4 border-red-700 pl-3">“{c.span.text}” <span className="text-muted">was read as {describe(c)}, which is false.</span></li>)}</ul>
      )}
      {result.reasons.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm">{result.reasons.map((r) => <li key={r}>{plainReason(r)}</li>)}</ul>}
      <ProofText dataset={audit.dataset} constraints={audit.parse.constraints} result={result} />
      {result.witness && <Counterexample audit={audit} result={result} />}
    </article>
  )
}
