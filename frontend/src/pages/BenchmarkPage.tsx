import { useEffect, useState } from 'react'
import { api } from '../api'
import { ErrorBox } from '../components/ui'

type Score = { precision: number | null; recall: number | null; f1: number; support: number }
type System = {
  key: string; name: string; note: string; evaluated: boolean; reason?: string
  metrics?: { macro_f1: number; per_class: Record<string, Score>; false_assurance_rate: number; false_assurance_count: number; not_answerable_count: number; false_assurance_ci95: [number, number]; abstention_rate: number }
  by_tag?: Record<string, { n: number; accuracy: number; abstained: number }>
}
type RepairStats = { cases: number; attempted: number; successful: number; success_rate_of_all: number; median_added_words: number | null }
type Metric = { value: number | null; ci95: [number, number] | null }
type Real = {
  captions: number; labels: Record<string, number>; annotation_status: string
  systems: Record<string, { macro_f1: Metric; coverage: Metric; selective_risk: Metric; false_assurance: Metric; counts: { scored: number; answered: number; answered_wrong: number; false_assurance: number } }>
  reading: { with_claims: number; multi_read: number; multi_any_reading_matches: number }
  solver_vs_oracle: { tasks: number; agree: number }; counterexamples: { found: number; valid_by_oracle_check: number }
}
type Summary = {
  evaluated_cases: number; total_cases: number; labels: Record<string, number>; generated_at: string; dataset_sha256: string
  environment: Record<string, string>; systems: System[]; notes: string[]
  parser: { gold: number; matched: number; precision: number; recall: number; exact_case_match: number }
  witnesses: Record<string, { reported: number; valid: number; l1_equals_exhaustive_minimum: number }>
  repair: Record<string, RepairStats>
  latency_ms: { median: number; p95: number; median_when_solver_ran: number; p95_when_solver_ran: number; scope: string }
  real: null | Real
  live: null | (Real & { language_model: { model: string; per_system: Record<string, { seconds: { median: number } | null; usd: number }> } })
  external: null | { evaluated_captions: number; caption_status_for_maximum: Record<string, number>; abstention_rate: number; table_control: { tasks: number; statuses: Record<string, number> }; selection: string }
}

