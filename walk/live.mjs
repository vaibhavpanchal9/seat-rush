// Three rushes on the live service (entry 67 of the log). A small check, and no load test.
//
//   ./walk/run.sh live COMMIT > results/rush_live.txt
//
// It opens the live page in Chrome and clicks three times, with the pause in between. During each
// rush it asks for at most three seat maps, one after the other. It holds and books nothing. It runs
// only when Vaibhav says so. It ends with 1 if a rush is not right: exactly one winner, nobody
// without an answer, at most 6 seconds.

import { chromium } from 'playwright-core'

const PAGE = 'https://vaibhavpanchal9.github.io/seat-rush/'
const SERVICE = 'https://seat-rush.onrender.com'
const MAPS = 3
const LONGEST = 6

const chrome = await chromium.connectOverCDP(process.env.CHROME_AT)
const context = await chrome.newContext({ viewport: { width: 1280, height: 900 } })
const page = await context.newPage()
page.setDefaultTimeout(150_000) // the service may sleep
const mistakes = []
page.on('pageerror', (error) => mistakes.push(String(error)))
const seconds = (ms) => (Math.ceil(ms / 10) / 100).toFixed(2).padStart(5) // rounded up
let good = true

try {
  await page.goto(PAGE)
  await page.getByRole('gridcell').first().waitFor()
  const { commit } = await (await fetch(`${SERVICE}/health`)).json()
  if (commit !== process.argv[2]) throw new Error(`the service names ${commit}`)
  // /metrics counts since the last start. So it knows if there was a rush before.
  const metrics = await (await fetch(`${SERVICE}/metrics`)).text()
  const before = /^requests_total{method="POST",pattern="\/rush"/m.test(metrics)
  const evenings = await (await fetch(`${SERVICE}/shows`)).json()
  console.log(`commit ${commit}, live, ${new Date().toISOString().slice(0, 16)} UTC`)
  const first = before ? 'not the first one' : 'the first one'
  console.log(`Rush 1 is ${first} after a start of the service.`)
  console.log('Seconds, except where it says ms. The whole rush and the maps have the way through the')
  console.log('internet in them, the other times do not.\n')
  console.log('rush  buyers  won  no answer  winner ms  last ms  whole rush  maps  slowest map')
  for (let n = 1; n <= 3; n += 1) {
    const from = Date.now()
    const answer = page.waitForResponse(
      (one) => one.url() === `${SERVICE}/rush` && one.request().method() === 'POST',
    )
    await page.getByRole('button', { name: 'Start the rush' }).click()
    let over = false
    const whole = answer.then(async (one) => {
      const body = await one.json()
      over = true
      return { body, took: Date.now() - from }
    })
    const maps = []
    while (!over && maps.length < MAPS) {
      const asked = Date.now()
      // The last evenings of the list. The page asks for the first one, so none of these is a copy.
      const { id } = evenings.at(-1 - maps.length)
      const map = await fetch(`${SERVICE}/shows/${id}/seats`)
      await map.json()
      if (map.status !== 200) throw new Error(`a map got ${map.status}`)
      maps.push(Date.now() - asked)
    }
    const { body, took } = await whole
    if (!body.buyers) throw new Error(JSON.stringify(body))
    const won = body.buyers.filter((one) => one.result === 'won')
    const silent = body.buyers.filter((one) => one.result === 'no answer').length
    const last = Math.max(...body.buyers.map((one) => one.ms ?? 0))
    good &&= won.length === 1 && silent === 0 && took <= LONGEST * 1000 && body.seat_is_free
    console.log(
      `${n}     ${String(body.buyers.length).padStart(6)}  ${String(won.length).padStart(3)}` +
        `  ${String(silent).padStart(9)}  ${(won[0]?.ms ?? 0).toFixed(1).padStart(9)}` +
        `  ${last.toFixed(1).padStart(7)}  ${seconds(took).padStart(10)}` +
        `  ${String(maps.length).padStart(4)}  ${seconds(Math.max(...maps)).padStart(11)}`,
    )
    await page.locator('.picture .sentence[role=status]').getByText(/^Buyer \d+ had the seat after/).waitFor()
    if (n < 3) await page.waitForTimeout(12_000)
  }
  if (mistakes.length > 0) throw new Error(mistakes.join())
  console.log(good ? '\nGOOD: every rush is right.' : '\nNOT GOOD: a rush is not right.')
} catch (error) {
  good = false
  console.log(`\nNOT GOOD: ${error.message}`)
} finally {
  await context.close()
  await chrome.close()
}
process.exitCode = good ? 0 : 1
