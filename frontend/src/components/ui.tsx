import type { ReactNode } from 'react'
import { ApiError, type Finding, type Status } from '../api'

const STATUS: Record<Status | Finding, { icon: string; label: string; className: string }> = {
  DETERMINED: { icon: '\u2713', label: 'Determined', className: 'border-accent bg-accent-soft text-accent-dark' },
  AMBIGUOUS: { icon: '!', label: 'Ambiguous', className: 'border-orange-700 bg-orange-50 text-orange-900' },
  CONTRADICTED: { icon: '\u2715', label: 'Contradicted', className: 'border-red-700 bg-red-50 text-red-900' },
  ROBUSTLY_DETERMINED: { icon: '\u2713', label: 'Determined under every reading', className: 'border-accent bg-accent-soft text-accent-dark' },
  CONDITIONALLY_DETERMINED: { icon: '\u2713?', label: 'Determined, if the unread text is true', className: 'border-slate-500 bg-slate-100 text-slate-800' },
  ROBUSTLY_AMBIGUOUS: { icon: '!', label: 'Ambiguous under every reading', className: 'border-orange-700 bg-orange-50 text-orange-900' },
  ROBUSTLY_CONTRADICTED: { icon: '\u2715', label: 'Contradicted under every reading', className: 'border-red-700 bg-red-50 text-red-900' },
  INTERPRETATION_DEPENDENT: { icon: '\u2194', label: 'Depends on the reading', className: 'border-orange-700 bg-white text-orange-900' },
  UNVERIFIED: { icon: '?', label: 'Unverified', className: 'border-slate-500 bg-slate-100 text-slate-800' },
}

export function StatusBadge({ status }: { status: Status | Finding }) {
  const s = STATUS[status]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-sm font-semibold ${s.className}`}>
      <span aria-hidden="true">{s.icon}</span>{s.label}
    </span>
  )
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null
  const details = error instanceof ApiError ? error.details : []
  return (
    <div role="alert" className="rounded-md border border-red-700 bg-red-50 p-3 text-sm text-red-900">
      <p className="font-medium">{error instanceof Error ? error.message : 'Something went wrong.'}</p>
      {details.length > 0 && <ul className="mt-1 list-disc pl-5">{details.map((d) => <li key={d}>{d}</li>)}</ul>}
    </div>
  )
}

/** Visual only. Progress is spoken once, by the page's live region, so the button's name stays the same. */
export function Spinner({ on }: { on: boolean }) {
  return on ? <span aria-hidden="true" className="mr-2 size-4 animate-spin rounded-full border-2 border-current border-t-transparent" /> : null
}

export function Select({ label, value, onChange, options, hideLabel }: {
  label: string; value: string; onChange: (v: string) => void; options: [string, string][]; hideLabel?: boolean
}) {
  return (
    <label className="block min-w-0">
      <span className={hideLabel ? 'sr-only' : 'label'}>{label}</span>
      <select className="field" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </label>
  )
}

export function Input({ label, value, onChange, hideLabel, inputMode }: {
  label: string; value: string; onChange: (v: string) => void; hideLabel?: boolean; inputMode?: 'decimal'
}) {
  return (
    <label className="block min-w-0">
      <span className={hideLabel ? 'sr-only' : 'label'}>{label}</span>
      <input className="field num" value={value} inputMode={inputMode} autoComplete="off" onChange={(e) => onChange(e.target.value)} />
    </label>
  )
}

export function Check({ label, checked, onChange }: { label: ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-start gap-2 py-1 text-sm">
      <input type="checkbox" className="mt-0.5 size-4 accent-accent" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  )
}