const pct = (v: number | null | undefined) => (v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`)
const f = (v: number | null | undefined) => (v == null ? 'n/a' : v.toFixed(3))
const TAGS: Record<string, string> = {
  multi_fact_inference: 'Answer needs several statements combined', held_out_paraphrase: 'Contains an unseen paraphrase',
  table_resolves_text: 'Table fills a gap in the text', stated_tie: 'States a tie', rounded_statement: 'States a rounded value',
  negative_values: 'Negative values', decimal_values: 'Decimal values', partial_table: 'Incomplete table', mixed_true_and_false: 'Mixes true and false statements',
}

const REAL: [string, string][] = [
  ['presence', 'Text is present'], ['keywords', 'Keyword coverage'], ['strict', 'Strict offline parser + solver'], ['single', 'Wider offline reader, first reading only'],
  ['multi', 'Wider offline reader, all readings'], ['annotated', 'Annotated claims + solver'], ['llm_qa', 'Language model alone'],
  ['llm_single', 'Language model, one reading + solver'],
  ['llm_multi_first_only', 'Language model, first of several readings + solver'], ['llm_multi', 'Language model, all readings + solver'],
]
/** Repeats the number beside it, so it is hidden from screen readers. */
const Bar = ({ v }: { v: number | null }) => <span aria-hidden="true" className="mt-1 block h-1.5 w-24 rounded-sm bg-line"><span className="block h-full rounded-sm bg-accent" style={{ width: `${(v ?? 0) * 100}%` }} /></span>
const range = (m: Metric) => (m.value == null ? 'n/a' : <>{pct(m.value)}{m.ci95 && <><br /><span className="hint whitespace-nowrap">{pct(m.ci95[0])} to {pct(m.ci95[1])}</span></>}</>)

function SystemsTable({ of, caption }: { of: Real; caption: string }) {
  return (
    <table className="data">
      <caption>{caption}</caption>
      <thead><tr><th scope="col">System</th><th scope="col">Macro-F1</th><th scope="col">Answered</th><th scope="col">Wrong when answered</th><th scope="col">False assurance</th></tr></thead>
      <tbody>{REAL.filter(([k]) => of.systems[k]).map(([k, name]) => { const s = of.systems[k]; return (
        <tr key={k}><th scope="row" className="!font-medium">{name}</th><td>{f(s.macro_f1.value)}<Bar v={s.macro_f1.value} /></td><td>{range(s.coverage)}</td>
          <td>{s.counts.answered_wrong} of {s.counts.answered}<br /><span className="text-muted">{range(s.selective_risk)}</span></td><td>{range(s.false_assurance)}</td></tr>) })}</tbody>
    </table>
  )
}

function RealCaptions({ r, live }: { r: Real; live: Summary['live'] }) {
  const m = r.systems.multi, lm = live?.systems.llm_multi, qa = live?.systems.llm_qa
  return (
    <section className="space-y-3" aria-labelledby="rc-h">
      <div className="max-w-3xl"><h2 id="rc-h">Real captions, written by people</h2>
        <p>{r.captions} held-out VisText captions, four questions each. The offline reader understood only {r.reading.multi_read} of {r.reading.with_claims} sentences that make a claim, so it answered {m.counts.answered} of {m.counts.scored} scored questions and got {m.counts.answered_wrong} of those wrong.
          Given the annotated claims, the solver agreed with a separate integer-programming check on {r.solver_vs_oracle.agree} of {r.solver_vs_oracle.tasks} questions, and {r.counterexamples.valid_by_oracle_check} of {r.counterexamples.found} counterexamples were valid. Reading the text is the weak point, not the solving.</p></div>
      <div className="panel overflow-x-auto"><SystemsTable of={r} caption={`Real captions, ${m.counts.scored} scored questions, with 95% intervals`} />
        <p className="hint mt-3">“Annotated claims” starts from hand-entered meanings, so it measures the solver and not reading ability. Its unanswered questions come from captions with claims the system cannot express.
          {' '}{r.labels.unclear} further questions were excluded because such a claim could affect them. Annotations are {r.annotation_status.replace('AI-drafted;', 'AI-drafted and')}.</p></div>
      {live && lm && qa && <>
        <div className="max-w-3xl"><h3>With a live language model: a small, provisional test</h3>
          <p>A free 4B model on a laptop read {live.captions} of these captions, drawn at random. Its reader was frozen beforehand. Answering alone, it got {qa.counts.answered_wrong} of {qa.counts.scored} questions wrong and falsely said “determined” {qa.counts.false_assurance} times.
            Its readings plus the solver answered {lm.counts.answered}, got {lm.counts.answered_wrong} of those wrong, and never gave false assurance.</p></div>
        <div className="panel overflow-x-auto"><SystemsTable of={live} caption={`Every system on the same ${live.captions} captions, ${qa.counts.scored} scored questions`} />
          <p className="hint mt-3">Far too few captions to rank systems: the intervals are wide. The other {r.captions - live.captions} captions were not run because the computer ran out of memory.
            {' '}Using all readings gave the same scores as using the first. Here no person confirmed the readings, which the app always requires. Median time was {Math.round(live.language_model.per_system.llm_multi.seconds?.median ?? 0)} seconds per caption.</p></div>
      </>}
    </section>
  )
}

export function BenchmarkPage() {
  const [data, setData] = useState<Summary | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => { api.benchmark<Summary>().then(setData, setError) }, [])
  const full = data?.systems.find((s) => s.key === 'full')
  const parserOnly = data?.systems.find((s) => s.key === 'parser_only')
  return (
    <div className="space-y-8">
      <header className="max-w-3xl"><h1 tabIndex={-1}>Benchmark</h1>
        <p className="mt-1 text-muted">Saved results on captions written by people, and on synthetic cases. Both were labelled without the production solver.</p></header>
      <ErrorBox error={error} />
      {!data && !error && <p role="status">Loading results…</p>}
      {data && full?.metrics && (
        <>
          {data.real && <RealCaptions r={data.real} live={data.live} />}
          {data.external && (
            <section className="max-w-3xl border-l-4 border-orange-700 pl-4" aria-labelledby="real-h">
              <h2 id="real-h">The strict parser on all usable VisText captions</h2>
              <p>It gave no verdict on {data.external.caption_status_for_maximum.UNVERIFIED ?? 0} of {data.external.evaluated_captions} human-written VisText captions ({pct(data.external.abstention_rate)}).
                With a complete table built from the same charts, {data.external.table_control.statuses.DETERMINED ?? 0} of {data.external.table_control.tasks} questions were determined.</p>
            </section>
          )}
          <div className="max-w-3xl"><h2>Synthetic cases</h2>
          <p>
            On {data.evaluated_cases} held-out synthetic cases, the full system wrongly said “answerable” in {full.metrics.false_assurance_count} of {full.metrics.not_answerable_count} cases
            where it should not have (95% interval {pct(full.metrics.false_assurance_ci95[0])} to {pct(full.metrics.false_assurance_ci95[1])}). It gave no verdict on {pct(full.metrics.abstention_rate)} of cases.
          </p>
          </div>
          <section className="panel overflow-x-auto"><table className="data">
            <caption>System comparison, {data.evaluated_cases} cases</caption>
            <thead><tr><th scope="col">System</th><th scope="col">Macro-F1</th><th scope="col">False assurance</th><th scope="col">No verdict</th></tr></thead>
            <tbody>{data.systems.map((s) => (
              <tr key={s.key}><th scope="row"><span className="font-medium">{s.name}</span><br /><span className="hint">{s.note}</span></th>
                {s.metrics ? <><td>{f(s.metrics.macro_f1)}<Bar v={s.metrics.macro_f1} /></td><td>{pct(s.metrics.false_assurance_rate)}</td><td>{pct(s.metrics.abstention_rate)}</td></>
                  : <td colSpan={3}>Not evaluated. <span className="hint">{s.reason}</span></td>}</tr>
            ))}</tbody>
          </table><p className="hint mt-3">False assurance is how often a system says “answerable” when the text is ambiguous or false. Lower is better.</p></section>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <section className="panel overflow-x-auto"><table className="data">
              <caption>Full system by class</caption>
              <thead><tr><th scope="col">Class</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">F1</th><th scope="col">Cases</th></tr></thead>
              <tbody>{Object.entries(full.metrics.per_class).map(([k, c]) => <tr key={k}><th scope="row" className="capitalize">{k}</th><td>{f(c.precision)}</td><td>{f(c.recall)}</td><td>{f(c.f1)}</td><td>{c.support}</td></tr>)}</tbody>
            </table><p className="hint mt-3">Cases with no verdict lower recall.</p></section>
            <section className="panel overflow-x-auto"><table className="data">
              <caption>Accuracy by case type</caption>
              <thead><tr><th scope="col">Case type</th><th scope="col">Cases</th><th scope="col">Full</th><th scope="col">Parser only</th></tr></thead>
              <tbody>{Object.entries(TAGS).filter(([k]) => full.by_tag?.[k]).map(([k, label]) => <tr key={k}><th scope="row">{label}</th><td>{full.by_tag![k].n}</td><td>{pct(full.by_tag![k].accuracy)}</td><td>{pct(parserOnly?.by_tag?.[k]?.accuracy)}</td></tr>)}</tbody>
            </table></section>
          </div>

          <section className="panel overflow-x-auto"><table className="data">
            <caption>Component results</caption>
            <thead><tr><th scope="col">Measure</th><th scope="col">Result</th></tr></thead>
            <tbody>
              <tr><th scope="row">Valid counterexamples, full system</th><td>{data.witnesses.full.valid} of {data.witnesses.full.reported}</td></tr>
              <tr><th scope="row">Counterexamples at the true minimum distance</th><td>{data.witnesses.full.l1_equals_exhaustive_minimum} of {data.witnesses.full.reported}</td></tr>
              <tr><th scope="row">Parsed constraints that are correct</th><td>{pct(data.parser.precision)}</td></tr>
              <tr><th scope="row">Stated constraints recovered</th><td>{data.parser.matched} of {data.parser.gold} ({pct(data.parser.recall)})</td></tr>
              {Object.entries(data.repair).map(([k, r]) => <tr key={k}><th scope="row">Repairs that work, {k} cases</th><td>{r.successful} of {r.attempted} attempted; {r.cases - r.attempted} of {r.cases} blocked by uninterpreted text. Median {r.median_added_words ?? 0} words added.</td></tr>)}
              <tr><th scope="row">Time per check when the solver ran</th><td>Median {data.latency_ms.median_when_solver_ran} ms, 95th percentile {data.latency_ms.p95_when_solver_ran} ms</td></tr>
              <tr><th scope="row">Time per check, all cases</th><td>Median {data.latency_ms.median} ms, 95th percentile {data.latency_ms.p95} ms</td></tr>
            </tbody>
          </table></section>

          <section className="max-w-3xl text-sm text-muted" aria-labelledby="notes-h"><h2 id="notes-h" className="!text-sm text-ink">Reading these numbers</h2>
            <ul className="mt-1 list-disc space-y-1 pl-5">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
            <p className="mt-3 break-all">Generated {data.generated_at} with Z3 {data.environment.z3}. Dataset SHA-256 {data.dataset_sha256}.</p></section>
        </>
      )}
    </div>
  )
}
