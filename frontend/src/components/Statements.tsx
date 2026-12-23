import { useState } from 'react'
import type { Constraint, Dataset, Parse, Span } from '../api'
import { CONSTRAINT_FIELDS, DIRECTIONS, KINDS, OPS, ORIGINS, REASONS, SOURCES, describe } from '../language'
import { Check, Input, Select } from './ui'

const same = (a: Span, b: Span) => a.source === b.source && a.start === b.start && a.end === b.end

export function Editor({ dataset, span, initial, onSave, onCancel }: {
  dataset: Dataset; span: Span; initial?: Constraint; onSave: (c: Constraint) => void; onCancel: () => void
}) {
  const names = dataset.points.map((p) => p.name)
  const [type, setType] = useState(initial?.type ?? 'exact')
  const [v, setV] = useState<Record<string, unknown>>({
    entity: names[0], left: names[0], right: names[1], op: '>', kind: 'max', value: '', increment: '10', count: 1, rank: 2,
    direction: 'increasing', absolute: false, entities: names.slice(0, 2), ...initial,
  })
  const set = (k: string) => (x: unknown) => setV({ ...v, [k]: x })
  const choices = names.map((n) => [n, n] as [string, string])
  const input = (f: string) => {
    if (f === 'op') return <Select key={f} label="Comparison" value={v.op as string} onChange={set(f)} options={Object.entries(OPS)} />
    if (f === 'kind') return <Select key={f} label="Which end" value={v.kind as string} onChange={set(f)} options={Object.entries(KINDS)} />
    if (f === 'direction') return <Select key={f} label="Direction" value={v.direction as string} onChange={set(f)} options={DIRECTIONS.map((d) => [d, d])} />
    if (f === 'absolute') return <Check key={f} label="Direction not stated" checked={v.absolute as boolean} onChange={set(f)} />
    if (f === 'entities') {
      const chosen = v.entities as string[]
      return (
        <fieldset key={f} className="col-span-full"><legend className="label">Categories</legend>
          {names.map((n) => <Check key={n} label={n} checked={chosen.includes(n)} onChange={(on) => set(f)(names.filter((m) => (m === n ? on : chosen.includes(m))))} />)}
        </fieldset>
      )
    }
    if (['entity', 'left', 'right'].includes(f)) return <Select key={f} label={{ entity: 'Category', left: 'First category', right: 'Second category' }[f]!} value={v[f] as string} onChange={set(f)} options={choices} />
    return <Input key={f} label={{ value: 'Value', increment: 'Rounded to nearest', count: 'How many', rank: 'Position' }[f]!} inputMode="decimal" value={String(v[f])} onChange={set(f)} />
  }
  const save = () => {
    const out: Record<string, unknown> = { id: '', type, span, origin: 'user' }
    for (const f of CONSTRAINT_FIELDS[type].fields) out[f] = f === 'count' || f === 'rank' ? Number(v[f]) : v[f]
    onSave(out as Constraint)
  }
  return (
    <form className="mt-2 rounded-md border border-field bg-page p-3" onSubmit={(e) => { e.preventDefault(); save() }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Select label="Meaning" value={type} onChange={setType} options={Object.entries(CONSTRAINT_FIELDS).filter(([k]) => k !== 'trend' || dataset.chart_type === 'line').map(([k, d]) => [k, d.label])} />
        {CONSTRAINT_FIELDS[type].fields.map(input)}
      </div>
      <div className="mt-3 flex gap-2"><button className="btn btn-primary">Save meaning</button><button type="button" className="btn" onClick={onCancel}>Cancel</button></div>
    </form>
  )
}

export function Statements({ dataset, parse, onChange }: { dataset: Dataset; parse: Parse; onChange: (p: Parse) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  const drop = (s: Span) => ({
    ...parse, constraints: parse.constraints.filter((c) => !same(c.span, s)), unresolved: parse.unresolved.filter((u) => !same(u.span, s)),
  })
  const commit = (p: Parse) => { setOpen(null); onChange(p) }
  const ignore = (s: Span) => commit({ ...drop(s), dismissed: [...parse.dismissed, s] })

  return (
    <section className="panel space-y-4" aria-labelledby="stmt-h">
      <div>
        <h2 id="stmt-h">How the text was interpreted</h2>
        <p className="hint">
          {parse.method === 'llm' ? `Read by a language model (${parse.model}).` : 'Read by the offline pattern parser, not a language model.'} Correct anything that is wrong.
        </p>
      </div>
      {parse.method === 'llm' && <Check label="I have reviewed these meanings and they match the text" checked={parse.confirmed} onChange={(confirmed) => onChange({ ...parse, confirmed })} />}
      {parse.constraints.length > 0 && (
        <ul className="divide-y divide-line">
          {parse.constraints.map((c, i) => (
            <li key={`${c.id}${i}`} className="py-2.5">
              <div className="flex flex-wrap items-start justify-between gap-x-4">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="font-medium">{describe(c)}</p>
                  <p className="hint break-words">“{c.span.text}” ({SOURCES[c.span.source]}, {ORIGINS[c.origin]})</p>
                </div>
                <div className="flex gap-1">
                  <button type="button" className="btn-text" aria-expanded={open === `c${i}`} onClick={() => setOpen(open === `c${i}` ? null : `c${i}`)}>Edit{' '}<span className="sr-only">meaning of {c.span.text}</span></button>
                  <button type="button" className="btn-text" onClick={() => ignore(c.span)}>Ignore{' '}<span className="sr-only">{c.span.text}</span></button>
                </div>
              </div>
              {open === `c${i}` && <Editor dataset={dataset} span={c.span} initial={c} onCancel={() => setOpen(null)} onSave={(n) => commit({ ...parse, constraints: parse.constraints.map((x, j) => (j === i ? n : x)) })} />}
            </li>
          ))}
        </ul>
      )}
      {parse.unresolved.length > 0 && (
        <div>
          <h3>Needs your decision</h3>
          <p className="hint">No conclusion is given until each of these is interpreted or ignored.</p>
          <ul className="divide-y divide-line">
            {parse.unresolved.map((u, i) => (
              <li key={i} className="py-2.5">
                <p className="break-words">“{u.span.text}”</p>
                <p className="hint"><strong className="font-medium text-ink">{REASONS[u.reason]}.</strong> {u.detail}</p>
                <div className="flex gap-1">
                  <button type="button" className="btn-text !pl-0" aria-expanded={open === `u${i}`} onClick={() => setOpen(open === `u${i}` ? null : `u${i}`)}>Set meaning{' '}<span className="sr-only">of {u.span.text}</span></button>
                  <button type="button" className="btn-text" onClick={() => ignore(u.span)}>Ignore{' '}<span className="sr-only">{u.span.text}</span></button>
                </div>
                {open === `u${i}` && <Editor dataset={dataset} span={u.span} onCancel={() => setOpen(null)} onSave={(n) => commit({ ...drop(u.span), constraints: [...parse.constraints, n] })} />}
              </li>
            ))}
          </ul>
        </div>
      )}
      {parse.constraints.length + parse.unresolved.length === 0 && <p className="hint">The accessible content makes no checkable statements.</p>}
      {parse.dismissed.length > 0 && <p className="hint">Ignored by you: {parse.dismissed.map((s) => `“${s.text}”`).join(', ')}</p>}
      {parse.descriptive.length > 0 && <p className="hint">Introductory text with no claim: {parse.descriptive.map((s) => `“${s.text}”`).join(', ')}</p>}
    </section>
  )
}
