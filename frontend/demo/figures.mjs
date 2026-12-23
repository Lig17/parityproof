// Draws every figure and results table from the saved result files. Nothing is typed in by hand.
//   node demo/figures.mjs        writes SVG, PNG and tables to docs/figures
import { chromium } from '@playwright/test'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../', import.meta.url)), out = `${root}docs/figures/`
const read = (p) => existsSync(root + p) ? JSON.parse(readFileSync(root + p, 'utf8')) : null
const real = read('benchmark/real/results.json'), live = read('benchmark/real/results_llm.json')
const synth = read('benchmark/results/summary.json')
const INK = '#17211f', MUTED = '#566461', LINE = '#d5dcda', TEAL = '#0f766e', ORANGE = '#c2410c', NONE = '#dfe5e3'
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
const text = (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-size="${o.size ?? 15}" fill="${o.fill ?? INK}" font-weight="${o.weight ?? 400}" text-anchor="${o.anchor ?? 'start'}">${esc(s)}</text>`
const svg = (w, h, title, body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(title).replace(/"/g, '&quot;')}" font-family="Inter, 'Segoe UI', 'Noto Sans', Arial, sans-serif"><rect width="${w}" height="${h}" fill="#fff"/>${body}</svg>\n`
const n3 = (v) => v == null ? 'n/a' : v.toFixed(3), pct = (v) => v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`

const NAMES = [
  ['presence', 'Alt text is present'], ['keywords', 'Keyword coverage'], ['strict', 'Strict offline parser + solver'],
  ['multi', 'Wider offline reader + solver'], ['llm_qa', 'Language model alone'], ['llm_single', 'Model, one reading + solver'],
  ['llm_multi_first_only', 'Model, first of several + solver'], ['llm_multi', 'Model, all readings + solver'],
  ['annotated', 'Annotated claims + solver'],
]
const rowsOf = (r) => NAMES.map(([k, name]) => ({ k, name, m: r.systems[k] })).filter((x) => x.m)
const files = {}

// Held-out captions: score with interval, and what happened to every question.
for (const [file, r, title, foot] of [
  ['real-captions', real, 'Real captions: reading is the weak point, not the proof', 'Annotated claims start from hand-entered meanings, so that row measures the solver and not reading.'],
  ...(live ? [['live-model', live, 'Live model: with the solver it answers less and errs less', `Small sample, wide intervals: these rows cannot rank systems. Model: ${live.language_model.model}, local, no person confirming its readings.`]] : [])]) {
  const rows = rowsOf(r)
  const w = 1200, top = 150, step = 48, h = top + rows.length * step + 90, x0 = 330, fw = 330, x1 = 740, bw = 420
  let b = text(40, 46, title, { size: 25, weight: 700 })
    + text(40, 76, `${r.captions} held-out VisText captions. ${r.systems.presence.counts.scored} scored questions. Labels drafted by AI, not yet reviewed by people: provisional.`, { fill: MUTED })
    + text(x0, 122, 'Macro-F1, 95% interval', { weight: 600 }) + text(x1, 122, 'What happened to each question', { weight: 600 })
  for (const t of [0, 0.5, 1]) b += `<line x1="${x0 + t * fw}" x2="${x0 + t * fw}" y1="${top - 12}" y2="${h - 78}" stroke="${LINE}"/>` + text(x0 + t * fw, h - 58, t, { size: 13, fill: MUTED, anchor: 'middle' })
  rows.forEach(({ name, m }, i) => {
    const y = top + i * step + 14, { value, ci95 } = m.macro_f1, c = m.counts, right = c.answered - c.answered_wrong
    b += text(40, y + 5, name) + `<line x1="${x0 + ci95[0] * fw}" x2="${x0 + ci95[1] * fw}" y1="${y}" y2="${y}" stroke="${TEAL}" stroke-width="2"/><circle cx="${x0 + value * fw}" cy="${y}" r="6" fill="${TEAL}" stroke="#fff" stroke-width="2"/>`
      + text(x0 + value * fw, y - 11, value.toFixed(2), { size: 13, anchor: 'middle' })
    let x = x1
    for (const [n, fill, ink] of [[right, TEAL, '#fff'], [c.answered_wrong, ORANGE, '#fff'], [c.scored - c.answered, NONE, INK]]) {
      const len = n / c.scored * bw
      if (len) b += `<rect x="${x}" y="${y - 12}" width="${Math.max(1.5, len - 2)}" height="24" rx="2" fill="${fill}"/>` + (len > 30 ? text(x + len / 2 - 1, y + 5, n, { size: 13, fill: ink, anchor: 'middle' }) : '')
      x += len
    }
  })
  ;[['Correct', TEAL], ['Wrong', ORANGE], ['No verdict given', NONE]].forEach(([s, f], i) => { b += `<rect x="${x1 + i * 110}" y="${h - 69}" width="13" height="13" rx="2" fill="${f}"/>` + text(x1 + 19 + i * 110, h - 58, s, { size: 13 }) })
  b += text(40, h - 20, foot, { size: 13, fill: MUTED })
  files[file] = svg(w, h, 'Score and outcome of each system on held-out real captions; the same numbers are in tables.md', b)
}

{ // Synthetic cases: two measures, two panels.
  const list = synth.systems.filter((s) => s.evaluated), w = 1200, top = 150, step = 50, h = top + list.length * step + 40
  const panels = [['Macro-F1 (higher is better)', 400, (s) => s.metrics.macro_f1, n3, TEAL], ['False assurance (lower is better)', 800, (s) => s.metrics.false_assurance_rate, pct, ORANGE]]
  let b = text(40, 46, 'Synthetic cases: no false assurance, at the cost of staying silent', { size: 25, weight: 700 })
    + text(40, 76, `${synth.evaluated_cases} held-out generated cases, labelled by exhaustive enumeration. The full system gave no verdict in ${pct(synth.systems.find((s) => s.key === 'full')?.metrics.abstention_rate ?? synth.systems.at(-1).metrics.abstention_rate)} of them.`, { fill: MUTED })
  for (const [t, x] of panels) b += text(x, 122, t, { weight: 600 }) + `<line x1="${x}" x2="${x}" y1="${top - 12}" y2="${h - 40}" stroke="${LINE}"/>`
  list.forEach((s, i) => {
    const y = top + i * step + 12
    b += text(40, y + 5, s.name)
    for (const [, x, get, show, fill] of panels) { const v = get(s), len = v * 280; b += (len ? `<path d="M${x} ${y - 10}h${len - 4}q4 0 4 4v12q0 4 -4 4h${4 - len}z" fill="${fill}"/>` : '') + text(x + len + 8, y + 5, show(v), { size: 14 }) }
  })
  files['synthetic-cases'] = svg(w, h, 'Macro-F1 and false assurance on synthetic cases; the same numbers are in tables.md', b)
}

{ // Architecture.
  const box = (x, y, w, h, head, lines, kind = 'code') => {
    const [fill, edge] = { ai: ['#fff7ed', ORANGE], person: ['#fff', INK], code: ['#f0f7f6', TEAL] }[kind]
    return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="${fill}" stroke="${edge}" stroke-width="2"${kind === 'ai' ? ' stroke-dasharray="7 5"' : ''}/>` + text(x + 18, y + 32, head, { weight: 700, size: 17 }) + lines.map((l, i) => text(x + 18, y + 58 + i * 21, l, { size: 14, fill: MUTED })).join('')
  }
  const arrow = (d, label, x, y) => `<path d="${d}" fill="none" stroke="${INK}" stroke-width="2" marker-end="url(#a)"/>` + (label ? text(x, y, label, { size: 13, fill: MUTED }) : '')
  files.architecture = svg(1200, 690, 'ParityProof architecture: text is read into typed constraints, confirmed by a person, solved, independently checked, repaired and exported',
    `<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="${INK}"/></marker></defs>`
    + text(40, 46, 'How ParityProof works', { size: 25, weight: 700 }) + text(40, 74, 'The model may only suggest what a sentence means. Code and people decide everything after that.', { fill: MUTED })
    + box(40, 110, 330, 125, '1. Chart, text and question', ['CSV, JSON, typed or read from an image', 'Alt text, long description, table'], 'person')
    + box(435, 110, 330, 125, '2. Read the sentences', ['Offline parser, or a language model', 'Up to four readings per sentence', 'Never shown the source values'], 'ai')
    + box(830, 110, 330, 125, '3. Check the reading', ['Quotes, names, numbers and scale', '17 constraint types, no free code', 'Doubt means "not understood"'])
    + box(830, 300, 330, 125, '4. A person confirms', ['Model readings and image values', 'wait here until someone agrees'], 'person')
    + box(435, 300, 330, 125, '5. Z3 searches', ['Is there another chart that fits', 'the text but changes the answer?', 'Finds the smallest change'])
    + box(40, 300, 330, 125, '6. Independent check', ['A separate exact evaluator tests', 'every counterexample', 'No Z3 in this step'])
    + box(40, 490, 330, 125, '7. Verdict', ['Determined, ambiguous, contradicted', 'or unverified, for each reading'])
    + box(435, 490, 330, 125, '8. True repair', ['Shortest true addition found', 'Read again and solved again'])
    + box(830, 490, 330, 125, '9. Proof record', ['Text, data and counterexample', 'Can be rechecked without the solver'])
    + arrow('M370 172H433') + arrow('M765 172H828') + arrow('M995 235V298') + arrow('M830 362H767') + arrow('M435 362H372') + arrow('M205 425V488') + arrow('M370 552H433') + arrow('M765 552H828') + arrow('M600 490V427', 'check again', 612, 463)
    + `<rect x="40" y="648" width="16" height="16" rx="3" fill="#f0f7f6" stroke="${TEAL}" stroke-width="2"/>` + text(64, 661, 'Ordinary code', { size: 14 }) + `<rect x="190" y="648" width="16" height="16" rx="3" fill="#fff7ed" stroke="${ORANGE}" stroke-width="2" stroke-dasharray="4 3"/>` + text(214, 661, 'Optional AI', { size: 14 }) + `<rect x="325" y="648" width="16" height="16" rx="3" fill="#fff" stroke="${INK}" stroke-width="2"/>` + text(349, 661, 'A person', { size: 14 }))
}

