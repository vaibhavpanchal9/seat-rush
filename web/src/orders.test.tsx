// Several seats in one order: the rules b to g and i of entry 85 of docs/decisions.md. Rule a is in
// chosen.test.tsx, and rule h needs a real Chrome.

import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MINUTE, SECOND } from './board'
import {
  booking, buttons, choose, chosen, click, closePage, hangs, idIn, json, logIn, look, lost,
  myBookings, nobody, NOON, now, open, pass, push, radios, refuse, seats, Service, taken, ticket,
  type,
} from './pretend'

let service: Service

beforeEach(async () => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  service = new Service()
  await open()
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const [A11, B13, C15, D17, E19, F20] = [11, 33, 55, 77, 99, 120]
const SIX = ['A11', 'B13', 'C15', 'D17', 'E19', 'F20']

const sent = (method: string) => service.got.filter((one) => one.what.startsWith(method))
// The numbers of the orders that the page asked for, and the seats in them.
const numbers = () => sent('PUT').map((one) => idIn(one.what))
const asked = () => sent('PUT').map((one) => one.body.seat_ids)
const reload = async () => {
  await closePage()
  await open()
}
// For two minutes no request arrives. Only the last one does, but its answer gets lost.
const silentUntilTheLast = async () => {
  const { hold } = service
  service.hold = nobody
  await push('Hold 3 seats')
  await pass(112 * SECOND)
  service.hold = lost(hold)
  await pass(4 * SECOND)
  service.hold = hold
}

// --- Rule b: who is buying ---

test('a guest answers one question, and all seats are held with one request', async () => {
  await choose('F20', 'A11', 'B13')
  expect(buttons()).toEqual(['Go on as a guest', 'Log in', 'Sign up'])
  expect(service.got).toEqual([])
  await push('Go on as a guest')
  expect(asked()).toEqual([[A11, B13, F20]]) // the smallest number first
  expect(now()).toContain('A 11, B 13 and F 20')
  expect(now()).toContain('Held for 2:00')
  expect(now()).toContain('After that they are free again.')
  expect(look('B13')).toEqual(['seat yours', 'Row B, seat 13, yours, held'])
})

test('with a login there is one click more, because only the buyer knows when it is enough', async () => {
  await logIn()
  await choose('A11')
  expect(buttons()).toContain('Hold this seat')
  await choose('B13', 'C15')
  expect(sent('PUT')).toEqual([])
  await push('Hold 3 seats')
  expect(asked()).toEqual([[A11, B13, C15]])
  expect(now()).toContain('Held for 2:00')
})

test.each(['Log in', 'Sign up'])('"%s" answers the question too, and then they are held', async (way) => {
  await choose('A11', 'B13')
  await push(way)
  await type({ name: 'asha', password: 'long enough' })
  await push(way)
  expect(asked()).toEqual([[A11, B13]])
  expect(now()).toContain('Held for 2:00')
})

// --- Rule c: all or none ---

test('somebody was faster: their seats are named, and the others stay chosen', async () => {
  await logIn()
  await choose('A11', 'B13', 'C15', 'D17')
  const { hold } = service
  service.hold = taken(B13, D17)
  await push('Hold 4 seats')
  expect(now()).toContain('Somebody was faster: B 13 and D 17 are taken. The others are not held yet.')
  expect(chosen()).toEqual([String(A11), String(C15)])
  service.hold = hold
  await pass(10 * SECOND)
  expect(sent('PUT')).toHaveLength(1) // two seats may not be enough, and only the buyer knows that
  await push('Hold 2 seats')
  expect(asked()[1]).toEqual([A11, C15])
  expect(numbers()[1]).not.toBe(numbers()[0]) // this is another order
  expect(now()).toContain('Held for 2:00')
})

test('somebody was faster with all seats but one, and with all', async () => {
  await logIn()
  await choose('A11', 'B13')
  service.hold = taken(A11)
  await push('Hold 2 seats')
  expect(now()).toContain('Somebody was faster: A 11 is taken. B 13 is not held yet.')
  service.hold = taken(B13)
  await push('Hold this seat')
  expect(now()).toContain('Somebody was faster: B 13 is taken.')
  expect(now()).not.toContain('not held yet')
  expect(buttons()).toEqual(['Log out'])
})

// --- Rule d: the number of the order ---

test('a lost answer: the same number again, and the end has not moved', async () => {
  await logIn()
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = lost(hold) // the service holds them, and nobody hears it
  await push('Hold 2 seats')
  await pass(4 * SECOND)
  expect(now()).toContain('No answer yet. The page asks again by itself.')
  service.hold = hold
  await pass(SECOND)
  expect(now()).toContain('Held for 1:55')
  expect(numbers()).toHaveLength(2)
  expect(new Set(numbers()).size).toBe(1)
})

test.each([
  [429, 'too_many_requests'],
  [503, 'database_down'],
])('after a lost answer a %i is not the end, because the seats may be held', async (status, code) => {
  await logIn()
  await choose(...SIX)
  const { hold } = service
  service.hold = lost(hold)
  await push('Hold 6 seats')
  expect(asked()).toEqual([[A11, B13, C15, D17, E19, F20]])
  service.hold = refuse(status, code, 'Not now.', { 'Retry-After': '12' })
  await pass(5 * SECOND)
  expect(now()).toContain('No answer yet. The page asks again by itself.')
  expect(now()).not.toContain('Not now.')
  service.hold = hold
  await pass(11 * SECOND)
  expect(sent('PUT')).toHaveLength(2) // it waits as long as Retry-After says
  await pass(SECOND)
  expect(now()).toContain('Held for 1:43')
  expect(new Set(numbers()).size).toBe(1)
})

test('a 429 at once is an answer: the page says it, and the choice stays', async () => {
  await logIn()
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = refuse(429, 'too_many_requests', 'Too many requests. Try again in 23 seconds.')
  await push('Hold 2 seats')
  expect(now()).toContain('Too many requests. Try again in 23 seconds.')
  expect(chosen()).toHaveLength(2)
  service.hold = hold
  await push('Hold 2 seats')
  expect(now()).toContain('Held for 2:00')
})

test('no answer for two minutes: the next click has the same number and finds the order', async () => {
  await logIn()
  await choose('A11', 'B13', 'C15')
  await silentUntilTheLast()
  expect(now()).toContain('The service does not answer. Please try again.')
  await choose('B13')
  await choose('B13') // the same seats in another order are the same order
  await push('Hold 3 seats')
  expect(now()).toContain('Held for 1:59')
  expect(new Set(numbers()).size).toBe(1)
  expect(sent('DELETE')).toEqual([])
})

test('for other seats the old order is let go first, because it may hold some of them', async () => {
  await logIn()
  await choose('A11', 'B13', 'C15')
  await silentUntilTheLast()
  service.map = () => json(seats({ A11: 'held', B13: 'held', C15: 'held' })) // by this very buyer
  await pass(5 * SECOND)
  await choose('C15')
  service.map = hangs
  await push('Hold 2 seats')
  expect(service.actions().slice(-2)).toEqual([
    `DELETE /orders/${numbers()[0]}`,
    `PUT /orders/${numbers().at(-1)}`,
  ])
  expect(numbers().at(-1)).not.toBe(numbers()[0])
  expect(now()).toContain('Held for 2:00')
  expect(look('C15')[0]).toBe('seat free') // it was given back, although the map is an old one
})

test('if the old order cannot be let go, the page does not ask for the new seats', async () => {
  await logIn()
  await choose('A11', 'B13', 'C15')
  await silentUntilTheLast()
  await choose('C15')
  const { letGo } = service
  const before = sent('PUT').length
  service.letGo = refuse(503, 'database_down', 'Try again in a moment.')
  await push('Hold 2 seats')
  await pass(MINUTE)
  expect(now()).toContain('No answer yet. The page asks again by itself.')
  await pass(MINUTE)
  expect(now()).toContain('Try again in a moment.')
  expect(sent('PUT')).toHaveLength(before)
  expect(chosen()).toHaveLength(2)
  service.letGo = letGo
  await push('Hold 2 seats')
  expect(now()).toContain('Held for 2:00')
})

test('an old order that never arrived is no reason to wait', async () => {
  await logIn()
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = refuse(500, 'unexpected', 'Something went wrong here.')
  await push('Hold 2 seats')
  expect(now()).toContain('Something went wrong here.')
  service.hold = hold
  await choose('B13')
  await push('Hold this seat')
  expect(sent('DELETE')).toHaveLength(1) // 404
  expect(asked().at(-1)).toEqual([A11])
  expect(now()).toContain('Held for 2:00')
})

test('the two minutes of a lost order are over: the page says so, and the next try is new', async () => {
  await logIn()
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = lost(hold)
  await push('Hold 2 seats')
  await pass(119 * SECOND)
  service.hold = hold
  await pass(SECOND)
  await push('Hold 2 seats')
  expect(now()).toContain('That took too long, so nothing is held. Please try again.')
  expect(chosen()).toHaveLength(2)
  await push('Hold 2 seats')
  expect(now()).toContain('Held for 2:00')
  expect(new Set(numbers()).size).toBe(2)
})

test('a reload while there is no answer: the seats are still chosen, with the same number', async () => {
  await logIn()
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = lost(hold)
  await push('Hold 2 seats')
  service.hold = hold
  service.map = () => json(seats({ A11: 'held', B13: 'held' })) // by this very buyer
  await reload()
  expect(now()).toContain('A 11 and B 13')
  await choose('A11')
  await choose('A11') // nobody else holds it, as far as the page knows
  expect(now()).not.toContain('Somebody else')
  expect(sent('PUT')).toHaveLength(1) // nothing is held without a click
  await push('Hold 2 seats')
  expect(now()).toMatch(/Held for 1:59|Held for 2:00/)
  expect(new Set(numbers()).size).toBe(1)
})

test('after a clear answer a reload brings no old choice back', async () => {
  await logIn()
  await choose('A11', 'B13')
  service.hold = taken(A11, B13)
  await push('Hold 2 seats')
  await reload()
  expect(now()).toContain('Choose up to 6 free seats')
})

test.each([
  ['Confirm', 'confirm'],
  ['a reload', 'bookings'],
] as const)('the login ends (%s): the same buyer gets the same order back', async (way, action) => {
  await logIn()
  await choose('A11', 'B13', 'C15')
  await push('Hold 3 seats')
  await pass(20 * SECOND)
  const real = service[action]
  service[action] = refuse(401, 'not_logged_in')
  if (way === 'Confirm') await push('Confirm')
  else await reload()
  service[action] = real
  expect(now()).toContain('Your login has ended.')
  expect(now()).toContain('A 11, B 13 and C 15')
  await logIn()
  expect(now()).toMatch(/Held for 1:(39|40)/)
  expect(new Set(numbers()).size).toBe(1)
  expect(sent('DELETE')).toEqual([])
})

test('the login ends, and somebody else logs in: a new number', async () => {
  await logIn('Asha')
  await choose('A11', 'B13')
  const { hold } = service
  service.hold = refuse(401, 'not_logged_in')
  await push('Hold 2 seats')
  service.hold = hold
  expect(now()).toContain('Your login has ended.')
  await logIn('Ravi')
  expect(now()).toContain('Held for 2:00')
  expect(numbers()).toHaveLength(2)
  expect(new Set(numbers()).size).toBe(2)
  // And not with the seats of the one before.
  expect(service.orders.get(numbers()[1]!)!.buyer).toBe('ravi')
})

test('the login ends at a held order, and somebody else logs in: the seats are taken', async () => {
  await logIn('Asha')
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.confirm = refuse(401, 'not_logged_in')
  await push('Confirm')
  await logIn('Ravi')
  expect(now()).toContain('Somebody was faster: A 11 and B 13 are taken.')
  expect(now()).not.toContain('belongs to another order')
})

test('nobody can log in as a guest again, so the seats of a guest are not chosen any more', async () => {
  await choose('A11', 'B13')
  await push('Go on as a guest')
  service.confirm = refuse(401, 'not_logged_in')
  await push('Confirm')
  expect(now()).toContain('Your login has ended.')
  expect(now()).toContain('Choose up to 6 free seats')
  expect(chosen()).toEqual([])
})

test('no answer to "Let go": the seats are held until their time is over', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.letGo = nobody
  await push('Let go')
  await pass(4 * SECOND)
  expect(now()).toContain('No answer yet. The page asks again by itself.')
  await pass(112 * SECOND)
  expect(now()).toContain('No answer. After this time they are free.')
  expect(now()).toContain('Held for 0:04')
  await pass(4 * SECOND)
  expect(now()).toContain('Your two minutes are over. A 11 and B 13 are free again.')
})

