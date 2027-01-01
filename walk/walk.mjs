// A walk through the finished page in a real Chrome, with the real service from Compose. CI does it
// on every push, and nothing goes live while it is red. Entry 64 of docs/decisions.md.
//
// jsdom, where the other tests run, draws nothing and behaves differently from a browser. A white
// page was live-ready with 79 green tests (entry 59). This walk would have seen it.
//
//   in CI:        the Chrome of GitHub's computer, started by this script
//   on this Mac:  ./walk/run.sh. There CHROME_AT is the address of a Chrome that already runs

import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { bar } from './bar.mjs'
import { look } from './look.mjs'

const PAGE = 'http://127.0.0.1:8020/'
const SERVICE = 'http://127.0.0.1:8010/'
const BAR_AT_MOST = 0.25 // of the height of the screen
const begin = Date.now()
const chrome = process.env.CHROME_AT
  ? await chromium.connectOverCDP(process.env.CHROME_AT)
  : await chromium.launch({ channel: 'chrome' })
const asked = new Set()
const mistakes = []
let lostAnswers = 0 // the walk loses one on purpose

// A visitor with a browser of their own: nothing is shared with the others.
async function visitor(width, height, asleep) {
  // A small one is a phone, with a finger, and its scroll bar takes no room.
  const phone = width < 500
  const context = await chrome.newContext({
    viewport: { width, height },
    isMobile: phone,
    hasTouch: phone,
  })
  context.setDefaultTimeout(15_000)
  const page = await context.newPage()
  page.on('request', (request) => asked.add(new URL(request.url()).origin + '/'))
  page.on('pageerror', (error) => mistakes.push(String(error)))
  page.on('console', (line) => {
    // Chrome writes a line for every answer with an error. The walk asks for some on purpose.
    const wanted = /status of (401|409|429)/.test(line.text())
    if (line.text().includes('ERR_CONNECTION_RESET')) lostAnswers += 1
    else if (line.type() === 'error' && !wanted) mistakes.push(line.text())
  })
  if (asleep) await asleep(page)
  await page.goto(PAGE)
  if (asleep) return page
  await free(page).first().waitFor()
  if (phone) await startIsInSight(page) // before anything scrolls
  await chooseEvening(page)
  return page
}

// The last evening of the list. It is new every day, so that the seats of earlier walks do not fill
// it. The evening of today begins at 19:30, and then nothing can be chosen any more. After a
// reload the page shows the first evening again, so this is needed once more.
async function chooseEvening(page) {
  await page.getByRole('radio').last().check({ force: true })
  await free(page).first().waitFor()
}

const free = (page) => page.getByRole('gridcell', { name: /, free$/ })
const column = (page) => page.locator('.column')
const button = (page, name) => column(page).getByRole('button', { name, exact: true })
const says = (page, words) => page.locator('.now').getByText(words).first().waitFor()
const seat = (page, { id }) => page.locator(`.hall [data-id="${id}"]`)
// What a screen reader hears for this seat ends with these words.
const looks = async (page, one, words) => {
  const label = await seat(page, one).getAttribute('aria-label')
  assert.ok(label.endsWith(words), `"${label}" does not end with "${words}"`)
}

// All free seats of the map: { id, row, number, name }
const freeSeats = (page) =>
  free(page).evaluateAll((all) =>
    all.map((one) => {
      const [, row, number] = one.getAttribute('aria-label').match(/^Row (\w), seat (\d+),/)
      return { id: one.dataset.id, row, number: Number(number), name: `${row} ${number}` }
    }),
  )

// Three free seats side by side, and one in another row below them.
async function threeAndOne(page) {
  const all = await freeSeats(page)
  const beside = (one, n) => all.find((two) => two.row === one.row && two.number === one.number + n)
  const first = all.find((one) => beside(one, 1) && beside(one, 2))
  const other = all.findLast((one) => one.row > first.row)
  const names = `${first.name} to ${first.number + 2}`
  return { three: [first, beside(first, 1), beside(first, 2)], other, names }
}

// One ticket with a number for each of three seats, and the last booking stands in one line.
async function hasTicketFor(page, three) {
  await page.getByRole('heading', { name: 'Your ticket' }).waitFor()
  assert.equal(await page.locator('.ticket').count(), 1)
  const words = (await page.locator('.ticket').textContent()).replaceAll('\u00a0', ' ')
  const numbers = three.map((one) => {
    const [, number] = words.match(new RegExp(`Seat ${one.name}Booking (\\d+)`)) ?? []
    assert.ok(number, `the ticket has no number for ${one.name}: ${words}`)
    return number
  })
  const line = await column(page).getByRole('listitem').first().textContent()
  const end = `Bookings ${numbers[0]}, ${numbers[1]} and ${numbers[2]}`
  assert.ok(line.endsWith(end), `"${line}" does not end with "${end}"`)
}

