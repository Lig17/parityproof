import { useState } from 'react'
import { api, type Dataset, type Domain, type Health } from '../api'
import { sentTo } from '../language'
import { Chart } from './Chart'
import { Check, ErrorBox, Input, Select, Spinner } from './ui'

const PROVENANCE = { csv: 'Loaded from CSV', json: 'Loaded from JSON', manual: 'Entered by hand', image: 'Read from an image', example: 'Built-in example' }

export function DataEditor({ dataset, domain, onChange, health, announce }: {
  dataset: Dataset; domain: Domain; health: Health | null
  onChange: (d: Dataset, v: Domain) => void; announce: (m: string) => void
}) {
  const [error, setError] = useState<unknown>(null)
  const [notes, setNotes] = useState('')
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const edit = (patch: Partial<Dataset>) => onChange({ ...dataset, provenance: dataset.provenance === 'image' ? 'image' : 'manual', ...patch }, { ...domain, unit: patch.unit ?? domain.unit })
  const setPoint = (i: number, patch: object) => edit({ points: dataset.points.map((p, j) => (j === i ? { ...p, ...patch } : p)) })

  async function load(file: File | undefined, image: boolean) {
    if (!file) return
    setError(null); setNotes(''); setBusy(true)
    if (image) announce('Reading the chart image…')
    try {
      if (file.size > (image ? 5e6 : 5e5)) throw new Error(`That file is too large. The limit is ${image ? '5 MB' : '500 KB'}.`)
      if (image) {
        const r = await api.extract(file)
        onChange(r.dataset, r.suggested_domain)
        setNotes(r.notes)
        announce('Values read from the image. Check them before continuing.')
      } else {
        const r = await api.validate(/\.json$/i.test(file.name) ? 'json' : 'csv', await file.text())
        onChange(r.dataset, r.suggested_domain)
        announce(`Loaded ${r.dataset.points.length} rows. Check the allowed values.`)
      }
    } catch (e) { setError(e) } finally { setBusy(false) }
  }

  const plottable = dataset.points.every((p) => p.value.trim() !== '' && Number.isFinite(Number(p.value)))
  return (
    <section className="panel space-y-4" aria-labelledby="data-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="data-h">Chart</h2>
        <span className="hint">{PROVENANCE[dataset.provenance]}</span>
      </div>
      <figure>
        <figcaption className="text-sm font-medium">{dataset.title || 'Untitled chart'}</figcaption>
        {plottable ? <Chart dataset={dataset} name={dataset.title} /> : <p className="hint py-16 text-center">Enter a number for every category to draw the chart.</p>}
      </figure>

      {dataset.confirmed === false && (
        <div className="rounded-md border border-orange-700 bg-orange-50 p-3">
          <p className="text-sm font-medium">A model read these names and values from an image. Some may be wrong or invented.</p>
          <p className="mt-1 text-sm">No check runs until you confirm them.</p>
          {notes && <p className="mt-1 text-sm">{notes}</p>}
          <Check label="I have checked every name and value against the chart" checked={false} onChange={() => edit({ confirmed: true })} />
        </div>
      )}
      <ErrorBox error={error} />

      <div className="overflow-x-auto">
        <table className="data">
          <caption>Source data</caption>
          <thead><tr><th scope="col">{dataset.category_label}</th><th scope="col">Value{dataset.unit && ` (${dataset.unit})`}</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {dataset.points.map((p, i) => (
              <tr key={i}>
                <td className="!px-1"><Input hideLabel label={`Name, row ${i + 1}`} value={p.name} onChange={(name) => setPoint(i, { name })} /></td>
                <td className="!px-1"><Input hideLabel label={`Value, row ${i + 1}`} inputMode="decimal" value={p.value} onChange={(value) => setPoint(i, { value })} /></td>
                <td className="!px-1 w-20"><button type="button" className="btn-text mt-1" disabled={dataset.points.length < 3} onClick={() => edit({ points: dataset.points.filter((_, j) => j !== i) })}>Remove{' '}<span className="sr-only">row {i + 1}</span></button></td>
              </tr>
            ))}
          </tbody>
        </table>
        <button type="button" className="btn mt-2" disabled={dataset.points.length >= 30} onClick={() => edit({ points: [...dataset.points, { name: `Item ${dataset.points.length + 1}`, value: domain.minimum }] })}>Add row</button>
      </div>

      <fieldset className="min-w-0">
        <legend className="text-sm font-semibold">Allowed values</legend>
        <p className="hint mb-2">Alternatives are only searched for within this range, so it affects every result.</p>
        <div className="grid grid-cols-3 gap-3">
          <Input label="Minimum" inputMode="decimal" value={domain.minimum} onChange={(minimum) => onChange(dataset, { ...domain, minimum })} />
          <Input label="Maximum" inputMode="decimal" value={domain.maximum} onChange={(maximum) => onChange(dataset, { ...domain, maximum })} />
          <Input label="Step" inputMode="decimal" value={domain.step} onChange={(step) => onChange(dataset, { ...domain, step })} />
        </div>
      </fieldset>

      <details>
        <summary className="cursor-pointer text-sm font-medium">Chart details</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Input label="Title" value={dataset.title} onChange={(title) => edit({ title })} />
          <Select label="Chart type" value={dataset.chart_type} onChange={(v) => edit({ chart_type: v as Dataset['chart_type'] })} options={[['bar', 'Bar'], ['line', 'Line, ordered categories']]} />
          <Input label="Unit" value={dataset.unit} onChange={(unit) => edit({ unit })} />
          <Input label="Category label" value={dataset.category_label} onChange={(category_label) => edit({ category_label })} />
        </div>
      </details>

      <details>
        <summary className="cursor-pointer text-sm font-medium">Load a file</summary>
        <div className="mt-3 space-y-4">
          <label className="block"><span className="label">CSV or JSON data</span>
            <input type="file" accept=".csv,.json,text/csv,application/json" disabled={busy} className="field" onChange={(e) => { void load(e.target.files?.[0], false); e.target.value = '' }} />
            <span className="hint">Two columns with a header row, such as “Center, Value (kits)”.</span>
          </label>
          {health?.language_model.available ? (
            <div>
              <Check label={`Read a chart image with ${health.language_model.model}. ${sentTo(health.language_model, 'The image')}`} checked={consent} onChange={setConsent} />
              <label className="block"><span className="label">Chart image</span>
                <input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy || !consent} className="field" onChange={(e) => { void load(e.target.files?.[0], true); e.target.value = '' }} />
              </label>
              {busy && consent && <p className="hint flex items-center"><Spinner on />Reading the chart image. A model running on this computer can take one to two minutes.</p>}
            </div>
          ) : <p className="hint">Reading values from a chart image needs a language model. None is set up on this server, so enter the values or load a file.</p>}
        </div>
      </details>
    </section>
  )
}
