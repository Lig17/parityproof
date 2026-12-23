import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import scenarios from '../../../examples/scenarios.json'
import App from '../App'
import { sharedRange } from '../components/Chart'
import { CONSTRAINT_FIELDS, describe as say, sentTo, tableText } from '../language'
import type { Constraint, Dataset } from '../api'

const health = { language_model: { available: false, model: null }, solver: 'Z3', version: '0' }
type Reply = { status?: number; body: unknown } | Error | Promise<never>
function serve(routes: Record<string, Reply>) {
  const spy = vi.fn(async (url: string, _init?: RequestInit) => {
    const r = await ({ '/api/examples': { body: scenarios }, '/api/health': { body: health }, ...routes } as Record<string, Reply>)[url]
    if (!r) throw new Error(`unexpected request ${url}`)
    if (r instanceof Error) throw r
    return new Response(JSON.stringify(r.body), { status: r.status ?? 200 })
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
const result = (over = {}) => ({
  task: { id: 't1', type: 'maximum' }, question: 'Which center has the highest value?', status: 'UNVERIFIED', solver_status: 'not_run',
  original_answer: { kind: 'entities', entities: ['Center A'], value: '', text: 'Center A' }, explanation: 'No conclusion.', reasons: [], violated: [], witness: null, elapsed_ms: 1, ...over,
})
const span = { source: 'alt_text', start: 0, end: 13, text: 'It went well.' }
const audit = (over = {}) => ({
  ...scenarios[0].request, solver: 'Z3', limitations: ['A limit.'], results: [result()],
  parse: { method: 'offline', model: null, constraints: [], unresolved: [{ span, reason: 'unresolved_reference', detail: 'Pronoun.' }], descriptive: [], dismissed: [], warnings: [], confirmed: false }, ...over,
})
const run = async () => userEvent.click(await screen.findByRole('button', { name: 'Check answers' }))

test('every control has a label and the page has landmarks', async () => {
  serve({})
  render(<App />)
  await screen.findByRole('button', { name: 'Check answers' })
  for (const role of ['textbox', 'combobox', 'checkbox'] as const) for (const el of screen.queryAllByRole(role, { hidden: true })) expect(el).toHaveAccessibleName()
  expect(screen.getByRole('main')).toBeInTheDocument()
  expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /Center A 45, Center B 35, Center C 20/ })).toBeInTheDocument()
})

test('server errors are shown as alerts with details', async () => {
  serve({ '/api/audit': { status: 422, body: { error: { message: 'Source data are outside the declared domain.', details: ['Center A = 450'] } } } })
  render(<App />)
  await run()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('outside the declared domain')
  expect(alert).toHaveTextContent('Center A = 450')
})

test('an unreachable server gives a next step', async () => {
  serve({ '/api/audit': new TypeError('fail') })
  render(<App />)
  await run()
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be reached')
})