test('the login ends at "Let go": later the old order goes first', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  const { letGo } = service
  service.letGo = refuse(401, 'not_logged_in')
  await push('Let go')
  service.letGo = letGo
  expect(now()).toContain('Your login has ended.')
  expect(chosen()).toEqual([]) // nobody wants them any more
  await logIn()
  await choose('B13', 'C15')
  await push('Hold 2 seats')
  expect(asked()).toEqual([[A11, B13], [B13, C15]])
  expect(now()).toContain('Held for 2:00')
})

test('after "Confirm" without an answer an ended login keeps nothing: only the bookings know', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.confirm = lost(service.confirm)
  await push('Confirm')
  service.confirm = refuse(401, 'not_logged_in')
  await pass(5 * SECOND)
  expect(now()).toContain('Your login has ended. Log in again and look at your bookings.')
  expect(now()).not.toContain('A 11')
  await logIn()
  expect(myBookings()).toEqual(['A 11 and B 13 Wednesday 30 December, 7:30 pm. Bookings 17 and 18'])
})

test('"Log out" also lets an order go that has no clear answer yet', async () => {
  await logIn()
  await choose('A11', 'B13', 'C15')
  await silentUntilTheLast()
  await push('Log out')
  expect(service.actions().at(-1)).toBe(`DELETE /orders/${numbers()[0]}`)
  expect(now()).toContain('You are logged out.')
  expect(now()).not.toContain('A 11') // the page does not know if they were held
  expect(service.orders.get(numbers()[0]!)!.ends).toBeLessThanOrEqual(Date.now())
})

