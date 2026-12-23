import { useEffect, useRef, useState } from 'react'
import { api, type Audit, type AuditRequest, type Health, type Parse, type ReadingSet, type Repair, type Representation, type Robust, type Task } from '../api'
import { DataEditor } from '../components/DataEditor'
import { CoverageMatrix } from '../components/Coverage'
import { Interpretations } from '../components/Interpretations'
import { RepairPanel } from '../components/RepairPanel'
import { ResultCard } from '../components/Results'
import { Statements } from '../components/Statements'
import { Check, ErrorBox, Input, Select, Spinner } from '../components/ui'
import { OPS, TASKS, newTask, sentTo, tableText } from '../language'

function Questions({ request, onChange }: { request: AuditRequest; onChange: (t: Task[]) => void }) {
  const { tasks, dataset } = request
  const names = dataset.points.map((p) => [p.name, p.name] as [string, string])
  const set = (i: number, t: Task) => onChange(tasks.map((x, j) => (j === i ? t : x)))
  const kinds = Object.entries(TASKS).filter(([k]) => k !== 'trend' || dataset.chart_type === 'line')
  return (
    <section className="panel space-y-3" aria-labelledby="q-h">
      <div><h2 id="q-h">Questions to check</h2><p className="hint">What should a reader be able to answer without seeing the chart?</p></div>
      <ul className="space-y-3">
        {tasks.map((t, i) => (
          <li key={i}><fieldset className="min-w-0 flex flex-wrap items-end gap-2"><legend className="sr-only">Question {i + 1}</legend>
            <div className="basis-52"><Select hideLabel label="Question" value={t.type} options={kinds} onChange={(v) => set(i, newTask(v, dataset))} /></div>
            {t.entity !== undefined && <div className="basis-36"><Select hideLabel label="Category" value={t.entity} options={names} onChange={(entity) => set(i, { ...t, entity })} /></div>}
            {t.op !== undefined && <div className="basis-32"><Select hideLabel label="Comparison" value={t.op} options={Object.entries(OPS)} onChange={(op) => set(i, { ...t, op })} /></div>}
            {t.value !== undefined && <div className="basis-24"><Input hideLabel label="Limit" inputMode="decimal" value={t.value} onChange={(value) => set(i, { ...t, value })} /></div>}
            {t.left !== undefined && <div className="basis-36"><Select hideLabel label="First category" value={t.left} options={names} onChange={(left) => set(i, { ...t, left })} /></div>}
            {t.right !== undefined && <div className="basis-36"><Select hideLabel label="Second category" value={t.right} options={names} onChange={(right) => set(i, { ...t, right })} /></div>}
            {tasks.length > 1 && <button type="button" className="btn-text mb-1" onClick={() => onChange(tasks.filter((_, j) => j !== i))}>Remove{' '}<span className="sr-only">question {i + 1}</span></button>}
          </fieldset></li>
        ))}
      </ul>
      <button type="button" className="btn" disabled={tasks.length >= 12} onClick={() => onChange([...tasks, newTask('lookup', dataset)])}>Add question</button>
    </section>
  )
}

