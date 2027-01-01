// The bar at the bottom of a small screen: rule h of entry 85 of docs/decisions.md, measured in a
// real Chrome. Six seats that are no neighbours, every state that the bar can have, at six sizes,
// and all of it once more while the map shows another evening. Rule i is measured on the way. The
// same with the six widest names, because every six seats must fit, and with one seat.
//
// The service is made up here, and the clock of the page stands still until a state needs time. So
// nobody waits, no limit is met, and every run measures the same, also on a slow computer. For that
// it keeps two rules (entry 87):
//
// - The clock moves only when every answer has arrived. Otherwise it could run past a sentence that
//   stands there only for some seconds.
// - The words that belong to a state may not be there before its last step. Otherwise the bar could
//   be measured before that step has done anything.
//
// The walk runs this. Alone, on this Mac, with every number:   ./walk/run.sh bar

import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'
import { BAR_AT_MOST, PAGE, PHONES, SERVICE, SIDEWAYS } from './look.mjs'

const SIZES = [...PHONES, ...SIDEWAYS]
const PAGES = 6 // at the same time
const SEATS = {
  'the six seats of rule h': ['A 11', 'B 13', 'C 15', 'D 17', 'E 19', 'F 20'],
  'the six widest names': ['A 20', 'B 20', 'C 20', 'D 20', 'G 20', 'H 20'],
  'one seat': ['A 11'],
}
const ROWS = 'ABCDEFGHIJ'
const NOW = Date.parse('2026-12-28T12:00:00+05:30')
// The numbers of three evenings. The one on Monday begins half a minute after the page was opened.
// Seats are chosen for Wednesday, because "Wednesday 30 December" is the longest day.
const [MONDAY, WEDNESDAY, THURSDAY] = [1, 2, 3]
const EVENINGS = {
  [MONDAY]: { starts_at: '2026-12-28T12:00:30+05:30', day: 'Mon(day)? 28' },
  [WEDNESDAY]: { starts_at: '2026-12-30T19:30:00+05:30', day: 'Wed(nesday)? 30' },
  [THURSDAY]: { starts_at: '2026-12-31T19:30:00+05:30', day: 'Thu(rsday)? 31' },
}

// The seats of the first evening have the numbers 1 to 200, those of the second one 201 to 400.
const idOf = (name, evening = WEDNESDAY) => {
  const [row, number] = name.split(' ')
  return (evening - 1) * 200 + ROWS.indexOf(row) * 20 + Number(number)
}

// --- The made-up service: what it answers if a state wants nothing else -------------------------

const SILENT = 'the connection breaks'
const NEVER = 'no answer comes'
const no = (status, code, detail, more) => ({ status, json: { detail, code, ...more } })
const LOGIN_ENDED = no(401, 'not_logged_in', 'Please log in.')
const taken = (names) =>
  no(409, 'seats_taken', 'Some are taken.', { seat_ids: names.map((one) => idOf(one)) })
// The longest sentences of the real service, app/errors.py.
const MANY = no(429, 'too_many_requests', 'Too many requests. Try again in 3600 seconds.')
const DOWN = no(
  503,
  'database_down',
  'The service cannot reach its data right now. Try again in a moment.',
)
const WRONG = no(500, 'unexpected', 'Something went wrong here. It is not your fault.')
const REFUSED = no(402, 'payment_refused', 'The payment was refused.')

const title = 'The Evening Show'
const evenings = [MONDAY, WEDNESDAY, THURSDAY].map((id) => {
  const { starts_at } = EVENINGS[id]
  return { id, title, starts_at, free_seats: 197 }
})
const seatsOf = (evening) =>
  [...ROWS].flatMap((row) =>
    Array.from({ length: 20 }, (_, n) => {
      const name = `${row} ${n + 1}`
      const state = { 'B 3': 'booked', 'B 4': 'held' }[name] ?? 'free'
      return { id: idOf(name, evening), row, number: n + 1, state }
    }),
  )
// Whoever logs in has booked J 20 already.
const { starts_at } = EVENINGS[WEDNESDAY]
const place = { seat_id: idOf('J 20'), row: 'J', number: 20, show_id: WEDNESDAY, title, starts_at }
const booking = { ...place, booking_id: 9, order_id: null }

const madeUp = () => ({
  evenings: { json: evenings },
  signUp: { status: 201, json: {} },
  logIn: { json: { access_token: 'made up' } },
  hold: { status: 201, json: { seconds_left: 120 } },
  confirm: NEVER,
  letGo: { status: 204 },
  bookings: { json: { bookings: [booking], more: false } },
})