// --- Rule e: one order at a time ---

test('while seats are held, no other seat can be chosen', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  const before = service.got.length
  await choose('C15')
  expect(now()).toContain('First confirm these seats, or let them go.')
  await choose('A11')
  expect(now()).toContain('You already hold A 11.')
  expect(chosen()).toEqual([])
  expect(service.got).toHaveLength(before)
  await push('Let go')
  expect(now()).toContain('You let A 11 and B 13 go. They are free again.')
  await choose('C15')
  await push('Hold this seat')
  await choose('A11')
  expect(now()).toContain('First confirm this seat, or let it go.')
})

// --- Rule f: what is newer ---

test('seats that were given back look free at once, although the map is an old copy', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.map = () => json(seats({ A11: 'held', B13: 'held' }))
  await pass(6 * SECOND)
  await push('Let go') // this answer of the map is still the old one
  expect([look('A11')[0], look('B13')[0]]).toEqual(['seat free', 'seat free'])
  await choose('A11')
  expect(chosen()).toEqual([String(A11)])
  await pass(3 * SECOND) // now the map is newer than what the service said, and it counts again
  expect(look('B13')[0]).toBe('seat held')
})

test('a taken seat looks taken at once, although the map is an old copy', async () => {
  await logIn()
  await choose('A11', 'B13')
  service.hold = taken(B13)
  await push('Hold 2 seats') // the map still says that it is free
  expect([look('A11')[0], look('B13')[0]]).toEqual(['seat chosen', 'seat held'])
  await choose('B13')
  expect(now()).toContain('Somebody else holds B 13.')
  await pass(3 * SECOND)
  expect(look('B13')[0]).toBe('seat free')
})

