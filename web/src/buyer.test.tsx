// Who is buying, the hold, the countdown and the ticket. Entries 56 to 58 of docs/decisions.md.

import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MINUTE, SECOND } from './board'
import {
  asGuestOn, buttons, click, closePage, column, evening, EVENINGS, hangs, heard, json, nobody, NOON,
  now, open, pass, press, problem, push, radios, refuse, scrolled, seat, seats, Service, type,
} from './pretend'

let service: Service

beforeEach(async () => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  service = new Service()
  service.map = () => json(seats({ B3: 'held', B4: 'booked' }))
  await open()
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const reload = async () => {
  await closePage()
  await open()
}
const kept = () => JSON.parse(sessionStorage.getItem('seat-rush') ?? 'null')
const label = (row: number, number: number) => seat(row, number)?.getAttribute('aria-label')
const keys = () =>
  service.got.filter((one) => one.what.endsWith('/confirm')).map((one) => one.headers['Idempotency-Key'])
const booked = (booking_id: number, seat_id: number, row: string, number: number) => ({
  booking_id, seat_id, row, number, show_id: 1, title: 'The Evening Show', starts_at: EVENINGS[0]!.starts_at,
})
const C12 = 52
const D5 = 65

async function logIn(name = 'Asha') {
  await push('Log in')
  await type({ name, password: 'long enough' })
  await push('Log in')
}

// --- Who is buying (6.3) ---

test('without a login a click asks who is buying, and holds nothing yet', async () => {
  await click(seat(2, 12))
  expect(now()).toContain('C 12')
  expect(now()).toContain('Wednesday 30 December, 7:30 pm')
  expect(now()).toContain('A guest sees the bookings only in this tab, and for one hour.')
  expect(buttons()).toEqual(['Go on as a guest', 'Log in', 'Sign up'])
  expect(service.got).toEqual([])
})

test('a guest gets an account and the seat, and nobody sees or keeps the password', async () => {
  await asGuestOn(2, 12)
  expect(service.actions()).toEqual(['POST /auth/signup', 'POST /auth/login', `POST /seats/${C12}/hold`])
  const [made, entered, held] = service.got
  expect(made!.body.name).toMatch(/^guest-[a-z2-9]{6}$/)
  expect(made!.body.password).toMatch(/^[a-z2-9]{40}$/)
  expect(entered!.body).toEqual(made!.body)
  expect(held!.headers['Authorization']).toBe('Bearer token-1')

  expect(now()).toContain('Held for 2:00')
  expect(column().textContent).toContain(`You are ${made!.body.name}. A guest sees the bookings only`)
  expect(document.documentElement.outerHTML).not.toContain(made!.body.password)
  expect(sessionStorage.getItem('seat-rush')).not.toContain(made!.body.password)
  expect(localStorage).toHaveLength(0)
})

test('if the name of a guest is taken, the page takes another one', async () => {
  let n = 0
  service.signUp = ({ body }) =>
    ++n < 3 ? problem(409, 'This name is taken.', {}, 'name_taken') : json({ name: body.name }, 201)
  await asGuestOn(2, 12)
  const names = service.got.slice(0, 3).map((one) => one.body.name)
  expect(new Set(names).size).toBe(3)
  expect(now()).toContain('Held for')
})

test('sign up says the rules before the typing, and an error stands at its field', async () => {
  await click(seat(2, 12))
  await push('Sign up')
  for (const words of [
    'C 12', '3 to 20 letters', '8 to 128 characters', 'a made-up name is best',
    'Do not take one that you use somewhere else', 'An account cannot be deleted',
  ]) expect(now()).toContain(words)

  await type({ name: 'a b', password: 'short' })
  await push('Sign up')
  expect(service.got).toEqual([]) // the page sees this by itself
  const wrong = (id: string) => document.querySelector(`#${id}-wrong`)?.textContent
  expect([wrong('name'), wrong('password')]).toEqual([
    'A name has 3 to 20 letters from a to z, digits, - or _.',
    'A password has 8 to 128 characters.',
  ])
  expect(document.activeElement?.id).toBe('name')

  service.signUp = refuse(409, 'name_taken', 'This name is taken.')
  await type({ name: 'asha', password: 'long enough' })
  await push('Sign up')
  expect([wrong('name'), wrong('password')]).toEqual(['This name is taken.', undefined])
  expect(document.querySelector('#name')?.getAttribute('aria-describedby')).toContain('name-wrong')

  service.signUp = ({ body }) => json({ name: body.name }, 201)
  await push('Sign up')
  expect(now()).toContain('Held for 2:00') // and then the seat that was clicked
})

test('a wrong password stands at its field, and a right one shows the bookings', async () => {
  service.logIn = refuse(401, 'wrong_login', 'Name or password is wrong.')
  await logIn()
  expect(document.querySelector('#password-wrong')?.textContent).toBe('Name or password is wrong.')
  service.logIn = () => json({ access_token: 'good' })
  service.bookings = () => json({ bookings: [booked(9, 1, 'A', 1), booked(4, 2, 'A', 2)], more: false })
  await push('Log in')
  expect([...column().querySelectorAll('li')].map((one) => one.textContent)).toEqual([
    'A 1 Wednesday 30 December, 7:30 pm. Booking 9',
    'A 2 Wednesday 30 December, 7:30 pm. Booking 4',
  ])
  expect(column().textContent).toContain('You are asha.')
  expect(column().textContent).not.toContain('A guest sees')
  expect(label(0, 1)).toBe('Row A, seat 1, yours, booked')
})

test('if the answer to a sign up was lost, the account is not lost', async () => {
  service.signUp = nobody
  await push('Sign up')
  await type({ name: 'asha', password: 'long enough' })
  await push('Sign up')
  service.signUp = refuse(409, 'name_taken', 'This name is taken.') // by this very account
  await pass(6 * SECOND)
  expect(column().textContent).toContain('You are asha.')
})

test('after a reload the login and the hold are still there, and the countdown goes on', async () => {
  await asGuestOn(2, 12)
  await pass(17 * SECOND)
  await reload()
  expect(now()).toContain('C 12')
  expect(now()).toMatch(/Held for 1:4[23]/)
  await push('Confirm')
  expect(service.got.at(-1)!.headers['Authorization']).toBe('Bearer token-1')
  expect(now()).toContain('Your ticket')
})

test('if the browser refuses to keep anything, the page works without it', async () => {
  await closePage()
  const refused = vi.spyOn(window, 'sessionStorage', 'get').mockImplementation(() => {
    throw new DOMException('no', 'SecurityError')
  })
  await open()
  await asGuestOn(2, 12)
  await push('Confirm')
  expect(refused).toHaveBeenCalled()
  expect(now()).toContain('Your ticket')
})

test.each(['hold', 'confirm', 'letGo', 'bookings'] as const)(
  'after a 401 the token is removed, and the page says so: %s',
  async (action) => {
    await asGuestOn(2, 12)
    expect(kept().token).toBe('token-1')
    service[action] = refuse(401, 'not_logged_in', 'Please log in.')
    if (action === 'hold') await click(seat(3, 5))
    if (action === 'confirm') await push('Confirm')
    if (action === 'letGo') await push('Let go')
    if (action === 'bookings') await reload()
    expect(kept()).toBeNull()
    expect(now()).toContain('Your login has ended.')
    expect(buttons()).not.toContain('Log out')
  },
)

test('"Log out" lets a living hold go first, and then removes everything', async () => {
  await asGuestOn(2, 12)
  let before
  service.letGo = () => {
    before = kept().token
    return new Response(null, { status: 204 })
  }
  await push('Log out')
  expect(service.actions().at(-1)).toBe(`DELETE /holds/hold-${C12}`)
  expect(service.got.at(-1)!.headers['Authorization']).toBe('Bearer token-1')
  expect(before).toBe('token-1')
  expect(kept()).toBeNull()
  expect(now()).toContain('You are logged out. C 12 is free again.')
  expect(buttons()).toEqual(['Log in', 'Sign up'])
})

// --- The hold and the countdown (6.4) ---

test.each([-7, 0, 7])('the clock of the visitor is wrong by %i minutes', async (minutes) => {
  service.clock = minutes * MINUTE
  await asGuestOn(2, 12)
  expect(now()).toContain('Held for 2:00')
  await pass(77 * SECOND)
  expect(now()).toContain('Held for 0:43')
  await pass(43 * SECOND)
  expect(now()).toContain('Your two minutes are over. C 12 is free again.')
})

test('the countdown begins when the request was sent, not when the answer came', async () => {
  const hold = service.hold
  service.hold = async (got) => {
    const answer = await hold(got)
    await new Promise((resolve) => setTimeout(resolve, 8 * SECOND))
    return answer
  }
  await asGuestOn(2, 12)
  await pass(8 * SECOND)
  expect(now()).toContain('Held for 1:52')
})

test('the own hold comes back after a lost answer, with the seconds that are left', async () => {
  service.hold = nobody
  await asGuestOn(2, 12)
  service.hold = () => json({ hold_id: 'first', seat_id: C12, ends_at: '', seconds_left: 114.6 })
  await pass(5 * SECOND)
  expect(now()).toContain('Held for 1:55')
})

test('an old service does not send the seconds: then the page uses ends_at', async () => {
  service.hold = () =>
    json({ hold_id: 'h', seat_id: C12, ends_at: new Date(Date.now() + 90 * SECOND).toISOString() }, 201)
  await asGuestOn(2, 12)
  expect(now()).toContain('Held for 1:30')
})

test('no answer to "Confirm": the same key again, and it says that nothing is booked twice', async () => {
  await asGuestOn(2, 12)
  service.confirm = nobody
  await push('Confirm')
  await pass(12 * SECOND)
  expect(now()).toContain('No answer yet. The page asks again by itself. Nothing can be booked twice.')
  service.confirm = refuse(503, 'database_down')
  await pass(5 * SECOND)
  service.confirm = () => json({ booking_id: 17 }, 201)
  await pass(5 * SECOND)
  expect(now()).toContain('Your ticket')
  expect(keys().length).toBeGreaterThanOrEqual(4)
  expect(new Set(keys()).size).toBe(1)
})

test('no answer for two minutes: the page looks into the bookings', async () => {
  await asGuestOn(2, 12)
  service.confirm = nobody
  service.bookings = () => json({ bookings: [booked(23, C12, 'C', 12)], more: false })
  await push('Confirm')
  await pass(110 * SECOND)
  expect(service.count('GET /me/bookings')).toBe(0)
  await pass(10 * SECOND)
  expect(service.count('GET /me/bookings')).toBe(1)
  expect(now()).toContain('Your ticket')
  expect(now()).toContain('23')
})

test('no answer for two minutes, and it is not in the bookings', async () => {
  await asGuestOn(2, 12)
  service.confirm = hangs
  await push('Confirm')
  await pass(2 * MINUTE + 5 * SECOND)
  expect(service.count('GET /me/bookings')).toBe(1)
  expect(now()).toContain('Your two minutes are over. C 12 is free again.')
  expect(label(2, 12)).toBe('Row C, seat 12, free')
})

test('if the bookings do not answer either, it stays unclear, and one can ask again', async () => {
  await asGuestOn(2, 12)
  service.confirm = nobody
  service.bookings = nobody
  await push('Confirm')
  await pass(3 * MINUTE)
  expect(now()).toContain('It is not clear yet if C 12 is booked.')
  expect(now()).not.toContain('two minutes are over')
  await click(seat(3, 5))
  expect(now()).toContain('Please ask again first.')
  service.confirm = () => json({ booking_id: 17 }, 201)
  await push('Ask again')
  expect(now()).toContain('Your ticket')
  expect(new Set(keys()).size).toBe(1)
})

test('it was unclear, and later the bookings say no', async () => {
  await asGuestOn(2, 12)
  service.confirm = nobody
  service.bookings = nobody
  await push('Confirm')
  await pass(3 * MINUTE)
  service.bookings = () => json({ bookings: [], more: false })
  await push('Ask again')
  await pass(2 * MINUTE)
  expect(now()).toContain('Your two minutes are over, and C 12 is not booked.')
})

test('a reload while "Confirm" has no answer: it goes on with the same key', async () => {
  await asGuestOn(2, 12)
  service.confirm = nobody
  await push('Confirm')
  service.confirm = () => json({ booking_id: 17 }, 201)
  await reload()
  expect(now()).toContain('Your ticket')
  expect(new Set(keys()).size).toBe(1)
})

test('only a refused payment gets a new key', async () => {
  await asGuestOn(2, 12)
  service.confirm = refuse(402, 'payment_refused', 'Try again with a new Idempotency-Key.')
  await push('Confirm')
  expect(now()).toContain('The payment was refused. You still hold the seat, so please try again.')
  expect(now()).not.toContain('Idempotency-Key')
  service.confirm = () => json({ booking_id: 17 }, 201)
  await push('Confirm')
  expect(new Set(keys()).size).toBe(2)
  expect(now()).toContain('Your ticket')
})

test('somebody was faster: the page says so, and asks for the map at once', async () => {
  service.hold = refuse(409, 'seat_taken', 'This seat is taken.')
  await click(seat(2, 12))
  const maps = await service.during(() => push('Go on as a guest'), '/shows/1/seats')
  expect(now()).toContain('Somebody was faster: C 12 is taken.')
  expect(maps).toBe(1)
  // The map can be a copy that is one second old, so the page asks once more after two seconds.
  expect(await service.during(pass(3 * SECOND), '/shows/1/seats')).toBe(1)
})

test('another seat: first the new one is held, and only then the old one is let go', async () => {
  await asGuestOn(2, 12)
  let answer!: (response: Response) => void
  const hold = service.hold
  service.hold = () => new Promise((resolve) => (answer = resolve))
  await click(seat(3, 5))
  expect(service.actions().at(-1)).toBe(`POST /seats/${D5}/hold`)
  expect(service.count('DELETE')).toBe(0)
  expect(now()).toContain('C 12') // still there
  await act(async () => answer(await hold(service.got.at(-1)!)))
  expect(service.actions().slice(-2)).toEqual([`POST /seats/${D5}/hold`, `DELETE /holds/hold-${C12}`])
  expect(now()).toContain('D 5')
})

test('if the new seat is taken, the old one stays', async () => {
  await asGuestOn(2, 12)
  service.hold = refuse(409, 'seat_taken', 'This seat is taken.')
  await click(seat(3, 5))
  expect(now()).toContain('Somebody was faster: D 5 is taken. You still hold C 12.')
  expect(now()).toContain('Held for')
  expect(service.count('DELETE')).toBe(0)
})

test('after letting go the seat is free again', async () => {
  await asGuestOn(2, 12)
  await push('Let go')
  expect(service.actions().at(-1)).toBe(`DELETE /holds/hold-${C12}`)
  expect(now()).toContain('You let C 12 go. It is free again.')
  expect(kept().hold).toBeNull()
})

test('the ticket has everything, and "My bookings" has the newest first', async () => {
  await logIn()
  service.bookings = () => json({ bookings: [], more: false })
  await click(seat(2, 12))
  await push('Confirm')
  await click(seat(3, 5))
  service.confirm = () => json({ booking_id: 18 }, 201)
  await push('Confirm')
  const ticket = document.querySelector('.ticket')!.textContent
  for (const words of [
    'The Evening Show', 'Wednesday 30 December', '7:30 pm in India', 'RowD', 'Seat5', 'Booking18',
  ]) expect(ticket).toContain(words)
  expect([...column().querySelectorAll('li')].map((one) => one.textContent)).toEqual([
    'D 5 Wednesday 30 December, 7:30 pm. Booking 18',
    'C 12 Wednesday 30 December, 7:30 pm. Booking 17',
  ])
})

test('the map marks the own seats at once, without the next answer of the service', async () => {
  service.map = hangs // from now on there is no new map
  await asGuestOn(2, 12)
  expect(label(2, 12)).toBe('Row C, seat 12, yours, held')
  expect(seat(2, 12)!.className).toContain('yours')
  await push('Confirm')
  expect(label(2, 12)).toBe('Row C, seat 12, yours, booked')
  expect(seat(2, 12)!.className).toContain('yours')
})

test('the column names the evening of the seat, also when another evening is on the screen', async () => {
  service.evenings = () => json([...EVENINGS, evening(4, '2027-01-02T19:30:00+05:30')])
  await asGuestOn(2, 12)
  await click(radios()[2])
  expect(document.querySelector('.field h2')?.textContent).toContain('Friday 1 January')
  expect(now()).toContain('Wednesday 30 December')
})

test('a click on a held or a booked seat says what it is', async () => {
  await click(seat(1, 3))
  expect(now()).toContain('Somebody else holds B 3. It can be free again within two minutes.')
  await click(seat(1, 4))
  expect(now()).toContain('B 4 is booked. Please choose a free seat.')
  await asGuestOn(2, 12)
  await click(seat(2, 12))
  expect(now()).toContain('You already hold C 12.')
  await push('Confirm')
  await click(seat(2, 12))
  expect(now()).toContain('C 12 is yours. You have booked it.')
  expect(service.count('POST /seats')).toBe(1)
})

test('two quick clicks send one request', async () => {
  await logIn()
  await act(async () => {
    seat(2, 12)!.click()
    seat(2, 12)!.click()
    seat(3, 5)!.click()
  })
  expect(service.count('POST /seats')).toBe(1)
  await act(async () => {
    const confirm = [...column().querySelectorAll('button')].find((one) => one.textContent === 'Confirm')!
    confirm.click()
    confirm.click()
  })
  expect(keys()).toHaveLength(1)
})

// --- A mistake in the page (entry 59) ---

test('"Back" and a finished form leave the page as it was', async () => {
  await click(seat(2, 12))
  for (const form of ['Sign up', 'Log in']) {
    await push(form)
    expect(scrolled.at(-1)?.tagName).toBe('FORM')
    await push('Back')
    expect(now()).toContain('Who is buying?')
    expect(document.querySelectorAll('[role=gridcell]')).toHaveLength(200)
  }
})

test('if drawing fails, there is a sentence and a button, and a reload brings the hold back', async () => {
  await asGuestOn(2, 12)
  vi.spyOn(console, 'error').mockImplementation(() => {}) // React writes the mistake there
  service.evenings = () => json([evening(1, 'no time at all')])
  let again = 0
  await closePage()
  await open(() => (again += 1))
  expect(document.body.textContent).toBe(
    'This page made a mistake and cannot go on. Load the page again',
  )
  await click(document.querySelector('[role=alert] button'))
  expect(again).toBe(1)

  service.evenings = () => json(EVENINGS)
  await reload()
  expect(now()).toContain('C 12')
  expect(now()).toContain('Held for')
})

test('a broken hold in sessionStorage does not break the page', async () => {
  await asGuestOn(2, 12)
  const good = kept()
  await closePage()
  for (const place of [undefined, {}, { ...good.hold.place, starts_at: 'never' }]) {
    sessionStorage.setItem('seat-rush', JSON.stringify({ ...good, hold: { ...good.hold, place } }))
    await reload()
    expect(now()).toContain('Choose a free seat.')
  }
})

// --- The keyboard and a screen reader (part 5) ---

test.each(['Enter', ' '])('the key "%s" on a seat does the same as a click', async (key) => {
  await act(async () => seat(2, 12)!.focus())
  await press(key)
  expect(now()).toContain('Who is buying?')
  expect(now()).toContain('C 12')
})

test('the next Tab after the map reaches the buttons', async () => {
  // jsdom cannot press a real Tab. So this looks at the order of everything that a Tab can reach.
  const stops = () =>
    [...document.querySelectorAll<HTMLElement>('a, button, input, [tabindex]')].filter((one) => one.tabIndex === 0)
  const next = () => stops()[stops().findIndex((one) => one.role === 'gridcell') + 1]?.textContent
  await click(seat(2, 12))
  expect(next()).toBe('Go on as a guest')
  await push('Go on as a guest')
  expect(next()).toBe('Confirm')
})

test('a screen reader hears an error at a field, also if the focus is there already', async () => {
  await push('Log in')
  expect(document.activeElement?.id).toBe('name')
  service.logIn = refuse(401, 'wrong_login', 'Name or password is wrong.')
  await type({ name: 'asha', password: 'long enough' })
  const before = heard()
  await push('Log in')
  expect(document.activeElement?.id).toBe('password') // the focus went there and reads it
  expect(heard()).toBe(before) // so it is not said twice
  await push('Log in')
  expect(document.activeElement?.id).toBe('password')
  expect(heard()).toBe('Name or password is wrong.')
})

test('when the button is gone, the focus stays in the column', async () => {
  await click(seat(2, 12))
  await act(async () => column().querySelector('button')!.focus())
  await push('Go on as a guest')
  expect(document.activeElement?.id).toBe('your-seat')
})

test('a screen reader hears each result once, and the time three times', async () => {
  const all: string[] = []
  const place = document.querySelector('.column [role=status]')!
  const listen = new MutationObserver(() => all.push(heard()))
  listen.observe(place, { childList: true, subtree: true, characterData: true })
  await asGuestOn(2, 12)
  // The countdown on the screen stands in no place that speaks by itself.
  expect(now()).toContain('Held for 2:00')
  const speaks = '[role=status], [role=alert], [role=timer], [aria-live]'
  expect(document.querySelectorAll(`.now :is(${speaks})`)).toHaveLength(0)
  await pass(2 * MINUTE)
  listen.disconnect()
  expect(all).toEqual([
    'Who is buying C 12? The next Tab after the map reaches the answers.',
    'C 12 is held for you for 2 minutes.',
    'C 12 is held for 30 seconds more.',
    'Your two minutes are over. C 12 is free again.',
  ])
})
