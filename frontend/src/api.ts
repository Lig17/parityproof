export type Point = { name: string; value: string }
export type Dataset = {
  title: string; chart_type: 'bar' | 'line'; unit: string; category_label: string
  points: Point[]; provenance: 'csv' | 'json' | 'manual' | 'image' | 'example'; confirmed?: boolean
}
export type Domain = { minimum: string; maximum: string; step: string; unit: string }
export type Representation = { alt_text: string; long_description: string; table: string }
export type Span = { source: string; start: number; end: number; text: string }
export type Constraint = { id: string; type: string; span: Span; origin: string; [key: string]: unknown }
export type Unresolved = { span: Span; reason: string; detail: string }
export type Parse = {
  method: 'offline' | 'llm'; model: string | null; constraints: Constraint[]; unresolved: Unresolved[]
  descriptive: Span[]; dismissed: Span[]; warnings: string[]; confirmed: boolean
}
export type Task = { id?: string; type: string; entity?: string; left?: string; right?: string; op?: string; value?: string }
export type Answer = { kind: string; entities: string[]; value: string; text: string }
export type Status = 'DETERMINED' | 'AMBIGUOUS' | 'CONTRADICTED' | 'UNVERIFIED'
export type Witness = {
  values: Point[]; changed: string[]; l1_distance: string; minimality: 'proven' | 'not_established'
  minimality_scope: string; l1_lower_bound: string; tie_break: string; answer: Answer
  verification: { valid: boolean; verifier: string; checks: { name: string; passed: boolean; detail: string }[] }
}
export type Result = {
  task: Task; question: string; status: Status; solver_status: string; original_answer: Answer
  explanation: string; reasons: string[]; violated: Constraint[]; witness: Witness | null; elapsed_ms: number
}
export type Options = { tolerance: string; prefer_unique_alternative: boolean }
export type AuditRequest = {
  dataset: Dataset; domain: Domain; representation: Representation; tasks: Task[]; options: Options; parse?: Parse
}
export type Audit = AuditRequest & { parse: Parse; results: Result[]; limitations: string[]; solver: string }
export type Repair = {
  status: 'not_needed' | 'repaired' | 'partial' | 'blocked'; message: string
  additions: { text: string; supporting_data: Point[]; resolves: string[]; jointly_resolves: string[]; words: number }[]
  corrections: { source: string; original: string; action: string; replacement: string; reason: string }[]
  proposed: Representation; before: Result[]; after: Result[]; selection_method: string
  added_words: number; table_recommended: boolean; table_reason: string; scope_note: string
}
export type Reading = { label: string; constraints: Constraint[]; assumptions: string[] }
export type Sentence = { span: Span; readings: Reading[]; descriptive: boolean; dismissed: boolean; reason: string | null; detail: string }
export type ReadingSet = { method: 'offline' | 'llm'; model: string | null; sentences: Sentence[]; warnings: string[]; confirmed: boolean }
export type Finding =
  | 'ROBUSTLY_DETERMINED' | 'ROBUSTLY_AMBIGUOUS' | 'ROBUSTLY_CONTRADICTED' | 'INTERPRETATION_DEPENDENT' | 'CONDITIONALLY_DETERMINED' | 'UNVERIFIED'
export type Interpretation = { id: string; choices: number[]; labels: string[]; constraints: Constraint[]; result: Result }
export type RobustResult = {
  task: Task; question: string; finding: Finding; explanation: string; original_answer: Answer; reasons: string[]; interpretations: Interpretation[]
}
export type Robust = { readings: ReadingSet; results: RobustResult[]; combinations: number; limitations: string[]; solver: string }
export type RobustRequest = Omit<AuditRequest, 'parse'> & { readings?: ReadingSet }
export type Example = { id: string; title: string; summary: string; teaches: string; request: AuditRequest }
export type Health = { language_model: { available: boolean; model: string | null; external?: boolean; destination?: string; privacy?: string }; solver: string; version: string }
export type Exported = {
  html_table: string; description: string; record: unknown; source_csv: string; counterexamples_csv: string
}

export class ApiError extends Error {
  details: string[]
  constructor(message: string, details: string[] = []) {
    super(message)
    this.details = details
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError('The ParityProof server could not be reached. Check that it is running, then try again.')
  }
  const body = await res.json().catch(() => null)
  if (!res.ok || body === null) {
    throw new ApiError(body?.error?.message ?? `The server returned an unexpected response (${res.status}).`, body?.error?.details)
  }
  return body as T
}

const post = <T>(path: string, body: unknown) =>
  call<T>(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => call<Health>('/health'),
  examples: () => call<Example[]>('/examples'),
  benchmark: <T>() => call<T>('/benchmark/results'),
  audit: (r: AuditRequest) => post<Audit>('/audit', r),
  repair: (r: AuditRequest) => post<Repair>('/repair', r),
  export: (r: AuditRequest) => post<Exported>('/export', r),
  robust: (r: RobustRequest) => post<Robust>('/robust', r),
  robustRecord: (r: RobustRequest) => post<unknown>('/robust/record', r),
  readWithModel: (dataset: Dataset, representation: Representation) =>
    post<ReadingSet>('/interpretations', { dataset, representation, method: 'llm', consent_external: true }),
  parseWithModel: (dataset: Dataset, representation: Representation) =>
    post<Parse>('/constraints/parse', { dataset, representation, method: 'llm', consent_external: true }),
  validate: (format: 'csv' | 'json', content: string) =>
    post<{ dataset: Dataset; suggested_domain: Domain }>('/datasets/validate', { format, content }),
  extract: (file: File) => {
    const form = new FormData()
    form.append('image', file)
    form.append('consent_external', 'true')
    return call<{ dataset: Dataset; suggested_domain: Domain; notes: string }>('/chart/extract', { method: 'POST', body: form })
  },
}