test('it also counts if the map does not answer at all', async () => {
  await logIn()
  await choose('A11', 'B13')
  service.map = hangs
  service.hold = taken(B13)
  await push('Hold 2 seats')
  expect(look('B13')[0]).toBe('seat held')
})

test('"Log out" gives the seats back too', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.map = () => json(seats({ A11: 'held', B13: 'held' }))
  await pass(6 * SECOND)
  await push('Log out')
  expect(now()).toContain('You are logged out. A 11 and B 13 are free again.')
  expect(look('A11')[0]).toBe('seat free')

  await logIn()
  await choose('C15')
  await push('Hold this seat')
  service.letGo = nobody
  await push('Log out')
  expect(now()).toContain('C 15 is free again within two minutes.')
})

// --- Rule g: the ticket ---

test('one ticket with a number for every seat, and one line in "My bookings"', async () => {
  await logIn()
  await choose('B14', 'C5', 'B12', 'B13')
  await push('Hold 4 seats')
  await push('Confirm')
  expect(now()).toContain('Your ticket')
  expect(ticket()).toContain('B 12 to 14 and C 5')
  expect(ticket()).toContain(
    'Seat B 12Booking 17Seat B 13Booking 18Seat B 14Booking 19Seat C 5Booking 20',
  )
  expect(myBookings()).toEqual([
    'B 12 to 14 and C 5 Wednesday 30 December, 7:30 pm. Bookings 17, 18, 19 and 20',
  ])
  await choose('A11')
  await push('Hold this seat')
  await push('Confirm')
  expect(ticket()).toContain('Seat A 11Booking 21')
  await reload()
  expect(myBookings()).toEqual([
    'A 11 Wednesday 30 December, 7:30 pm. Booking 21',
    'B 12 to 14 and C 5 Wednesday 30 December, 7:30 pm. Bookings 17, 18, 19 and 20',
  ])
})