function replyTo(service, method, path) {
  if (path === '/shows') return service.evenings
  if (path.startsWith('/shows/')) return { json: seatsOf(Number(path.split('/')[2])) }
  if (path === '/auth/signup') return service.signUp
  if (path === '/auth/login') return service.logIn
  if (path === '/me/bookings') return service.bookings
  return { PUT: service.hold, POST: service.confirm, DELETE: service.letGo }[method]
}

// --- One visitor --------------------------------------------------------------------------------

// Runs inside the page, before its own code. It keeps a list of the requests without an answer, and
// of the answers that are still being read. What the page does with an answer happens at once after
// that, so if the list is empty, the screen is finished.
function keepList() {
  const waiting = new Set()
  const during = async (request, work) => {
    waiting.add(request)
    try {
      return await work()
    } finally {
      waiting.delete(request)
    }
  }
  const real = window.fetch
  window.fetch = async (url, options = {}) => {
    const path = new URL(url, location.href).pathname
    const request = () => ({ method: options.method ?? 'GET', path }) // a new one each time
    const answer = await during(request(), () => real(url, options))
    const read = answer.json.bind(answer)
    answer.json = () => during(request(), read)
    return answer
  }
  window.withoutAnswer = () => [...waiting]
}

async function visitor(chrome, login) {
  const viewport = { width: 360, height: 740 }
  const context = await chrome.newContext({ isMobile: true, hasTouch: true, viewport })
  context.setDefaultTimeout(15_000)
  const page = await context.newPage()
  const service = madeUp()
  await page.route(`${SERVICE}**`, async (route) => {
    const request = route.request()
    const reply = replyTo(service, request.method(), new URL(request.url()).pathname)
    if (reply === NEVER) return
    if (reply === SILENT) return route.abort()
    const headers = { 'access-control-allow-origin': '*' }
    await route.fulfill({ status: 200, headers, ...reply }).catch(() => {}) // the page gave it up
  })
  await page.addInitScript(keepList)
  // The clock runs between these two lines. On a busy computer that can take more than a second, and
  // it cannot be stopped in the past. So it starts an hour earlier.
  await page.clock.install({ time: NOW - 3_600_000 })
  await page.clock.pauseAt(NOW)
  if (login) {
    const kept = JSON.stringify({ token: 'made up', name: 'asha', guest: false })
    await page.addInitScript((kept) => sessionStorage.setItem('seat-rush', kept), kept)
  }
  await page.goto(PAGE)
  const words = async () => (await page.locator('.now').textContent()).replaceAll('\u00a0', ' ')
  // Until every answer is there, except for those that never come.
  async function quiet() {
    for (let n = 0; n < 3000; n += 1) {
      const waiting = await page.evaluate(() => window.withoutAnswer())
      if (waiting.every((one) => replyTo(service, one.method, one.path) === NEVER)) return
      await page.waitForTimeout(5)
    }
    throw new Error(`an answer never arrived. There is: "${await words()}"`)
  }
  async function seconds(count) {
    for (let n = 0; n < count; n += 1) {
      await quiet()
      await page.clock.runFor(1000)
    }
  }
  async function step(work) {
    await quiet()
    visit.before = await words()
    await work()
  }
  const push = (one) => step(() => one.evaluate((button) => button.click()))
  const visit = {
    page,
    words,
    before: '', // the words before the last step
    shown: WEDNESDAY, // the evening on the map
    own: WEDNESDAY, // the evening of the seats
    async answers(change) {
      await quiet() // an answer that is on its way is still the old one
      Object.assign(service, change)
    },
    async offline() {
      await context.setOffline(true)
      while (await page.evaluate(() => navigator.onLine)) await page.waitForTimeout(5)
    },
    later: (count) => step(() => seconds(count)),
    async evening(id) {
      await push(page.locator('.evening input').nth(id - 1))
      await page.locator(`.hall [data-id="${idOf('A 1', id)}"]`).waitFor()
      visit.shown = id
    },
    async choose(...names) {
      for (const one of names) {
        await push(page.locator(`.hall [data-id="${idOf(one, visit.shown)}"]`))
      }
      visit.own = visit.shown
    },
    push: (name) => push(page.locator('.column').getByRole('button', { name, exact: true })),
    // The clock moves only as long as these words are not there.
    async until(sentence) {
      for (let n = 0; n < 400; n += 1) {
        await quiet()
        if ((await words()).includes(sentence)) return
        await seconds(1)
      }
      throw new Error(`"${sentence}" never came. There is: "${await words()}"`)
    },
  }
  await visit.evening(WEDNESDAY)
  return visit
}