{ // Cover, 3:2.
  const chart = (x, title, v, hot) => text(x, 372, title, { size: 23, weight: 600 }) + `<line x1="${x}" x2="${x + 450}" y1="660" y2="660" stroke="${INK}" stroke-width="2"/>`
    + v.map((n, i) => `<rect x="${x + 25 + i * 145}" y="${660 - n * 5}" width="110" height="${n * 5}" rx="4" fill="${hot.includes(i) ? ORANGE : TEAL}"/>` + text(x + 80 + i * 145, 648 - n * 5, n, { size: 24, weight: 700, anchor: 'middle' }) + text(x + 80 + i * 145, 690, `Center ${'ABC'[i]}`, { size: 19, anchor: 'middle' })).join('')
  files.cover = svg(1200, 800, 'ParityProof cover: two different charts that fit the same description', `<rect width="1200" height="12" fill="${TEAL}"/>`
    + text(70, 118, 'ParityProof', { size: 68, weight: 800 }) + text(70, 172, 'Does the description give everyone the same information as the chart?', { size: 28, fill: MUTED })
    + `<rect x="70" y="214" width="1060" height="92" rx="8" fill="#f0f7f6"/>` + text(95, 252, 'Alt text: “Three centers received a total of 100 kits. Center C received the fewest.”', { size: 23 }) + text(95, 286, 'Which center received the most?', { size: 23, weight: 700 })
    + chart(70, 'The real chart: A', [45, 35, 20], []) + chart(680, 'Also fits the text: A and B tie', [40, 40, 20], [0, 1])
    + text(600, 755, 'Same words, different answer. ParityProof finds the gap and suggests a true fix.', { size: 25, weight: 600, anchor: 'middle' }))
}