test('a list that was asked for before the booking does not hide it', async () => {
  let answer = () => {}
  const old = json({ bookings: [booking(9, 1)], more: false })
  service.bookings = () => new Promise((resolve) => (answer = () => resolve(old)))
  await logIn() // the list is on its way
  const first = answer
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  await push('Confirm')
  await act(async () => first())
  expect(myBookings().map((one) => one.replace('Wednesday 30 December, 7:30 pm. ', ''))).toEqual([
    'A 11 and B 13 Bookings 17 and 18',
    'A 1 Booking 9',
  ])
})

test('seats that were booked alone, with version 1.1, have a line of their own', async () => {
  service.bookings = () =>
    json({
      bookings: [booking(9, 1), booking(8, 3, 'x'), booking(7, 2, 'x'), booking(4, 2)],
      more: false,
    })
  await logIn()
  expect(myBookings().map((one) => one.replace('Wednesday 30 December, 7:30 pm. ', ''))).toEqual([
    'A 1 Booking 9',
    'A 2 and A 3 Bookings 7 and 8',
    'A 2 Booking 4',
  ])
})

test('no answer to "Confirm": the ticket from the bookings has its seats in order', async () => {
  await logIn()
  await choose('A1')
  await push('Hold this seat')
  await push('Confirm')
  await choose('C15', 'A11', 'B13')
  await push('Hold 3 seats')
  service.confirm = lost(service.confirm) // it is booked, and nobody hears it
  await push('Confirm')
  await pass(2 * MINUTE + 5 * SECOND) // the list has the newest first: C 15, B 13, A 11, A 1
  expect(ticket()).toContain('A 11, B 13 and C 15')
  expect(ticket()).toContain('Seat A 11Booking 18Seat B 13Booking 19Seat C 15Booking 20')
  expect(ticket()).not.toContain('A 1B') // the other booking is not on it
  expect(ticket()).not.toContain('Booking 17')
  expect(myBookings()).toHaveLength(2)
})

test('after two minutes nothing is booked: the page names all seats', async () => {
  await logIn()
  await choose('A11', 'B13')
  await push('Hold 2 seats')
  service.confirm = nobody
  service.bookings = nobody
  await push('Confirm')
  await pass(3 * MINUTE)
  expect(now()).toContain('It is not clear yet if the seats are booked.')
  await choose('C15')
  expect(now()).toContain('It is not clear yet if the seats are booked. Please ask again first.')
  service.bookings = () => json({ bookings: [], more: false })
  await push('Ask again')
  await pass(2 * MINUTE)
  expect(now()).toContain('Your two minutes are over, and A 11 and B 13 are not booked.')
})

// --- Rule h: the wrong day. The size of the bar is measured in Chrome ---

test('if the map shows another evening, the day stands beside the seats', async () => {
  const day = () => document.querySelector('.elsewhere .day')?.textContent
  await choose('A11', 'B13')
  expect(day()).toBeUndefined()
  await click(radios()[2])
  expect(day()).toBe('Wed 30')
  await push('Go on as a guest')
  expect(now()).toContain('Held for')
  expect(day()).toBe('Wed 30')
  await click(radios()[0])
  expect(day()).toBeUndefined()
})

// --- Rule i: a line never ends between a row and its number ---

test('no seat has a normal space in its name, wherever it stands', async () => {
  const all: string[] = []
  const see = () => all.push(document.body.textContent!)
  await logIn()
  await choose('B12', 'B13', 'B14', ...SIX.slice(3))
  see()
  service.hold = taken(D17, E19)
  await push('Hold 6 seats')
  see()
  service.hold = new Service().hold // a service that has forgotten everything
  await push('Hold 4 seats')
  see()
  await push('Let go')
  see()
  await choose('A1')
  await push('Hold this seat')
  service.confirm = ({ what }) =>
    json({ order_id: idIn(what), bookings: [{ booking_id: 5, seat_id: 1 }] }, 201)
  await push('Confirm')
  see()
  const words = all.join('\n')
  expect(words.match(/[A-J]\u00a0\d+/g)!.length).toBeGreaterThan(20)
  expect(words).toContain('to\u00a014')
  expect(words.match(/\b[A-J] \d+/g)).toBeNull()
})