// --- The states: who is there, what the bar then says, and how one gets there -------------------

const and = (first, ...more) => async (visit) => {
  await first(visit)
  for (const one of more) await one(visit)
}
const push = (name) => (visit) => visit.push(name)
const until = (words) => (visit) => visit.until(words)
const click = (...names) => (visit) => visit.choose(...names)
const evening = (id) => (visit) => visit.evening(id)
const later = (seconds) => (visit) => visit.later(seconds)
const offline = (visit) => visit.offline()
// The evening on Monday begins, and the service does not sell it any more.
const begins = async (visit) => {
  await visit.answers({ evenings: { json: evenings.slice(1) } })
  await visit.later(31)
}
const answers = (change) => (visit) => visit.answers(change)

const GUEST = false
const LOGIN = true
const NO_ANSWER = 'No answer yet. The page asks again by itself.'
const OFFLINE = 'This device is offline. The page asks again by itself.'

// seats: six of them, or one. The words are the part of a sentence that is the same for both, and
// that is not there before the last step.
function statesOf(seats) {
  const [first, last] = [seats[0], seats.at(-1)]
  const hold = seats.length === 1 ? 'Hold this seat' : 'Hold 6 seats'
  const chosen = click(...seats)
  const held = and(chosen, push(hold), until('Held for'))
  const heldByGuest = and(chosen, push('Go on as a guest'), until('Held for'))
  const asked = (answer) => and(chosen, answers({ hold: answer }), push(hold))
  const confirmed = (change, ...before) => and(held, answers(change), ...before, push('Confirm'))
  const nobody = { confirm: SILENT, bookings: SILENT }
  const other = click('G 2') // a free seat
  const onThursday = and(evening(THURSDAY), click('A 11'))
  return [
    // They are chosen. Without a login the bar asks who is buying, with one it has a button.
    ...[GUEST, LOGIN].flatMap((who) => {
      const button = who === GUEST ? 'Go on as a guest' : hold
      const pushed = (answer, ...before) => {
        const change = who === GUEST ? { signUp: answer } : { hold: answer }
        return and(chosen, answers(change), ...before, push(button))
      }
      return [
        [who, who === GUEST ? last : hold, chosen],
        [who, 'B 3 is booked. Please choose a free seat.', and(chosen, click('B 3'))],
        [who, 'Somebody else holds B 4.', and(chosen, click('B 4'))],
        ...(seats.length === 6 ? [[who, 'An order has at most 6 seats.', and(chosen, other)]] : []),
        [who, 'An order is for one evening, so', and(chosen, onThursday)],
        [who, `so ${last} is no longer chosen.`, and(click(last), onThursday)],
        [who, 'This evening has begun.', and(evening(MONDAY), chosen, begins, other)],
        [who, 'Too many requests.', pushed(MANY)],
        [who, 'The service cannot reach its data right now.', pushed(DOWN)],
        [who, 'Something went wrong here.', pushed(WRONG)],
        [who, 'The service does not answer. Please try again.', pushed(SILENT)],
        [who, 'This device is offline. Please try again.', pushed(SILENT, offline)],
        [who, NO_ANSWER, pushed(NEVER)],
        [who, OFFLINE, pushed(NEVER, offline)],
      ]
    }),
    [LOGIN, 'J 20 is yours. You have booked it.', and(chosen, click('J 20'))],
    [LOGIN, 'Asking the service.', asked(NEVER)],
    [LOGIN, 'Your login has ended.', asked(LOGIN_ENDED)], // they are still chosen
    [LOGIN, 'That took too long, so nothing is held.', asked(no(410, 'order_ended', 'x'))],
    // Somebody was faster with one of them, with two, and so on up to all.
    ...seats.map((_, n) => [LOGIN, 'Somebody was faster:', asked(taken(seats.slice(0, n + 1)))]),

    // They are held.
    [GUEST, 'Held for', heldByGuest],
    [LOGIN, 'Held for', held],
    [LOGIN, 'First confirm th', and(held, other)],
    [LOGIN, `You already hold ${first}.`, and(held, click(first))],
    [LOGIN, 'J 20 is yours. You have booked it.', and(held, click('J 20'))],
    [LOGIN, 'Booking the seat', confirmed({ confirm: NEVER })],
    [LOGIN, `${NO_ANSWER} Nothing can be booked twice.`, confirmed({ confirm: NEVER })],
    [LOGIN, `${OFFLINE} Nothing can be booked twice.`, confirmed({ confirm: NEVER }, offline)],
    [LOGIN, 'The payment was refused.', confirmed({ confirm: REFUSED })],
    [LOGIN, 'Something went wrong. Please', confirmed({ confirm: no(422, 'key_used', 'x') })],
    [LOGIN, 'Nothing is booked yet.', confirmed({ confirm: no(409, 'already_paid', 'x') })],
    [LOGIN, 'The service does not answer. It is not clear yet if', confirmed(nobody)],
    [LOGIN, 'This device is offline. It is not clear yet if', confirmed(nobody, offline)],
    [LOGIN, 'Please ask again first.', and(confirmed(nobody), until('not clear yet'), other)],
    [LOGIN, NO_ANSWER, and(held, answers({ letGo: NEVER }), push('Let go'))],
    [LOGIN, OFFLINE, and(held, answers({ letGo: NEVER }), offline, push('Let go'))],
    [LOGIN, 'No answer. After this time', and(held, answers({ letGo: SILENT }), push('Let go'))],

    // There is only a sentence.
    [LOGIN, `${last} go. `, and(held, push('Let go'))],
    [LOGIN, `Your two minutes are over. ${first}`, and(held, later(121))],
    [LOGIN, ' not booked.', and(held, later(20), answers({ confirm: SILENT }), push('Confirm'))],
    [LOGIN, 'You are logged out.', and(held, push('Log out'))],
    [LOGIN, ' within two minutes.', and(held, answers({ letGo: SILENT }), push('Log out'))],
    [LOGIN, 'look at your bookings.', confirmed({ confirm: SILENT, bookings: LOGIN_ENDED })],
    [LOGIN, 'This order is', asked(no(409, 'already_paid', 'This order is booked already.'))],
    [GUEST, 'B 3 is booked. Please choose a free seat.', click('B 3')],
    [GUEST, 'Somebody else holds B 4.', click('B 4')],
    [LOGIN, 'J 20 is yours. You have booked it.', click('J 20')],
    [GUEST, 'This evening has begun.', and(evening(MONDAY), begins, other)],
    // Nobody can log in as the same guest again, so nothing stays chosen.
    [GUEST, 'Your login has', and(heldByGuest, answers({ confirm: LOGIN_ENDED }), push('Confirm'))],
  ]
}

