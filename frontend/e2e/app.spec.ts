import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const open = async (page: Page, title: string) => {
  await page.goto('/#/examples')
  await page.getByRole('button', { name: `Open ${title}` }).click()
}
const check = (page: Page) => page.getByRole('button', { name: 'Check answers' }).click()
const card = (page: Page) => page.getByRole('article')
async function axe(page: Page) {
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze()
  expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' | ')}`)).toEqual([])
}
const shot = (page: Page, name: string, fullPage = true) =>
  process.env.SHOTS ? page.screenshot({ path: `../docs/screenshots/${name}.png`, fullPage }) : null

test('scenario 1: finds a counterexample, repairs it and re-verifies', async ({ page }) => {
  await open(page, 'The missing maximum')
  await shot(page, '01-audit-workspace')
  await check(page)
  await expect(card(page).getByText('Ambiguous')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Results', exact: true })).toBeFocused()
  await expect(page.getByRole('img', { name: /^Alternative chart.*\(changed\)/ })).toBeVisible()
  await expect(page.getByText('Independently checked')).toBeVisible()
  await expect(page.getByText(/smallest total change possible, 10 kits/)).toBeVisible()
  await axe(page)
  if (process.env.SHOTS) await card(page).screenshot({ path: '../docs/screenshots/02-counterexample.png' })
  await page.getByRole('button', { name: 'Suggest a repair' }).click()
  await expect(page.getByRole('heading', { name: 'Suggested repair' })).toBeFocused()
  await axe(page)
  if (process.env.SHOTS) await page.getByRole('region', { name: 'Suggested repair' }).screenshot({ path: '../docs/screenshots/03-repair.png' })
  await page.getByRole('button', { name: 'Apply and check again' }).click()
  await expect(card(page).getByText('Determined')).toBeVisible()
  await expect(page.getByLabel('Alt text')).toHaveValue(/Center A exceeds Center B\./)
})

test('scenario 2: a complete table settles every question', async ({ page }) => {
  await open(page, 'A table fills the gap'); await check(page)
  await expect(page.getByRole('article').getByText('Determined')).toHaveCount(3)
  await expect(page.getByRole('button', { name: 'Suggest a repair' })).toHaveCount(0)
})

test('scenario 3: a false statement is named', async ({ page }) => {
  await open(page, 'A false statement'); await check(page)
  await expect(card(page).getByText('Contradicted')).toBeVisible()
  await expect(card(page)).toContainText('Center B received the most kits.')
  await shot(page, '04-contradiction')
})

test('scenario 4: abstains, then a person resolves the text', async ({ page }) => {
  await open(page, 'Vague wording'); await check(page)
  await expect(card(page).getByText('Unverified')).toBeVisible()
  await expect(card(page)).toContainText('Unresolved text (vague quantity)')
  await shot(page, '05-abstention')
  await page.getByRole('button', { name: /Ignore They did better/ }).click()
  await expect(page.getByText('Ignored by you')).toBeVisible()
  await page.getByRole('button', { name: /Set meaning of Center A/ }).click()
  await page.getByLabel('Value', { exact: true }).fill('45')
  await axe(page)
  await page.getByRole('button', { name: 'Save meaning' }).click()
  await expect(card(page).getByText('Ambiguous')).toBeVisible()
  await expect(page.getByText('edited by you')).toBeVisible()
})

test('scenario 5: finds an alternative trend', async ({ page }) => {
  await open(page, 'An incomplete trend'); await check(page)
  await expect(card(page).getByText('Ambiguous')).toBeVisible()
  if (process.env.SHOTS) await card(page).screenshot({ path: '../docs/screenshots/06-trend.png' })
})

test('uploads: CSV, renamed categories and invalid files', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Load a file', { exact: true }).click()
  const file = page.getByLabel(/CSV or JSON data/)
  await file.setInputFiles({ name: 'a.csv', mimeType: 'text/csv', buffer: Buffer.from('City,Value (mm)\nOslo,12.5\nRome,8.0') })
  await expect(page.getByRole('img', { name: /Oslo 12.5, Rome 8.0/ })).toBeVisible()
  await expect(page.getByLabel('Step')).toHaveValue('0.1')
  await page.getByLabel('Name, row 1').fill('Bergen')
  await check(page)
  await expect(page.getByRole('article')).toBeVisible()
  await file.setInputFiles({ name: 'b.csv', mimeType: 'text/csv', buffer: Buffer.from('a,b,c\n1,2,3') })
  await expect(page.getByRole('alert')).toContainText('exactly two columns')
})

test('exports download', async ({ page }) => {
  await page.goto('/'); await check(page)
  for (const [button, name] of [['HTML data table', 'chart-table.html'], ['Audit record (JSON)', 'audit-record.json']]) {
    const [d] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: button }).click()])
    expect(d.suggestedFilename()).toBe(name)
  }
})

test('keyboard only: skip link, run and focus', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Check answers' }).waitFor()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to main content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('main')).toBeFocused()
  await page.getByRole('button', { name: 'Check answers' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Results', exact: true })).toBeFocused()
})

for (const [path, name] of [['audit', ''], ['examples', '07-examples'], ['benchmark', '08-benchmark'], ['methodology', '09-methodology'], ['compare', '13-compare'], ['challenge', '']]) {
  test(`${path}: no axe violations, no sideways scroll on a phone`, async ({ page }) => {
    await page.goto(`/#/${path}`)
    await expect(page.locator('[data-page]:not([hidden]) h1')).toBeVisible()
    if (path === 'benchmark') await expect(page.getByRole('table', { name: /System comparison/ })).toBeVisible()
    await axe(page)
    if (name) await shot(page, name)
    await page.setViewportSize({ width: 360, height: 740 })
    if (path === 'audit') { await check(page); await expect(card(page)).toBeVisible(); await shot(page, '10-phone') }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  })
}

