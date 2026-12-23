import type { Repair, Representation } from '../api'
import { SOURCES } from '../language'
import { StatusBadge } from './ui'

function Text({ rep }: { rep: Representation }) {
  const parts = Object.entries(rep).filter(([, t]) => t.trim())
  if (!parts.length) return <p className="hint">None</p>
  return <dl className="space-y-2 text-sm">{parts.map(([k, t]) => <div key={k}><dt className="text-muted">{SOURCES[k]}</dt><dd className="break-words whitespace-pre-line">{t}</dd></div>)}</dl>
}

export function RepairPanel({ repair, current, onApply, onTable }: { repair: Repair; current: Representation; onApply: () => void; onTable: () => void }) {
  const changed = repair.additions.length + repair.corrections.length > 0
  return (
    <section className="panel space-y-5" aria-labelledby="repair-h">
      <div><h2 id="repair-h" tabIndex={-1}>Suggested repair</h2><p className="text-sm">{repair.message}</p></div>
      {changed && (
        <>
          <div className="grid gap-5 md:grid-cols-2">
            <div className="rounded-md border border-line p-3"><h3 className="mb-2">Current content</h3><Text rep={current} /></div>
            <div className="rounded-md border border-accent p-3"><h3 className="mb-2">Proposed content</h3><Text rep={repair.proposed} /></div>
          </div>
          {repair.corrections.length > 0 && (
            <div><h3>Corrections</h3><ul className="mt-1 space-y-2 text-sm">{repair.corrections.map((c, i) => (
              <li key={i}>{c.action === 'remove' ? 'Remove' : 'Replace'} <del>“{c.original}”</del>{c.replacement && <> with <ins>“{c.replacement}”</ins></>}. <span className="text-muted">{c.reason}</span></li>
            ))}</ul></div>
          )}
          {repair.additions.length > 0 && (
            <div className="overflow-x-auto"><table className="data">
              <caption>Proposed additions</caption>
              <thead><tr><th scope="col">Statement</th><th scope="col">Supporting data</th><th scope="col">Questions it settles</th></tr></thead>
              <tbody>{repair.additions.map((a) => {
                const ids = a.resolves.length ? a.resolves : a.jointly_resolves
                return <tr key={a.text}><th scope="row" className="!font-medium">{a.text}</th><td>{a.supporting_data.map((p) => `${p.name}: ${p.value}`).join(', ')}</td>
                  <td>{repair.after.filter((r) => ids.includes(r.task.id!)).map((r) => r.question).join(' ')}{!a.resolves.length && ' (together with the other additions)'}</td></tr>
              })}</tbody>
            </table></div>
          )}
          <div className="overflow-x-auto"><table className="data">
            <caption>Question coverage</caption>
            <thead><tr><th scope="col">Question</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
            <tbody>{repair.after.map((r, i) => <tr key={r.task.id}><th scope="row">{r.question}</th><td><StatusBadge status={repair.before[i].status} /></td><td><StatusBadge status={r.status} /></td></tr>)}</tbody>
          </table></div>
          {repair.table_recommended && <p className="rounded-md border border-field bg-page p-3 text-sm">{repair.table_reason}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" onClick={onApply}>Apply and check again</button>
            <button type="button" className="btn" onClick={onTable}>Add a data table instead</button>
          </div>
        </>
      )}
      <p className="hint">{repair.scope_note}</p>
    </section>
  )
}