test('verdicts are announced, focused and cleared by edits', async () => {
  serve({ '/api/audit': { body: audit() } })
  render(<App />)
  await run()
  const heading = await screen.findByRole('heading', { name: 'Results' })
  await waitFor(() => expect(heading).toHaveFocus())
  expect(screen.getByText(/Check complete. 0 determined/)).toBeInTheDocument()
  expect(screen.getByText('Unverified')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Alt text'), 'x')
  expect(screen.queryByRole('heading', { name: 'Results' })).not.toBeInTheDocument()
})

test('ignoring a sentence sends the reviewed parse', async () => {
  const spy = serve({ '/api/audit': { body: audit() } })
  render(<App />)
  await run()
  await userEvent.click(await screen.findByRole('button', { name: /Ignore It went well/ }))
  const calls = spy.mock.calls.filter(([u]) => u === '/api/audit')
  const sent = JSON.parse(calls[1][1]!.body as string)
  expect(sent.parse.dismissed).toEqual([span])
  expect(sent.parse.unresolved).toEqual([])
})

test('a person can set the meaning of a sentence', async () => {
  const spy = serve({ '/api/audit': { body: audit() } })
  render(<App />)
  await run()
  await userEvent.click(await screen.findByRole('button', { name: /Set meaning/ }))
  await userEvent.selectOptions(screen.getByLabelText('Meaning'), 'unique_extreme')
  await userEvent.click(screen.getByRole('button', { name: 'Save meaning' }))
  const sent = JSON.parse(spy.mock.calls.filter(([u]) => u === '/api/audit')[1][1]!.body as string)
  expect(sent.parse.constraints[0]).toMatchObject({ type: 'unique_extreme', kind: 'max', entity: 'Center A', origin: 'user', span })
})

test('a late response never overwrites newer edits', async () => {
  let release = (_: unknown) => {}
  serve({ '/api/audit': new Promise((r) => { release = r as typeof release }) as Promise<never> })
  render(<App />)
  await run()
  await userEvent.type(screen.getByLabelText('Alt text'), 'x')
  release({ body: audit() })
  await new Promise((r) => setTimeout(r, 30))
  expect(screen.queryByRole('heading', { name: 'Results' })).not.toBeInTheDocument()
})

test('missing benchmark results are not replaced by placeholders', async () => {
  serve({ '/api/benchmark/results': { status: 404, body: { error: { message: 'No saved benchmark results.' } } } })
  render(<App />)
  await userEvent.click(await screen.findByRole('link', { name: 'Benchmark' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No saved benchmark results.')
  expect(screen.queryByRole('table', { name: /System comparison/ })).not.toBeInTheDocument()
})

test('examples open in the audit workspace', async () => {
  serve({})
  render(<App />)
  await userEvent.click(await screen.findByRole('link', { name: 'Examples' }))
  const row = (await screen.findByRole('heading', { name: 'An incomplete trend' })).closest('li')!
  await userEvent.click(within(row).getByRole('button'))
  await waitFor(() => expect(screen.getByLabelText('Long description')).toHaveValue(scenarios[4].request.representation.long_description))
})

test('axes include zero and cover both charts', () => {
  const p = (...v: string[]) => v.map((value, i) => ({ name: `${i}`, value }))
  expect(sharedRange(p('100', '105'))[0]).toBe(0)
  const [lo, hi] = sharedRange(p('45', '35'), p('-8', '90'))
  expect(lo).toBeLessThanOrEqual(-8)
  expect(hi).toBeGreaterThanOrEqual(90)
})

test('language helpers cover every constraint type', () => {
  const base = { span, id: 'c', origin: 'user', entity: 'A', left: 'A', right: 'B', op: '>', kind: 'max', value: '1', increment: '5', count: 2, rank: 2, direction: 'increasing', entities: ['A', 'B'] }
  for (const type of Object.keys(CONSTRAINT_FIELDS)) expect(say({ ...base, type } as Constraint)).not.toMatch(/undefined|^[a-z_]+$/)
  expect(tableText({ category_label: 'C', unit: '', points: [{ name: 'a,"b"', value: '1' }] } as unknown as Dataset)).toBe('C,Value\n"a,""b""",1')
})

const reading = (label: string, c: object, assumptions: string[] = []) => ({ label, assumptions, constraints: [{ id: '', span: spanAB, origin: 'offline_parser', ...c }] })
const spanAB = { source: 'alt_text', start: 0, end: 31, text: 'Center A and Center B are best.' }
const robust = () => {
  const a = reading('top two', { type: 'leading_set', kind: 'max', entities: ['Center A', 'Center B'] })
  const b = reading('a tie', { type: 'tied_extreme', kind: 'max', entities: ['Center A', 'Center B'] })
  const sentence = { span: spanAB, readings: [a, b], descriptive: false, dismissed: false, reason: null, detail: '' }
  return {
    readings: { method: 'offline', model: null, sentences: [sentence], warnings: [], confirmed: false }, combinations: 2, limitations: [], solver: 'Z3',
    results: [{
      task: { id: 't1', type: 'maximum' }, question: 'Which center has the highest value?', finding: 'INTERPRETATION_DEPENDENT', explanation: 'It changes.',
      original_answer: result().original_answer, reasons: [],
      interpretations: [a, b].map((r, i) => ({ id: `i${i}`, choices: [i], labels: [r.label], constraints: r.constraints, result: result({ status: i ? 'CONTRADICTED' : 'DETERMINED' }) })),
    }],
  }
}

test('interpretations are compared and one can be removed', async () => {
  const spy = serve({ '/api/robust': { body: robust() } })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Compare interpretations' }))
  const table = await screen.findByRole('table', { name: /each combination of readings/ })
  expect(within(table).getByText('Depends on the reading')).toBeInTheDocument()
  expect(within(table).getAllByRole('columnheader')).toHaveLength(4)
  await userEvent.click(screen.getByRole('button', { name: /Remove this reading: a tie/ }))
  const sent = JSON.parse(spy.mock.calls.filter(([u]) => u === '/api/robust')[1][1]!.body as string)
  expect(sent.readings.sentences[0].readings.map((r: { label: string }) => r.label)).toEqual(['top two'])
  expect(sent.parse).toBeUndefined()
})

test('a text-only proof states the change and both answers', async () => {
  const w = {
    values: [{ name: 'Center A', value: '35' }, { name: 'Center B', value: '35' }, { name: 'Center C', value: '20' }], changed: ['Center A'], l1_distance: '10',
    minimality: 'proven', minimality_scope: 'on this grid', l1_lower_bound: '10', tie_break: 'complete', answer: { text: 'Tie: Center A, Center B' },
    verification: { valid: true, verifier: 'v', checks: [{ name: 'same_unit', passed: true, detail: '' }] },
  }
  serve({ '/api/audit': { body: audit({ results: [result({ status: 'AMBIGUOUS', witness: w }), result()] }) } })
  render(<App />)
  await run()
  await userEvent.click(screen.getAllByText('Read this result as text')[0])
  expect(screen.getByText(/Center A from 45 to 35/)).toBeInTheDocument()
  expect(screen.getByText(/changed chart answers: Tie: Center A, Center B/)).toBeInTheDocument()
  expect(screen.getByRole('table', { name: /Question coverage: 0 of 2/ })).toBeInTheDocument()
})

test('the challenge workspace starts empty and keeps work between pages', async () => {
  serve({})
  render(<App />)
  await userEvent.click(await screen.findByRole('link', { name: 'Challenge' }))
  const box = await screen.findByLabelText('Alt text')
  expect(box).toHaveValue('')
  await userEvent.type(box, 'Mine')
  await userEvent.click(screen.getByRole('link', { name: 'Why it differs' }))
  await screen.findByRole('heading', { name: 'Why this is different' })
  await userEvent.click(screen.getByRole('link', { name: 'Challenge' }))
  await waitFor(() => expect(screen.getAllByLabelText('Alt text').some((e) => (e as HTMLTextAreaElement).value === 'Mine')).toBe(true))
})

test('consent text names the destination and any reuse of the data', () => {
  expect(sentTo({ external: false, destination: 'a model on the server running ParityProof' }, 'The image')).toBe('The image stays on the server running ParityProof.')
  expect(sentTo({ external: true, destination: 'Google Gemini', privacy: 'People may read it.' }, 'The text')).toBe('The text is sent to Google Gemini. People may read it.')
  expect(sentTo({}, 'The image')).toContain('an external service')
})