// --- What is measured, inside the page ----------------------------------------------------------

function measure(day) {
  const bar = document.querySelector('.stays')
  if (!bar) return { share: 0, wrong: ['there is no bar'] }
  document.querySelector('.hall').scrollIntoView({ block: 'center', behavior: 'instant' })
  const box = bar.getBoundingClientRect()
  const wrong = []
  // The page cuts a bar that is too high. So this is the height that it would have without the cut.
  bar.style.maxHeight = 'none'
  const share = (bar.getBoundingClientRect().height / innerHeight) * 100
  bar.style.maxHeight = ''
  if (box.bottom > innerHeight + 0.5) wrong.push('the bar is not on the screen')
  const out = ({ top, bottom, left, right }) =>
    Math.max(box.top - top, bottom - box.bottom, box.left - left, right - box.right)
  for (const button of bar.querySelectorAll('button')) {
    const px = out(button.getBoundingClientRect())
    if (px > 0.1) wrong.push(`"${button.textContent}" is cut by ${px.toFixed(0)} px`)
  }
  const hidden = bar.scrollHeight - bar.clientHeight
  if (hidden > 0) wrong.push(`${hidden} px must be scrolled`)
  if (bar.scrollWidth > bar.clientWidth) wrong.push('it must be scrolled sideways')
  let seen = ''
  let before = null // the end of the words before
  const texts = document.createTreeWalker(bar, NodeFilter.SHOW_TEXT)
  for (let node = texts.nextNode(); node; node = texts.nextNode()) {
    const isUnseen = node.parentElement.closest('h2') // it is only for a screen reader
    if (isUnseen || !node.textContent.trim()) continue
    const range = document.createRange() // the words, without the spaces around them
    range.setStart(node, node.textContent.search(/\S/))
    range.setEnd(node, node.textContent.trimEnd().length)
    const lines = [...range.getClientRects()].filter((r) => r.width > 0)
    if (lines.length > 0) {
      seen += ` ${node.textContent}`
      // In the smallest bar two paragraphs share a line. There must be some space between them.
      const paragraph = node.parentElement.closest('p, button')
      const [start, end] = [lines[0], lines.at(-1)]
      if (before && paragraph !== before.paragraph) {
        const sameLine = start.top < before.end.bottom && start.bottom > before.end.top
        const isClose = Math.abs(start.left - before.end.right) < 2
        if (sameLine && isClose) wrong.push(`no space before "${node.textContent}"`)
      }
      before = { end, paragraph }
    }
    for (const { top, left, width, height } of lines) {
      // The letters fill about the middle of a line. Below and above them there is only air.
      const [first, last] = [top + height * 0.2, top + height * 0.8]
      if (out({ top: first, bottom: last, left, right: left + width }) > 0.1) {
        wrong.push(`"${node.textContent}" is cut`)
        continue
      }
      const isCovered = [0.02, 0.5, 0.98].some((part) => {
        const there = document.elementFromPoint(left + part * width, top + height / 2)
        return !bar.contains(there) || !there.contains(node.parentElement)
      })
      if (isCovered) wrong.push(`something lies over "${node.textContent}"`)
    }
    for (const name of node.textContent.matchAll(/\b[A-J]\s\d+/g)) {
      range.setStart(node, name.index)
      range.setEnd(node, name.index + name[0].length)
      const tops = [...range.getClientRects()].map((r) => Math.round(r.top))
      if (new Set(tops).size > 1) wrong.push(`a line ends inside "${name[0]}"`)
    }
  }
  if (day && !new RegExp(day).test(seen)) wrong.push('it does not name the day of the seats')
  return { share, wrong, seen: seen.trim() }
}