const parts = []
async function part(name, work) {
  const from = Date.now()
  await work()
  parts.push(name)
  console.log(`${((Date.now() - from) / 1000).toFixed(1).padStart(5)} s  ${name}`)
}

const start = (page) => page.getByRole('button', { name: 'Start the rush' })

// The whole button is on the first screen, before anybody scrolls.
async function startIsInSight(page) {
  const seen = await start(page).evaluate((button) => {
    const { top, bottom } = button.getBoundingClientRect()
    return { top, bottom, scrolled: scrollY, height: innerHeight }
  })
  assert.equal(seen.scrolled, 0)
  assert.ok(seen.top >= 0 && seen.bottom <= seen.height, `the button is at ${JSON.stringify(seen)}`)
}

const happened = (page) => page.locator('.picture .sentence[role=status]').getByText(/^Buyer \d+ had the seat after/)

// Between two rushes there is a pause, and 3 a minute for one address. So it clicks until a real
// rush is there.
async function rushOn(page) {
  for (let n = 0; n < 80 && !(await happened(page).isVisible()); n += 1) {
    await start(page).click()
    await page.waitForTimeout(1000)
  }
  await happened(page).waitFor()
}

// The links and "All times as text" are high enough for a finger.
async function forAFinger(page) {
  const all = await page.locator('a, summary').evaluateAll((found) =>
    found.map((one) => ({ text: one.textContent, height: one.getBoundingClientRect().height })),
  )
  assert.equal(all.length, 3) // two links and one summary
  for (const { text, height } of all) assert.ok(height >= 44, `"${text}" is ${height} px high`)
}

// Nothing scrolls sideways, the bar stays small, and the last seat can be reached with a finger.
async function fits(page, bar) {
  const sizes = await page.evaluate(() => ({
    wider: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    bar: document.querySelector('.stays')?.getBoundingClientRect().height ?? 0,
    height: innerHeight,
  }))
  assert.ok(sizes.wider <= 0, `the page is ${sizes.wider} px too wide`)
  if (!bar) return
  assert.ok(sizes.bar > 0, 'there is no bar')
  const share = sizes.bar / sizes.height
  assert.ok(share <= BAR_AT_MOST + 0.001, `the bar takes ${(share * 100).toFixed(1)} percent`)
  const reached = await page.locator('[role=gridcell]').last().evaluate((seat) => {
    seat.scrollIntoView({ block: 'center' })
    const { x, y, width, height } = seat.getBoundingClientRect()
    return document.elementFromPoint(x + width / 2, y + height / 2) === seat
  })
  assert.ok(reached, 'something lies over the last seat')
}