function save(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const EXPORTS = [
  ['HTML data table', 'chart-table.html', 'text/html', 'html_table'], ['Description', 'description.md', 'text/markdown', 'description'],
  ['Audit record (JSON)', 'audit-record.json', 'application/json', 'record'], ['Source data (CSV)', 'source.csv', 'text/csv', 'source_csv'],
  ['Counterexamples (CSV)', 'counterexamples.csv', 'text/csv', 'counterexamples_csv'],
] as const

/** Keep questions valid after categories are renamed, removed or reordered. */
function fitTasks(prev: AuditRequest, next: AuditRequest): Task[] {
  const now = next.dataset.points.map((p) => p.name)
  const before = prev.dataset.points.map((p) => p.name)
  const fix = (n: string) => now.includes(n) ? n : now.length === before.length ? now[before.indexOf(n)] : now[0]
  const out = next.tasks
    .filter((t) => t.type !== 'trend' || next.dataset.chart_type === 'line')
    .map((t) => {
      const u = { ...t }
      for (const k of ['entity', 'left', 'right'] as const) if (u[k] !== undefined) u[k] = fix(u[k])
      if (u.left !== undefined && u.left === u.right) u.right = now.find((n) => n !== u.left)
      return u
    })
  return out.length ? out : [{ type: 'maximum' }]
}

export function AuditPage({ initial, health, announce, challenge = false, onRequest }: {
  initial: AuditRequest; health: Health | null; announce: (m: string) => void; challenge?: boolean; onRequest?: (r: AuditRequest) => void
}) {
  const [request, setRequest] = useState(initial)
  const [audit, setAudit] = useState<Audit | null>(null)
  const [robust, setRobust] = useState<Robust | null>(null)
  const [repair, setRepair] = useState<Repair | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState('')
  const [useModel, setUseModel] = useState(false)
  const [focus, setFocus] = useState('')
  const turn = useRef(0)
  const live = useRef(true)
  useEffect(() => { live.current = true; return () => { live.current = false } }, [])
  useEffect(() => { onRequest?.(request) }, [request, onRequest])
  useEffect(() => { if (focus) { document.getElementById(focus)?.focus(); setFocus('') } }, [focus])

  /** Any edit clears earlier results so stale verdicts are never shown. */
  function edit(patch: Partial<AuditRequest>) {
    turn.current++
    const next = { ...request, ...patch, parse: undefined }
    setRequest({ ...next, tasks: patch.dataset ? fitTasks(request, next) : next.tasks })
    setAudit(null); setRobust(null); setRepair(null); setError(null); setBusy('')
  }
  const editText = (patch: Partial<Representation>) => edit({ representation: { ...request.representation, ...patch } })

  async function run<T>(label: string, work: () => Promise<T>, done: (r: T) => void) {
    const mine = ++turn.current
    const current = () => live.current && mine === turn.current
    setBusy(label); setError(null); announce(`${label}…`)
    try {
      const r = await work()
      if (current()) done(r)
    } catch (e) {
      if (current()) setError(e)
    } finally { if (current()) setBusy('') }
  }

  function check(base: AuditRequest, parse?: Parse, moveFocus = true) {
    setRepair(null); setRobust(null)
    void run('Checking', async () => {
      const reviewed = parse ?? (useModel ? await api.parseWithModel(base.dataset, base.representation) : undefined)
      return api.audit({ ...base, parse: reviewed })
    }, (r) => {
      setAudit(r); setRequest({ ...base, parse: r.parse })
      const n = (s: string) => r.results.filter((x) => x.status === s).length
      announce(`Check complete. ${n('DETERMINED')} determined, ${n('AMBIGUOUS')} ambiguous, ${n('CONTRADICTED')} contradicted, ${n('UNVERIFIED')} unverified.`)
      if (moveFocus) setFocus('results-h')
    })
  }
  function interpret(readings?: ReadingSet, moveFocus = true) {
    const { parse: _, ...base } = request
    void run('Comparing interpretations', async () =>
      api.robust({ ...base, readings: readings ?? (useModel ? await api.readWithModel(base.dataset, base.representation) : undefined) }),
    (r) => {
      setRobust(r); setAudit(null); setRepair(null) // one kind of result at a time
      const n = r.results.filter((x) => x.finding === 'ROBUSTLY_DETERMINED').length
      announce(`${r.combinations === 1 ? 'One combination' : `${r.combinations} combinations`} of readings checked. ${n} of ${r.results.length} questions are determined under every reading.`)
      if (moveFocus) setFocus('interp-h')
    })
  }
  function apply(patch: Partial<Representation>) {
    const next = { ...request, representation: { ...request.representation, ...patch }, parse: undefined }
    setRequest(next); setAudit(null); setRobust(null); check(next)
  }

  const { representation: rep, options } = request
  const open = audit?.results.some((r) => r.status !== 'DETERMINED')
  return (
    <div className="space-y-6">
      <header className="max-w-3xl">
        <h1 tabIndex={-1}>{challenge ? 'Challenge ParityProof with your own chart' : 'Does the accessible version answer the same questions?'}</h1>
        <p className="mt-1 text-muted">{challenge
          ? 'Nothing here is scripted: every verdict is computed from what you enter. Try to write a description that sounds complete but is not.'
          : 'AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information. It looks for a different chart that fits the same words but changes the answer.'}</p>
        {!challenge && (
          <ol className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm">
            {['Pick a chart', 'Describe it in words', 'Choose a question', 'Check, then repair'].map((s, i) => (
              <li key={s} className="flex items-center gap-2"><span aria-hidden="true" className="inline-flex size-6 items-center justify-center rounded-full bg-accent text-xs font-semibold text-white">{i + 1}</span>{s}</li>
            ))}
          </ol>
        )}
        {challenge && (
          <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm">
            <li>Type your data or load a CSV or JSON file.{health?.language_model.available ? ' You can also load a chart image, then confirm every value read from it.' : ' Reading a chart image needs a language model, which is not configured on this server.'}</li>
            <li>Write the description and choose the questions a reader should be able to answer.</li>
            <li>Check the answers, inspect how each sentence was read, and correct it if needed.</li>
            <li>Compare interpretations, apply a repair, and download a record you can recheck without the solver.</li>
          </ol>
        )}
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <DataEditor dataset={request.dataset} domain={request.domain} health={health} announce={announce} onChange={(dataset, domain) => edit({ dataset, domain })} />
        <div className="min-w-0 space-y-6">
          <section className="panel space-y-4" aria-labelledby="rep-h">
            <div><h2 id="rep-h">Accessible content</h2><p className="hint">Everything here is considered together. Leave out what you don’t have.</p></div>
            <label className="block"><span className="label">Alt text</span><textarea className="field" rows={3} maxLength={10000} value={rep.alt_text} onChange={(e) => editText({ alt_text: e.target.value })} /></label>
            <details open={!!(rep.long_description || rep.table)}><summary className="cursor-pointer text-sm font-medium">Add a long description or data table</summary><div className="mt-3 space-y-4">
            <label className="block"><span className="label">Long description</span><textarea className="field" rows={3} maxLength={10000} value={rep.long_description} onChange={(e) => editText({ long_description: e.target.value })} /></label>
            <div>
              <label className="block"><span className="label">Accessible data table, as CSV</span><textarea className="field font-mono" rows={rep.table ? 5 : 2} maxLength={10000} value={rep.table} onChange={(e) => editText({ table: e.target.value })} /></label>
              {!rep.table && <button type="button" className="btn-text !pl-0" onClick={() => editText({ table: tableText(request.dataset) })}>Fill from source data</button>}
            </div>
            </div></details>
          </section>
          <Questions request={request} onChange={(tasks) => edit({ tasks })} />
          <section className="panel space-y-3" aria-label="Run the check">
            <details><summary className="cursor-pointer text-sm font-medium">Options</summary>
              <div className="mt-3 space-y-2">
                <div className="max-w-60"><Input label="Numeric tolerance" inputMode="decimal" value={options.tolerance} onChange={(tolerance) => edit({ options: { ...options, tolerance } })} /></div>
                <Check label="Prefer an alternative with a single winner over a tie" checked={options.prefer_unique_alternative} onChange={(v) => edit({ options: { ...options, prefer_unique_alternative: v } })} />
                {health?.language_model.available
                  ? <Check label={`Interpret the text with ${health.language_model.model}. ${sentTo(health.language_model, 'The text, category names and unit')}`} checked={useModel} onChange={(v) => { setUseModel(v); edit({}) }} />
                  : <p className="hint">Text is read by an offline pattern parser. It handles simple sentences and declines the rest.</p>}
              </div>
            </details>
            <p className="hint"><strong className="font-medium text-ink">{useModel ? 'Live AI reading.' : 'Offline reading, no AI.'}</strong>{' '}
              {useModel ? 'You confirm what the model understood before any verdict is given.' : 'Every verdict is computed when you press the button.'}</p>
            <button type="button" className="btn btn-primary w-full" disabled={!!busy} onClick={() => check({ ...request, parse: undefined })}><Spinner on={busy === 'Checking'} />Check answers</button>
            <button type="button" className="btn w-full" disabled={!!busy} onClick={() => interpret()}><Spinner on={busy === 'Comparing interpretations'} />Compare interpretations</button>
            {busy && useModel && <p className="hint">The model is reading the text. A model running on this computer can take one to three minutes.</p>}
            <p className="hint">Use this when a sentence could be read in more than one way. It also understands more kinds of sentence.</p>
            <ErrorBox error={error} />
          </section>
        </div>
      </div>

      {robust && <Interpretations key={JSON.stringify(robust.readings)} dataset={request.dataset} robust={robust} busy={!!busy} onChange={(r) => interpret(r, false)}
        onRecord={() => { const { parse: _, ...base } = request; void run('Preparing the file', () => api.robustRecord({ ...base, readings: robust.readings }), (r) => { save('proof-record.json', 'application/json', JSON.stringify(r, null, 2)); announce('Proof record downloaded.') }) }} />}

      {audit && (
        <>
          <section aria-labelledby="results-h" className="space-y-4">
            <h2 id="results-h" tabIndex={-1} className="!text-xl">Results</h2>
            <CoverageMatrix results={audit.results} />
            {audit.results.map((r) => <ResultCard key={r.task.id} audit={audit} result={r} />)}
          </section>
          <Statements key={JSON.stringify(audit.parse)} dataset={audit.dataset} parse={audit.parse} onChange={(p) => check(request, p, false)} />
          {repair
            ? <RepairPanel repair={repair} current={rep} onApply={() => apply(repair.proposed)} onTable={() => apply({ table: tableText(request.dataset) })} />
            : open && <button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => void run('Finding a repair', () => api.repair(request), (r) => { setRepair(r); announce(`Suggested repair. ${r.message}`); setFocus('repair-h') })}><Spinner on={busy === 'Finding a repair'} />Suggest a repair</button>}
          <section className="panel space-y-3" aria-labelledby="export-h">
            <h2 id="export-h">Export</h2>
            <div className="flex flex-wrap gap-2">{EXPORTS.map(([label, file, type, key]) => (
              <button key={key} type="button" className="btn" disabled={!!busy} onClick={() => void run('Preparing the file', () => api.export(request), (r) => { save(file, type, typeof r[key] === 'string' ? r[key] : JSON.stringify(r[key], null, 2)); announce(`${label} downloaded.`) })}>{label}</button>
            ))}</div>
          </section>
          <section aria-labelledby="limits-h" className="text-sm text-muted">
            <h2 id="limits-h" className="!text-sm text-ink">What these results do not show</h2>
            <ul className="mt-1 max-w-3xl list-disc space-y-1 pl-5">{audit.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </section>
        </>
      )}
    </div>
  )
}
