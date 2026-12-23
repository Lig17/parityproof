// Plays the demo script in Chrome at narration speed, so you can record the screen while you talk.
//   node demo/walkthrough.mjs                  visible window; start your screen recorder first
//   node demo/walkthrough.mjs --record DIR     silent practice video saved to DIR
//   node demo/walkthrough.mjs --srt FILE       also writes the narration as subtitles
//   node demo/walkthrough.mjs --fast           no pauses; checks that every step still works
// The app must be running (docker compose up). Set BASE_URL if it is not on http://localhost:8000.
import { chromium } from '@playwright/test'
import { writeFileSync } from 'node:fs'

const args = process.argv.slice(2), fast = args.includes('--fast')
const dir = args.includes('--record') ? args[args.indexOf('--record') + 1] : null
const base = process.env.BASE_URL ?? 'http://localhost:8000', size = { width: 1280, height: 800 }
const browser = await chromium.launch({ channel: 'chrome', headless: fast || !!dir, args: ['--window-size=1280,900'] })
const context = await browser.newContext({ viewport: size, acceptDownloads: true, ...(dir && { recordVideo: { dir, size } }) })
const page = await context.newPage(), opened = Date.now()
page.setDefaultTimeout(15_000)
const button = (name) => page.getByRole('button', { name })
const look = (target) => target.first().evaluate((e) => window.scrollTo({ top: e.getBoundingClientRect().top + scrollY - 90, behavior: 'smooth' }))
const visit = async (path) => { await page.goto(`${base}/#/${path}`); await page.locator('[data-page]:not([hidden]) h1').waitFor(); await page.evaluate(() => scrollTo(0, 0)) }

// [seconds on screen, what to say, what happens]
const steps = [
  [14, 'This chart has alt text, so a checker that only looks for alt text would pass it. But someone who relies on those words cannot tell which center received the most kits.', async () => {
    await visit('examples'); await button('Open The missing maximum').click() }],
  [9, 'AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information.', async () => { await look(page.getByLabel('Alt text')) }],
  [24, 'It looks for a different chart that fits the same words, and here it found one. Both total one hundred. In both, Center C is lowest. But in the second, A and B tie. Separate code then checks that chart again.', async () => {
    await button('Check answers').click(); await page.getByRole('img', { name: /^Alternative chart/ }).waitFor(); await look(page.getByRole('article')) }],
  [12, 'The whole argument is also there as plain text, so nobody needs to see the charts to follow it.', async () => {
    const t = page.getByText('Read this result as text'); await t.click(); await look(t) }],
  [19, 'Now the repair. It suggests one short sentence that is true for the real data, checks again, and the question is settled.', async () => {
    await button('Suggest a repair').click(); await page.getByRole('heading', { name: 'Suggested repair' }).waitFor()
    if (!fast) await page.waitForTimeout(8000)
    await button('Apply and check again').click(); await page.getByRole('article').getByText('Determined').waitFor() }],
  [15, 'What if the words are vague, like "about half", or "better than expected"? Then it says it cannot tell, and shows which words it did not understand. It does not guess.', async () => {
    await visit('examples'); await button('Open Vague wording').click(); await button('Check answers').click()
    await page.getByRole('article').getByText('Unverified').first().waitFor(); await look(page.getByRole('article')) }],
  [21, 'Next, a chart it has never seen, loaded from a file. "North and South had the most visits" has two meanings: a tie, or the top two. It checks both and does not pick one for you.', async () => {
    await visit('challenge'); await page.getByText('Load a file', { exact: true }).click()
    await page.getByLabel(/CSV or JSON data/).setInputFiles({ name: 'libraries.csv', mimeType: 'text/csv', buffer: Buffer.from('Library,Value (visits)\nNorth,52\nSouth,47\nEast,31\nWest,18') })
    await page.getByRole('img', { name: /North 52, South 47/ }).waitFor()
    await page.getByLabel('Alt text').fill('North and South had the most visits. West had the lowest number of visits.')
    await button('Compare interpretations').click(); const h = page.getByRole('heading', { name: 'Interpretations compared' }); await h.waitFor(); await look(h) }],
  [12, 'I say which one I meant. The lowest question is settled. The highest still is not.', async () => {
    await button(/Remove this reading.*these tie exactly/).click()
    const t = page.getByRole('table', { name: /each combination of readings/ }); await t.getByText('Determined under every reading').waitFor(); await look(t) }],
  [7, 'The proof can be downloaded and rechecked without the solver.', async () => {
    const [d] = await Promise.all([page.waitForEvent('download'), button('Download proof record').click()]); await d.path() }],
  [23, 'We tested it on 110 real captions. Given claims it can express, the solver matched a separate check on 268 of 268 questions. Reading everyday language is still the weak part, and we publish that too. The labels still need human review.', async () => {
    await visit('benchmark'); await page.getByRole('table', { name: /System comparison/ }).waitFor() }],
  [14, 'A description can look complete and still leave someone out of a decision. ParityProof shows authors that gap before they publish.', async () => { await visit('compare') }],
]
let clock = 0
const begins = []
try {
  for (const [seconds, say, act] of steps) {
    console.log(`\n[${Math.floor(clock / 60)}:${String(clock % 60).padStart(2, '0')}] ${say}`)
    const began = Date.now()
    begins.push((began - opened) / 1000)
    await act()
    if (!fast) await page.waitForTimeout(Math.max(0, seconds * 1000 - (Date.now() - began)))
    clock += seconds
  }
  console.log(`\nEvery step worked. Took ${Math.round((Date.now() - opened) / 1000)} s, planned ${Math.floor(clock / 60)}:${String(clock % 60).padStart(2, '0')}.`)
} catch (e) {
  console.error(`\nSTOPPED: ${e.message}`)
  process.exitCode = 1
}
const srt = args.includes('--srt') ? args[args.indexOf('--srt') + 1] : null
if (srt && !process.exitCode) { // subtitles at the times the steps really began, in pieces short enough to read
  const stamp = (t) => new Date(t * 1000).toISOString().slice(11, 23).replace('.', ',')
  const cues = []
  for (const [n, [planned, say]] of steps.entries()) {
    const at = fast ? steps.slice(0, n).reduce((a, [s]) => a + s, 0) : begins[n], seconds = fast ? planned : (begins[n + 1] ?? at + planned) - at
    const parts = say.split(' ').reduce((a, w) => { if (`${a.at(-1)} ${w}`.length > 76 || /[.?]$/.test(a.at(-1)) && a.at(-1).length > 30) a.push(w); else a[a.length - 1] = `${a.at(-1)} ${w}`.trim(); return a }, [''])
    let t = at + 0.5
    for (const p of parts) { const d = (seconds - 1) * p.length / parts.join('').length; cues.push([t, t + d - 0.05, p]); t += d }
  }
  const wrap = (p) => { if (p.length <= 42) return p; const cut = [...p.matchAll(/ /g)].map((m) => m.index).sort((a, b) => Math.abs(a - p.length / 2) - Math.abs(b - p.length / 2))[0]; return `${p.slice(0, cut)}\n${p.slice(cut + 1)}` }
  writeFileSync(srt, cues.map(([a, b, p], i) => `${i + 1}\n${stamp(a)} --> ${stamp(b)}\n${wrap(p)}\n`).join('\n'))
}
await context.close()
if (dir) console.log(`Practice video: ${await page.video().path()}`)
await browser.close()