test('challenge: own data, a two-way sentence, comparison and a verified record', async ({ page }) => {
  await page.goto('/#/challenge')
  await page.getByText('Load a file', { exact: true }).click()
  await page.getByLabel(/CSV or JSON data/).setInputFiles({ name: 'mine.csv', mimeType: 'text/csv', buffer: Buffer.from('Library,Value (visits)\nNorth,52\nSouth,47\nEast,31\nWest,18') })
  await expect(page.getByRole('img', { name: /North 52, South 47/ })).toBeVisible()
  await page.getByLabel('Alt text').fill('North and South had the most visits. West had the lowest number of visits.')
  await page.getByRole('button', { name: 'Compare interpretations' }).click()
  await expect(page.getByRole('heading', { name: 'Interpretations compared' })).toBeFocused()
  const table = page.getByRole('table', { name: /each combination of readings/ })
  await expect(table.getByText('Depends on the reading')).toHaveCount(2)
  await axe(page)
  if (process.env.SHOTS) await page.getByRole('region', { name: 'Interpretations compared' }).screenshot({ path: '../docs/screenshots/11-interpretations.png' })
  await page.getByRole('button', { name: /Remove this reading.*these tie exactly/ }).click()
  await expect(table.getByText('Determined under every reading')).toHaveCount(1)
  await expect(table.getByText('Ambiguous under every reading')).toHaveCount(1)
  const [d] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Download proof record' }).click()])
  const out = execFileSync(process.env.PYTHON ?? '../.venv/bin/python', ['../scripts/verify_record.py', await d.path()], { encoding: 'utf-8' })
  expect(out).toContain('1 counterexamples rechecked, 0 problems')
  await shot(page, '12-challenge')
  await check(page)
  await expect(page.getByRole('table', { name: /Question coverage/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Interpretations compared' })).toHaveCount(0)
})

test('the accessibility tree carries the whole result without the charts', async ({ page }) => {
  await open(page, 'The missing maximum'); await check(page)
  await page.getByText('Read this result as text').click()
  const tree = await page.getByRole('article').ariaSnapshot()
  for (const part of ['Ambiguous', 'The question is:', 'Now change the chart:', 'cannot tell these two charts apart', 'table "Values side by side"', 'img "Alternative chart'])
    expect(tree).toContain(part)
  if (process.env.SHOTS) writeFileSync('../docs/accessibility-tree.txt', tree)
})

test('keyboard only: compare interpretations and edit a reading', async ({ page }) => {
  await page.goto('/#/challenge')
  await page.getByLabel('Alt text').fill('Center A and Center B have the most kits.')
  await page.getByRole('button', { name: 'Compare interpretations' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Interpretations compared' })).toBeFocused()
  for (let i = 0; i < 25 && !(await page.getByRole('button', { name: /^Edit Center A, Center B/ }).evaluate((e) => e === document.activeElement)); i++) await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: /^Edit Center A, Center B/ })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Meaning')).toBeVisible()
})
