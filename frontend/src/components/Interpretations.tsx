import { useState } from 'react'
import type { Constraint, Dataset, Reading, ReadingSet, Robust, Sentence } from '../api'
import { ORIGINS, REASONS, SOURCES, describe, plainReason } from '../language'
import { ProofText } from './Coverage'
import { Editor } from './Statements'
import { Check, StatusBadge } from './ui'

const SHOWN = 8

function SentenceItem({ dataset, sentence: s, onSave }: { dataset: Dataset; sentence: Sentence; onSave: (s: Sentence) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  const clear = { dismissed: false, descriptive: false, reason: null, detail: '' }
  const withReadings = (readings: Reading[]) => onSave({ ...s, ...clear, readings })
  const mine = (c: Constraint): Reading => ({ label: `Your reading: ${describe(c)}`, constraints: [c], assumptions: [] })
  const name = <span className="sr-only"> for “{s.span.text}”</span>
  return (
    <li className="py-3">
      <p className="font-medium break-words">“{s.span.text}” <span className="hint font-normal">({SOURCES[s.span.source]})</span></p>
      {s.dismissed && <p className="hint">Ignored by you.</p>}
      {!s.readings.length && !s.dismissed && !s.descriptive && <p className="hint"><strong className="font-medium text-ink">{REASONS[s.reason ?? 'not_covered']}.</strong> {s.detail}</p>}
      {s.readings.length > 0 && (
        <ol className="mt-1 list-[upper-alpha] space-y-2 pl-6 text-sm">
          {s.readings.map((r, i) => (
            <li key={i}>
              <span>{r.label}</span>
              <ul className="list-disc pl-5 text-muted">
                {r.constraints.map((c, j) => (
                  <li key={j}>{describe(c)} ({ORIGINS[c.origin]}){' '}
                    <button type="button" className="btn-text" aria-expanded={open === `${i}.${j}`} onClick={() => setOpen(open === `${i}.${j}` ? null : `${i}.${j}`)}>Edit<span className="sr-only"> {describe(c)}</span></button>
                    {open === `${i}.${j}` && <Editor dataset={dataset} span={s.span} initial={c} onCancel={() => setOpen(null)}
                      onSave={(n) => withReadings(s.readings.map((x, k) => k === i ? { ...x, label: 'Edited by you', constraints: x.constraints.map((y, l) => (l === j ? n : y)) } : x))} />}
                  </li>
                ))}
                {r.assumptions.map((a) => <li key={a}>Assumes {a}</li>)}
              </ul>
              {s.readings.length > 1 && <button type="button" className="btn-text !pl-0" onClick={() => withReadings(s.readings.filter((_, k) => k !== i))}>Remove this reading<span className="sr-only">: {r.label}</span></button>}
            </li>
          ))}
        </ol>
      )}
      <div className="flex flex-wrap gap-1">
        {s.readings.length < 4 && <button type="button" className="btn-text !pl-0" aria-expanded={open === 'add'} onClick={() => setOpen(open === 'add' ? null : 'add')}>{s.readings.length ? 'Add another reading' : 'Set meaning'}{name}</button>}
        {!s.dismissed && !s.descriptive && <button type="button" className="btn-text" onClick={() => onSave({ ...s, ...clear, readings: [], dismissed: true })}>Ignore{name}</button>}
      </div>
      {open === 'add' && <Editor dataset={dataset} span={s.span} onCancel={() => setOpen(null)} onSave={(c) => withReadings([...s.readings, mine(c)])} />}
    </li>
  )
}

export function Interpretations({ dataset, robust, busy, onChange, onRecord }: {
  dataset: Dataset; robust: Robust; busy: boolean; onChange: (r: ReadingSet) => void; onRecord: () => void
}) {
  const { readings, results, combinations } = robust
  const columns = results.find((r) => r.interpretations.length)?.interpretations.slice(0, SHOWN) ?? []
  const save = (i: number) => (s: Sentence) => onChange({ ...readings, sentences: readings.sentences.map((x, j) => (j === i ? s : x)) })
  return (
    <section className="panel space-y-5" aria-labelledby="interp-h">
      <div>
        <h2 id="interp-h" tabIndex={-1}>Interpretations compared</h2>
        <p className="text-sm">{combinations === 1 ? 'Every interpreted sentence has one reading, so there is one combination.' : `The sentences can be combined in ${combinations} ways. Each was checked on its own, with no vote between them.`}</p>
        <p className="hint">{readings.method === 'llm' ? `Readings proposed by a language model (${readings.model}).` : 'Readings from offline sentence patterns, not a language model.'} The list may be missing a reading that a real person would take.</p>
      </div>
      {readings.method === 'llm' && <Check label="I have reviewed these readings and they match the text" checked={readings.confirmed} onChange={(confirmed) => onChange({ ...readings, confirmed })} />}

      <div className="overflow-x-auto"><table className="data">
        <caption>Verdict for each question under each combination of readings</caption>
        <thead><tr><th scope="col">Question</th><th scope="col">Overall</th>{columns.map((c, i) => <th key={c.id} scope="col">Combination {i + 1}</th>)}</tr></thead>
        <tbody>{results.map((r) => (
          <tr key={r.task.id}><th scope="row" className="!font-medium">{r.question}</th><td><StatusBadge status={r.finding} /></td>
            {columns.map((c, i) => { const x = r.interpretations[i]; return <td key={c.id}>{x ? <><StatusBadge status={x.result.status} />{x.result.witness && <span className="hint block">also allows {x.result.witness.answer.text}</span>}</> : 'Not checked'}</td> })}</tr>
        ))}</tbody>
      </table>
        {combinations > SHOWN && columns.length > 0 && <p className="hint mt-2">Showing the first {SHOWN} of {combinations}. The overall column covers all of them, and the proof record lists each one.</p>}</div>
      {columns.some((c) => c.labels.length > 0) && (
        <dl className="space-y-1 text-sm">{columns.map((c, i) => <div key={c.id}><dt className="inline font-medium">Combination {i + 1}: </dt><dd className="inline">{c.labels.join('; ')}</dd></div>)}</dl>
      )}

      <div className="space-y-3">{results.map((r) => {
        const shown = r.interpretations.find((i) => i.result.witness) ?? r.interpretations[0]
        return (
          <div key={r.task.id} className="border-t border-line pt-3">
            <h3>{r.question}</h3><p className="text-sm">{r.explanation}</p>
            {r.reasons.length > 0 && <ul className="list-disc pl-5 text-sm">{r.reasons.map((x) => <li key={x} className="break-words">{plainReason(x)}</li>)}</ul>}
            {shown && <ProofText dataset={dataset} constraints={shown.constraints} result={shown.result} />}
          </div>
        )
      })}</div>

      <div><h3>Readings of each sentence</h3>
        <p className="hint">Change anything that is wrong. The check runs again after each change.</p>
        <ul className="divide-y divide-line">{readings.sentences.map((s, i) => <SentenceItem key={i} dataset={dataset} sentence={s} onSave={save(i)} />)}</ul>
        {!readings.sentences.length && <p className="hint">The accessible content is empty.</p>}
      </div>
      <button type="button" className="btn" disabled={busy} onClick={onRecord}>Download proof record</button>
      <p className="hint">Recheck a record without the solver by running <code>scripts/verify_record.py</code>.</p>
    </section>
  )
}
