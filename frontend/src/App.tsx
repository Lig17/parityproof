import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type AuditRequest, type Example, type Health } from './api'
import { ErrorBox } from './components/ui'
import { AuditPage } from './pages/AuditPage'
import { ComparePage } from './pages/ComparePage'
import { BenchmarkPage } from './pages/BenchmarkPage'
import { ExamplesPage } from './pages/ExamplesPage'
import { MethodologyPage } from './pages/MethodologyPage'

const PAGES = { audit: 'Audit', challenge: 'Challenge', examples: 'Examples', benchmark: 'Benchmark', methodology: 'Methodology', compare: 'Why it differs' }
type Page = keyof typeof PAGES
const read = (): Page => { const h = location.hash.slice(2); return h in PAGES ? (h as Page) : 'audit' }

const blank = (r: AuditRequest): AuditRequest => ({
  ...r, parse: undefined, representation: { alt_text: '', long_description: '', table: '' }, tasks: [{ type: 'maximum' }, { type: 'minimum' }],
})

export default function App() {
  const [page, setPage] = useState<Page>(read)
  const [examples, setExamples] = useState<Example[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [opened, setOpened] = useState({ example: 0, n: 0 })
  const [message, setMessage] = useState('')
  const first = useRef(true)
  // Each workspace keeps its inputs while the other one is open.
  const [auditWork, setAuditWork] = useState<{ n: number; request: AuditRequest } | null>(null)
  const [challengeWork, setChallengeWork] = useState<AuditRequest | null>(null)
  const keepAudit = useCallback((request: AuditRequest) => setAuditWork({ n: opened.n, request }), [opened.n])
  const announce = useCallback((m: string) => setMessage(m), [])

  useEffect(() => {
    api.examples().then(setExamples, setError)
    api.health().then(setHealth, () => {})
    const go = () => setPage(read())
    addEventListener('hashchange', go)
    return () => removeEventListener('hashchange', go)
  }, [])
  useEffect(() => {
    document.title = `${PAGES[page]} - ParityProof`
    if (first.current) { first.current = false; return }
    scrollTo(0, 0)
    document.querySelector<HTMLElement>('[data-page]:not([hidden]) h1')?.focus()
  }, [page])

  return (
    <>
      <a href="#main" className="skip-link"
        onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to main content</a>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-1 px-4 py-3 sm:px-6">
          <p className="flex items-center gap-2 text-lg font-semibold tracking-tight"><img src="/favicon.svg" alt="" className="size-6" />ParityProof</p>
          <nav aria-label="Primary"><ul className="-mx-2 flex flex-wrap">
            {Object.entries(PAGES).map(([k, label]) => (
              <li key={k}><a href={`#/${k}`} aria-current={page === k ? 'page' : undefined}
                className={`block border-b-2 px-2.5 py-2 text-sm font-medium sm:px-3 ${page === k ? 'border-accent text-accent-dark' : 'border-transparent text-muted hover:text-ink'}`}>{label}</a></li>
            ))}
          </ul></nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <ErrorBox error={error} />
        {!examples && !error && <p role="status">Loading…</p>}
        {examples && page !== 'challenge' && (
          <div data-page hidden={page !== 'audit'}>
            <AuditPage key={opened.n} initial={auditWork?.n === opened.n ? auditWork.request : examples[opened.example].request} onRequest={keepAudit} health={health} announce={announce} />
          </div>
        )}
        {page === 'challenge' && examples && (
          <div data-page><AuditPage challenge initial={challengeWork ?? blank(examples[0].request)} health={health} announce={announce} onRequest={setChallengeWork} /></div>
        )}
        {page === 'examples' && examples && <div data-page><ExamplesPage examples={examples} onOpen={(e) => { setOpened({ example: examples.indexOf(e), n: opened.n + 1 }); setMessage(''); location.hash = '#/audit' }} /></div>}
        {page === 'benchmark' && <div data-page><BenchmarkPage /></div>}
        {page === 'methodology' && <div data-page><MethodologyPage /></div>}
        {page === 'compare' && <div data-page><ComparePage /></div>}
      </main>
      <div aria-live="polite" role="status" className="sr-only">{message}</div>
      <footer className="border-t border-line"><p className="mx-auto max-w-6xl px-4 py-5 text-sm text-muted sm:px-6">Accessibility that can be verified, not merely claimed. Task-specific checks only, not a WCAG conformance result.</p></footer>
    </>
  )
}