const table = (head, body) => [head, head.map(() => '---'), ...body].map((r) => `| ${r.join(' | ')} |`).join('\n')
const ci = (m, f) => m.value == null ? 'n/a' : `${f(m.value)}${m.ci95 ? ` (${f(m.ci95[0])} to ${f(m.ci95[1])})` : ''}`
const timeOf = (r, k) => { const s = r.language_model.per_system?.[k]?.seconds; return k === 'llm_multi_first_only' ? 'as all readings' : s ? `${s.median} s` : r.latency_ms_per_caption[k] ? `${r.latency_ms_per_caption[k].median} ms` : 'not timed' }
const realTable = (r) => table(['System', 'Macro-F1', 'Answered', 'Wrong when answered', 'No verdict', 'False assurance', 'Median time per caption'], rowsOf(r).map(({ k, name, m }) => [name, ci(m.macro_f1, n3), ci(m.coverage, pct), `${m.counts.answered_wrong} of ${m.counts.answered}`, pct(m.abstention.value), `${m.counts.false_assurance} (${pct(m.false_assurance.value)})`, timeOf(r, k)]))
writeFileSync(`${out}tables.md`, `# Results tables

Written by \`frontend/demo/figures.mjs\` from the saved result files. Ranges are 95% bootstrap intervals over captions. For real captions, labels were drafted by AI and have not been reviewed by people, so those results are provisional.

## Real captions, held out

${real.captions} captions, ${real.systems.presence.counts.scored} scored questions.

${realTable(real)}
${live ? `
## Real captions with a live language model, held out

${live.captions} of the captions above, ${live.systems.presence.counts.scored} scored questions. Every system is scored on the same ones.

${realTable(live)}
` : ''}
## Synthetic cases, held out

${synth.evaluated_cases} generated cases labelled by exhaustive enumeration.

${table(['System', 'Macro-F1', 'No verdict', 'False assurance'], synth.systems.map((s) => s.evaluated ? [s.name, n3(s.metrics.macro_f1), pct(s.metrics.abstention_rate), `${s.metrics.false_assurance_count} of ${s.metrics.not_answerable_count} (${pct(s.metrics.false_assurance_rate)})`] : [s.name, 'not evaluated', '', '']))}
`)
const browser = await chromium.launch({ channel: 'chrome' }), page = await browser.newPage({ deviceScaleFactor: 2 })
for (const [name, body] of Object.entries(files)) {
  writeFileSync(`${out}${name}.svg`, body)
  const [, w, h] = body.match(/viewBox="0 0 (\d+) (\d+)"/)
  await page.setViewportSize({ width: +w, height: +h })
  await page.setContent(`<body style="margin:0">${body}</body>`)
  await page.screenshot({ path: `${out}${name}.png` })
  const over = await page.evaluate(() => { const s = document.querySelector('svg').getBoundingClientRect(); return [...document.querySelectorAll('text')].filter((t) => { const r = t.getBoundingClientRect(); return r.right > s.right - 8 || r.left < 8 || r.bottom > s.bottom }).map((t) => t.textContent) })
  console.log(name, over.length ? `TEXT OUTSIDE: ${over}` : 'ok')
}
await browser.close()