// --- All states, some pages at the same time ----------------------------------------------------

// sets: the names of the seats, see SEATS. all: print every state. Gives back what breaks a rule.
export async function bar(chrome, { sets = Object.keys(SEATS), all = false } = {}) {
  const highest = SIZES.map(() => ({ share: 0, state: '' }))
  const broken = []
  const states = sets.flatMap((set) => statesOf(SEATS[set]).map((one) => [set, ...one]))
  let measured = 0

  async function oneState([set, who, sentence, steps]) {
    const visit = await visitor(chrome, who)
    await steps(visit)
    await visit.until(sentence)
    if (visit.before.includes(sentence)) {
      broken.push(`${set}: "${sentence}" was there before the last step: "${visit.before}"`)
    }
    const hasSeats = (await visit.page.locator('.which').count()) > 0
    const shares = SIZES.map(() => 0)
    for (const elsewhere of hasSeats ? [false, true] : [false]) {
      if (elsewhere) await visit.evening(visit.own === WEDNESDAY ? THURSDAY : WEDNESDAY)
      const map = elsewhere ? 'the map shows another evening' : 'the map shows this evening'
      const day = elsewhere ? EVENINGS[visit.own].day : null
      for (const [at, [width, height]] of SIZES.entries()) {
        await visit.page.setViewportSize({ width, height })
        const { share, wrong, seen } = await visit.page.evaluate(measure, day)
        measured += 1
        shares[at] = Math.max(shares[at], share)
        const state = `${set}, ${map}: ${seen}`
        if (share > highest[at].share) highest[at] = { share, state }
        if (share > BAR_AT_MOST + 0.05) wrong.push(`it takes ${share.toFixed(1)} percent`)
        for (const one of wrong) broken.push(`${width} x ${height}: ${one}. ${state}`)
      }
      if (!(await visit.words()).includes(sentence)) throw new Error(`"${sentence}" is gone`)
    }
    const percent = shares.map((one) => one.toFixed(1).padStart(4)).join('  ')
    const buyer = who === GUEST ? 'a guest' : 'a login'
    if (all) console.log(`  ${percent}  ${set}, ${buyer}: ${sentence}`)
    await visit.page.context().close()
  }

  const waiting = states.values()
  if (all) console.log(`  The bar in percent at ${SIZES.map((one) => one.join(' x ')).join(', ')}`)
  await Promise.all(
    Array.from({ length: PAGES }, async () => {
      for (const state of waiting) await oneState(state)
    }),
  )
  console.log(`  ${measured} measurements of ${states.length} states. The highest bars:`)
  for (const [at, { share, state }] of highest.entries()) {
    console.log(`  ${share.toFixed(1)} percent at ${SIZES[at].join(' x ').padEnd(9)}  ${state}`)
  }
  for (const one of broken) console.log(`  RED  ${one}`)
  return broken
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const begin = Date.now()
  const chrome = await chromium.connectOverCDP(process.env.CHROME_AT)
  const broken = await bar(chrome, { all: true }).finally(() => chrome.close())
  const red = `RED: ${broken.length} times a rule is broken`
  console.log(broken.length ? red : 'GREEN: every rule is kept')
  console.log(`${((Date.now() - begin) / 1000).toFixed(1)} s`)
  process.exitCode = broken.length ? 1 : 0
}
