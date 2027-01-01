// The second picture of the README: three held seats on the live page (entry 93 of the log).
//
//   ./walk/run.sh seats > docs/seats.png
//
// It opens the live page in Chrome, goes to the last evening of the list, holds three free seats side
// by side as a guest, takes the picture and lets them go. It books nothing. It runs only when Vaibhav
// says so. What it says goes to the errors, because the output is the picture.

import { chromium } from 'playwright-core'

const PAGE = 'https://vaibhavpanchal9.github.io/seat-rush/'

const chrome = await chromium.connectOverCDP(process.env.CHROME_AT)
const context = await chrome.newContext({
  viewport: { width: 1280, height: 900 },
  deviceScaleFactor: 1.5,
})
try {
  const page = await context.newPage()
  page.setDefaultTimeout(150_000) // the service may sleep
  await page.goto(PAGE)
  const free = page.getByRole('gridcell', { name: /, free$/ })
  const button = (name) => page.locator('.column').getByRole('button', { name, exact: true })
  const says = (words) => page.locator('.now').getByText(words).first()
  await free.first().waitFor()
  await page.getByRole('radio').last().check({ force: true })
  await page.waitForTimeout(2000) // the map of this evening
  await free.first().waitFor()
  const ids = await free.evaluateAll((all) => {
    const seats = all.map((one) => {
      const [, row, number] = one.getAttribute('aria-label').match(/^Row (\w), seat (\d+),/)
      return { id: one.dataset.id, row, number: Number(number) }
    })
    const beside = (one, n) => seats.find((two) => two.row === one.row && two.number === one.number + n)
    // In the middle of the hall, so that one sees them well.
    const first = seats.find((one) => one.row >= 'D' && one.number >= 5 && beside(one, 1) && beside(one, 2))
    return [first, beside(first, 1), beside(first, 2)].map((one) => one.id)
  })
  for (const id of ids) await page.locator(`.hall [data-id="${id}"]`).click()
  await button('Go on as a guest').click()
  await says('Held for').waitFor()
  await page.mouse.move(0, 0)
  await page.waitForTimeout(1000)
  const words = (await page.locator('.now').innerText()).replace(/\s+/g, ' ')
  const picture = await page.locator('.columns').screenshot()
  await button('Let go').click()
  await says(/^You let .* go\./).waitFor()
  console.error(`${new Date().toISOString().slice(0, 16)} UTC. ${words}`)
  console.error(await says(/^You let .* go\./).innerText())
  await new Promise((done) => process.stdout.write(picture, done))
} finally {
  await context.close()
  await chrome.close()
}