try {
  console.log(`Chrome ${chrome.version()}`)
  const guest = await visitor(1280, 900)

  await part('four seats, one is removed, a reload, and three are booked with one ticket', async () => {
    const { three, other, names } = await threeAndOne(guest)
    for (const one of [...three, other]) await seat(guest, one).click()
    await says(guest, `${names} and ${other.name}`)
    await seat(guest, other).click() // a second click removes it
    await looks(guest, other, ', free')
    await button(guest, 'Go on as a guest').click()
    await says(guest, 'Held for')
    await guest.reload()
    await says(guest, 'Held for')
    await chooseEvening(guest)
    await says(guest, names)
    await button(guest, 'Confirm').click()
    await hasTicketFor(guest, three)
    assert.equal(await column(guest).getByRole('listitem').count(), 1)
  })

  await part('somebody else was faster with one of four seats', async () => {
    const second = await visitor(1280, 900)
    // From the map of the guest, who knows the own seats at once. The other map can be a copy that is
    // one second old, and then the seats that were just booked look free in it.
    const { three, other, names } = await threeAndOne(guest)
    // The second buyer's page does not hear about the new hold in time, as in a real rush.
    let goOn = () => {}
    const later = new Promise((resolve) => (goOn = resolve))
    await second.route(/\/shows\/\d+\/seats$/, async (route) => {
      await later
      await route.continue().catch(() => {}) // the page may have given this question up
    })
    await seat(guest, other).click()
    await button(guest, 'Hold this seat').click()
    await says(guest, 'Held for')
    for (const one of [...three, other]) await seat(second, one).click()
    await button(second, 'Go on as a guest').click()
    await says(second, `Somebody was faster: ${other.name} is taken. The others are not held yet.`)
    await looks(second, other, ', held') // no new map has come, so the page knows it by itself
    for (const one of three) await looks(second, one, ', chosen, not held yet')
    await button(second, 'Hold 3 seats').click()
    await says(second, 'Held for')
    await button(second, 'Let go').click()
    await says(second, `You let ${names} go.`)
    for (const one of three) await looks(second, one, ', free')
    goOn()
    await button(guest, 'Let go').click()
    await says(guest, `You let ${other.name} go.`)
    await second.context().close()
  })

  // The service gets the request and holds the seats. Only its answer is thrown away.
  await part('the answer to "Hold 3 seats" gets lost once', async () => {
    const answers = []
    guest.on('response', (one) => {
      if (one.request().method() === 'PUT') answers.push([one.url(), one.status()])
    })
    const lost = []
    // The second answer waits until the sentence was seen. By itself it stands there for two seconds,
    // and a busy computer can miss that.
    let seen = () => {}
    const wasSeen = new Promise((resolve) => (seen = resolve))
    const wire = await guest.context().newCDPSession(guest)
    wire.on('Fetch.requestPaused', async ({ requestId, request }) => {
      if (request.method === 'PUT' && lost.length === 0) {
        lost.push(request.url)
        await wire.send('Fetch.failRequest', { requestId, errorReason: 'ConnectionReset' })
        return
      }
      if (request.method === 'PUT') await wasSeen
      await wire.send('Fetch.continueRequest', { requestId })
    })
    const patterns = [{ urlPattern: `${SERVICE}orders/*`, requestStage: 'Response' }]
    await wire.send('Fetch.enable', { patterns })
    const { three, names } = await threeAndOne(guest)
    for (const one of three) await seat(guest, one).click()
    await button(guest, 'Hold 3 seats').click()
    await says(guest, 'No answer yet. The page asks again by itself.')
    seen()
    await says(guest, 'Held for')
    // The same number again, and 200 means: this order is there already. A new one gets 201.
    assert.deepEqual(answers, [[lost[0], 200]])
    await wire.detach()
    await button(guest, 'Let go').click()
    await says(guest, `You let ${names} go.`)
  })

  await part('sign up, log out, log in, and "Back"', async () => {
    const page = await visitor(1280, 900)
    const name = `walk-${Date.now().toString(36)}`
    const password = crypto.randomUUID()
    const fill = async (word) => {
      await page.getByLabel('Name').fill(name)
      await page.getByLabel('Password').fill(word)
    }
    await button(page, 'Sign up').click()
    await button(page, 'Back').click()
    await button(page, 'Sign up').click()
    await fill(password)
    await button(page, 'Sign up').click()
    await column(page).getByText(`You are ${name}.`).waitFor()
    await button(page, 'Log out').click()
    await says(page, 'You are logged out.')
    await button(page, 'Log in').click()
    await button(page, 'Back').click()
    await button(page, 'Log in').click()
    await fill('a wrong password')
    await button(page, 'Log in').click()
    await page.locator('#password-wrong').waitFor()
    await fill(password)
    await button(page, 'Log in').click()
    await column(page).getByText(`You are ${name}.`).waitFor()
    assert.equal(await page.getByRole('gridcell').count(), 200) // the page is not white
    await page.context().close()
  })

  await part('three seats with the keyboard alone', async () => {
    const page = await visitor(1280, 900)
    const { keyboard } = page
    const at = () => page.evaluate(() => document.activeElement?.textContent ?? '')
    const tabTo = async (name) => {
      for (let n = 0; n < 30; n += 1) {
        await keyboard.press('Tab')
        if ((await at()) === name) return
      }
      throw new Error(`Tab never reached "${name}"`)
    }
    await page.getByRole('radio').last().focus()
    await keyboard.press('Tab') // one Tab from the evenings to the map
    await keyboard.press('ArrowDown')
    const label = () => page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? '')
    assert.match(await label(), /^Row B, seat 1,/)
    // To the right until a seat is free. From the end of a row to the beginning of the next one.
    const nextFree = async () => {
      for (let n = 0; n < 200; n += 1) {
        const before = await label()
        await keyboard.press('ArrowRight')
        if ((await label()) === before) {
          await keyboard.press('Home')
          await keyboard.press('ArrowDown')
        }
        if ((await label()).endsWith(', free')) return
      }
      throw new Error('the keyboard found no free seat')
    }
    const three = []
    for (let n = 0; n < 3; n += 1) {
      await nextFree()
      const [, row, number] = (await label()).match(/^Row (\w), seat (\d+),/)
      three.push({ name: `${row} ${number}` })
      await keyboard.press('Enter')
    }
    await nextFree()
    await keyboard.press('Enter')
    assert.match(await label(), /, chosen, not held yet$/)
    await keyboard.press('Enter') // and it is removed again
    assert.match(await label(), /, free$/)
    await tabTo('Go on as a guest')
    await keyboard.press('Enter')
    await says(page, 'Held for')
    await tabTo('Confirm')
    await keyboard.press('Enter')
    await hasTicketFor(page, three)
    await page.context().close()
  })

  await part('a service that sleeps, a click, and the rush starts by itself', async () => {
    let wakeUp = () => {}
    const awake = new Promise((resolve) => (wakeUp = resolve))
    let rushes = 0
    const page = await visitor(320, 568, (page) =>
      page.route(`${SERVICE}**`, async (route) => {
        if (route.request().url().endsWith('/rush')) rushes += 1
        await awake
        await route.continue().catch(() => {}) // the page may have given this question up
      }),
    )
    await page.locator('.message').getByText('The service is waking up.').waitFor()
    await page.getByText('A recorded rush').waitFor()
    await startIsInSight(page) // also below the message
    await fits(page, false)
    await start(page).click()
    await page.locator('.outcome').getByText('The rush starts by itself').waitFor()
    await page.waitForTimeout(1000)
    assert.equal(rushes, 0, 'the rush was asked for before the service answered')
    wakeUp()
    await happened(page).waitFor()
    assert.equal(rushes, 1)
    assert.equal(await page.getByText('A recorded rush').count(), 0)
    await page.context().close()
  })

  await part('the rush, and a second one that comes too early', async () => {
    const rush = guest.locator('.rush')
    await rushOn(guest)
    // At once, because after ten seconds it would no longer be too early.
    const winner = await happened(guest).textContent()
    await start(guest).click()
    await rush.getByText(/^The last rush has just ended\./).waitFor()
    assert.equal(await happened(guest).textContent(), winner) // it belongs to the picture
    const all = Number((await rush.getByRole('heading').textContent()).match(/^\d+/)[0])
    assert.equal(await rush.locator('.bars .bar').count(), all)
    assert.equal(await rush.locator('.bars .won').count(), 1)
    assert.equal(await rush.locator('.bars .lost').count(), all - 1)
    await rush.getByText(`All ${all} times as text`).click()
    assert.equal(await rush.getByRole('listitem').filter({ hasText: /^Buyer/ }).count(), all)
  })

  for (const [width, height] of [[390, 844], [320, 568]]) {
    await part(`${width} px`, async () => {
      const page = await visitor(width, height)
      await fits(page, false)
      const { three } = await threeAndOne(page)
      const [first, , last] = three // no neighbours
      for (const one of [first, last]) await seat(page, one).click()
      await fits(page, true)
      await button(page, 'Go on as a guest').click()
      await says(page, 'Held for')
      await fits(page, true)
      await button(page, 'Let go').click()
      await says(page, `You let ${first.name} and ${last.name} go.`)
      await page.context().close()
    })
  }

  // The rush on a small screen: the picture of the first one is gone, so it is a new rush.
  await part('the rush at 320 px', async () => {
    const page = await visitor(320, 568)
    await rushOn(page)
    await forAFinger(page)
    await page.locator('.rush').getByText(/times as text$/).click()
    await fits(page, false)
    await page.context().close()
  })

  await part('the rules of entry 78, at six sizes of a phone and on a laptop', async () => {
    assert.deepEqual(await look(chrome), [], 'the page breaks a rule of entry 78')
  })

  await part('the bar of a small screen in every state, rule h of entry 85', async () => {
    assert.deepEqual(await bar(chrome), [], 'the bar breaks rule h or i of entry 85')
  })

  assert.deepEqual(mistakes, [], 'the console has mistakes')
  assert.equal(lostAnswers, 1, 'an answer got lost that the walk did not lose')
  assert.deepEqual([...asked].toSorted(), [SERVICE, PAGE], 'the page asked somebody else')
  console.log(`${((Date.now() - begin) / 1000).toFixed(1).padStart(5)} s  the whole walk is green`)
} catch (error) {
  console.error(`RED after "${parts.at(-1) ?? 'the start'}":`, error)
  if (mistakes.length > 0) console.error('The console of the page:', mistakes)
  process.exitCode = 1
} finally {
  await chrome.close()
}
