import type { Constraint, Dataset, Task } from './api'

export const OPS: Record<string, string> = { '>': 'more than', '>=': 'at least', '<': 'less than', '<=': 'at most' }
export const DIRECTIONS = ['increasing', 'decreasing', 'constant', 'nondecreasing', 'nonincreasing']
export const KINDS: Record<string, string> = { max: 'highest', min: 'lowest' }

/** Which inputs each constraint type needs. Mirrors the server's allowlisted schema. */
export const CONSTRAINT_FIELDS: Record<string, { label: string; fields: string[] }> = {
  exact: { label: 'Exact value', fields: ['entity', 'value'] },
  rounded: { label: 'Rounded value', fields: ['entity', 'value', 'increment'] },
  bound: { label: 'Limit for one category', fields: ['entity', 'op', 'value'] },
  all_bound: { label: 'Limit for every category', fields: ['op', 'value'] },
  count_threshold: { label: 'Number of categories past a limit', fields: ['count', 'op', 'value'] },
  total: { label: 'Total', fields: ['value'] },
  compare: { label: 'Comparison', fields: ['left', 'op', 'right'] },
  equal: { label: 'Equal values', fields: ['left', 'right'] },
  difference: { label: 'Difference', fields: ['left', 'right', 'value', 'absolute'] },
  unique_extreme: { label: 'Single highest or lowest', fields: ['kind', 'entity'] },
  tied_extreme: { label: 'Tie for highest or lowest', fields: ['kind', 'entities'] },
  extreme_value: { label: 'Highest or lowest value', fields: ['kind', 'value'] },
  trend: { label: 'Trend', fields: ['direction'] },
  rank: { label: 'Position in the ranking', fields: ['kind', 'rank', 'entity'] },
  leading_set: { label: 'Group at one end', fields: ['kind', 'entities'] },
  sequence_trend: { label: 'Trend across named categories', fields: ['direction', 'entities'] },
  min_count: { label: 'At least this many past a limit', fields: ['count', 'op', 'value'] },
}

export function describe(c: Constraint): string {
  const f = c as unknown as Record<string, string>
  switch (c.type) {
    case 'exact': return `${f.entity} = ${f.value}`
    case 'rounded': return `${f.entity} is ${f.value} to the nearest ${f.increment}`
    case 'bound': return `${f.entity} is ${OPS[f.op]} ${f.value}`
    case 'all_bound': return `Every category is ${OPS[f.op]} ${f.value}`
    case 'count_threshold': return `Exactly ${f.count} categories are ${OPS[f.op]} ${f.value}`
    case 'total': return `All values add up to ${f.value}`
    case 'compare': return `${f.left} ${f.op} ${f.right}`
    case 'equal': return `${f.left} = ${f.right}`
    case 'difference': return c.absolute
      ? `${f.left} and ${f.right} differ by ${f.value}, direction not stated`
      : `${f.left} \u2212 ${f.right} = ${f.value}`
    case 'unique_extreme': return `${f.entity} alone is the ${KINDS[f.kind]}`
    case 'tied_extreme': return `${(c.entities as string[]).join(' and ')} tie for the ${KINDS[f.kind]}`
    case 'extreme_value': return `The ${KINDS[f.kind]} value is ${f.value}`
    case 'trend': return `Values are ${f.direction} in order`
    case 'rank': return `${f.entity} is number ${f.rank} from the ${KINDS[f.kind]}, with no tie`
    case 'leading_set': return `${(c.entities as string[]).join(', ')} are each ${f.kind === 'max' ? 'above' : 'below'} all other categories`
    case 'sequence_trend': return `Values are ${f.direction} along ${(c.entities as string[]).join(' \u2192 ')}`
    case 'min_count': return `At least ${f.count} categories are ${OPS[f.op]} ${f.value}`
    default: return c.type
  }
}

export const TASKS: Record<string, string> = {
  maximum: 'Which is highest?', minimum: 'Which is lowest?', lookup: 'What is the value of\u2026?',
  ordering: 'How do two compare?', difference: 'What is the difference?', threshold: 'Is it past a limit?',
  trend: 'What is the trend?',
}

export function newTask(type: string, ds: Dataset): Task {
  const [a, b] = ds.points.map((p) => p.name)
  if (type === 'lookup') return { type, entity: a }
  if (type === 'threshold') return { type, entity: a, op: '>', value: ds.points[0].value }
  if (type === 'ordering' || type === 'difference') return { type, left: a, right: b }
  return { type }
}

export const SOURCES: Record<string, string> = {
  alt_text: 'Alt text', long_description: 'Long description', table: 'Table', repair: 'Repair',
}
export const ORIGINS: Record<string, string> = {
  offline_parser: 'offline parser', llm_parser: 'language model', table_reader: 'table reader', user: 'edited by you',
  repair: 'repair',
}
export const REASONS: Record<string, string> = {
  unsupported_semantics: 'Not supported', unresolved_reference: 'Unclear reference', ambiguous_unit: 'Unclear unit',
  ambiguous_quantity: 'Vague quantity', conflicting_interpretations: 'More than one reading', invalid_output: 'Invalid',
  not_covered: 'Not interpreted',
}
/** Swaps the reason code in a server message for plain words. */
export const plainReason = (text: string) => text.replace(/\((\w+)\)/, (all, code) => REASONS[code] ? `(${REASONS[code].toLowerCase()})` : all)

/** Says exactly where text or an image goes, so consent is informed. */
export function sentTo(m: { external?: boolean; destination?: string; privacy?: string }, what: string): string {
  if (m.external === false) return `${what} ${what.includes(' and ') ? 'stay' : 'stays'} on ${m.destination?.replace('a model on ', '') ?? 'this server'}.`
  return [`${what} ${what.includes(' and ') ? 'are' : 'is'} sent to ${m.destination || 'an external service'}.`, m.privacy].filter(Boolean).join(' ')
}

export function tableText(ds: Dataset): string {
  const q = (s: string) => (/[",]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s)
  return [`${q(ds.category_label)},${q(ds.unit ? `Value (${ds.unit})` : 'Value')}`, ...ds.points.map((p) => `${q(p.name)},${p.value}`)].join('\n')
}
