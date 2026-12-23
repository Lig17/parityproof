import type { Example } from '../api'

export function ExamplesPage({ examples, onOpen }: { examples: Example[]; onOpen: (e: Example) => void }) {
  return (
    <div className="max-w-3xl space-y-6">
      <header><h1 tabIndex={-1}>Examples</h1><p className="mt-1 text-muted">Each example opens in the audit workspace. Results are computed when you run the check.</p></header>
      <ul className="divide-y divide-line border-y border-line">
        {examples.map((e) => (
          <li key={e.id} className="flex flex-wrap items-center justify-between gap-4 py-5">
            <div className="min-w-0 flex-1 basis-72"><h2>{e.title}</h2><p>{e.summary}</p><p className="hint mt-1">{e.teaches}</p></div>
            <button type="button" className="btn" onClick={() => onOpen(e)}>Open{' '}<span className="sr-only">{e.title}</span></button>
          </li>
        ))}
      </ul>
    </div>
  )
}
