// The picture of the README: one rush on the live page (entry 72 of the log).
//
//   ./walk/run.sh picture > docs/rush.png
//
// It opens the live page in Chrome, clicks once, takes the picture, and clicks once more during the
// pause. Then the page must still name the winner. It holds and books nothing. It runs only when
// Vaibhav says so. What it says goes to the errors, because the output is the picture.

import { chromium } from 'playwright-core'

const PAGE = 'https://vaibhavpanchal9.github.io/seat-rush/'

const chrome = await chromium.connectOverCDP(process.env.CHROME_AT)
const context = await chrome.newContext({
  viewport: { width: 1000, height: 900 },
  deviceScaleFactor: 1.5,
})
try {
  const page = await context.newPage()
  page.setDefaultTimeout(150_000) // the service may sleep
  await page.goto(PAGE)
  await page.getByRole('gridcell').first().waitFor()
  const start = page.getByRole('button', { name: 'Start the rush' })
  const sentence = page.locator('.picture .sentence[role=status]')
  await start.click()
  await sentence.getByText(/^Buyer \d+ had the seat after/).waitFor()
  const winner = await sentence.textContent()
  await page.waitForTimeout(4000) // the bars grow
  const picture = await page.locator('.rush').screenshot()
  await start.click()
  await page.locator('.outcome').getByText('The last rush has just ended.').waitFor()
  if ((await sentence.textContent()) !== winner) throw new Error('the winner is gone')
  console.error(`${new Date().toISOString().slice(0, 16)} UTC. ${winner}`)
  console.error('After a second click the winner is still there.')
  await new Promise((done) => process.stdout.write(picture, done))
} finally {
  await context.close()
  await chrome.close()
}
