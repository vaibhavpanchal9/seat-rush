// Choosing: rule a of entry 85 of docs/decisions.md, and how a chosen seat looks, rule a of entry
// 78. The rules about sizes and places are checked in a real Chrome, by walk/look.mjs.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { seatNames } from './buyer'
import { SECOND } from './board'
import {
  asGuestOn, choose, chosen, click, closePage, evening, EVENINGS, hangs, heard, json, logIn, look,
  NOON, now, open, pass, push, radios, scrolled, seat, seats, Service, taken, text,
} from './pretend'

let service: Service

beforeEach(async () => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  service = new Service()
  service.map = ({ what }) => json(seats({ B3: 'held', B4: 'booked' }, Number(what.split('/')[2])))
  await open()
  scrolled.length = 0
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const C12 = seat.bind(null, 2, 12)
const D5 = seat.bind(null, 3, 5)

test('a clicked seat is marked at once, and a screen reader hears that it is not held yet', async () => {
  expect(chosen()).toHaveLength(0)
  await click(C12())
  expect(look('C12')).toEqual(['seat chosen', 'Row C, seat 12, chosen, not held yet'])
  await click(D5())
  expect(look('C12')).toEqual(['seat chosen', 'Row C, seat 12, chosen, not held yet'])
  expect(look('D5')).toEqual(['seat chosen', 'Row D, seat 5, chosen, not held yet'])
  await click(C12()) // a second click removes it
  expect(look('C12')).toEqual(['seat free', 'Row C, seat 12, free'])
  expect(chosen()).toEqual(['65'])
  await click(D5())
  expect(chosen()).toEqual([])
  expect(now()).toContain('Choose up to 6 free seats')
  expect(service.got).toEqual([]) // choosing asks nobody
})

test('the choice stays in the form, and a held seat is yours and no longer chosen', async () => {
  await click(C12())
  await push('Sign up')
  expect(C12()?.className).toBe('seat chosen')
  await push('Back')
  await push('Go on as a guest')
  expect(look('C12')).toEqual(['seat yours', 'Row C, seat 12, yours, held'])
  expect(chosen()).toHaveLength(0)
})

test('also with an account the seat is marked while the service is asked', async () => {
  await logIn()
  service.hold = hangs
  await click(D5())
  await push('Hold this seat')
  expect(now()).toContain('Asking the service.')
  expect(D5()?.className).toBe('seat chosen')
})

test('if somebody else was faster, the map shows that and no longer the choice', async () => {
  await click(C12())
  service.map = () => json(seats({ C12: 'held' }))
  await pass(6 * SECOND) // the next map comes, and the question is still open
  expect(now()).toContain('Who is buying?')
  expect(look('C12')).toEqual(['seat held', 'Row C, seat 12, held'])
  service.hold = taken(52)
  await push('Go on as a guest')
  expect(now()).toContain('Somebody was faster: C 12 is taken.')
  expect(chosen()).toHaveLength(0)
})

test('a click on a seat that is not free chooses nothing', async () => {
  await click(seat(1, 3))
  expect(chosen()).toHaveLength(0)
  expect(scrolled).toEqual([])
})

test('the chosen seat moves above the bar, and without a movement for who wants less', async () => {
  const move = vi.spyOn(Element.prototype, 'scrollIntoView')
  await click(C12())
  expect(scrolled).toEqual([C12()])
  expect(move).toHaveBeenLastCalledWith({ block: 'nearest', behavior: 'smooth' })
  vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList)
  await click(D5())
  expect(scrolled).toEqual([C12(), D5()])
  expect(move).toHaveBeenLastCalledWith({ block: 'nearest', behavior: 'instant' })
})

test('the legend explains every look of a seat', () => {
  const words = [...document.querySelectorAll('.field .legend li')].map((one) => one.textContent)
  expect(words).toEqual(['Free', 'Held', 'Booked', 'Chosen', 'Yours'])
  expect(document.querySelectorAll('.field .legend .chosen')).toHaveLength(1)
})

// --- Several seats (entry 85) ---

const SIX = ['A11', 'B13', 'C15', 'D17', 'E19', 'F20']

test('a seventh click changes nothing and says why, and one of the six can go', async () => {
  await choose(...SIX)
  expect(now()).toContain('A 11, B 13, C 15, D 17, E 19 and F 20')
  const six = chosen()
  expect(six).toHaveLength(6)
  await choose('G2')
  expect(now()).toContain('An order has at most 6 seats. A click on one removes it.')
  expect(chosen()).toEqual(six)
  await choose('C15')
  expect(now()).not.toContain('at most 6')
  await choose('G2')
  expect(now()).toContain('A 11, B 13, D 17, E 19, F 20 and G 2')
})

test('a seat of another evening starts a new choice and says so', async () => {
  await choose('C12')
  await click(radios()[2])
  await choose('B4') // booked there too, so the old choice stays
  expect(now()).toContain('B 4 is booked.')
  expect(now()).toContain('C 12')
  await choose('D5')
  expect(now()).toContain('An order is for one evening, so C 12 is no longer chosen.')
  expect(now()).toContain('Friday 1 January')
  expect(chosen()).toEqual(['465'])

  await choose('D6')
  expect(now()).not.toContain('An order is for one evening') // said once
  await click(radios()[0])
  expect(chosen()).toEqual([])
  await choose('A1')
  expect(now()).toContain('An order is for one evening, so the other seats are no longer chosen.')
  expect(chosen()).toEqual(['1'])
})

test('only a new seat moves above the bar', async () => {
  await choose('C12', 'D5')
  scrolled.length = 0
  await choose('D5') // removed
  await choose('B3') // not free
  expect(scrolled).toEqual([])
  await choose('D5')
  expect(scrolled).toEqual([D5()])
  await click(radios()[2]) // the map of another evening. The choice is not in it
  expect(scrolled).toHaveLength(1)
  await choose('C12') // a smaller choice than before, but a new seat
  expect(scrolled).toHaveLength(2)
  expect(scrolled[1]).toBe(C12())
  await click(radios()[0])
  await click(radios()[2]) // back again. Nobody clicked on a seat
  expect(scrolled).toHaveLength(2)
})

test('a screen reader hears each click', async () => {
  const all: string[] = []
  for (const name of ['C12', 'C13', 'C12', 'B3']) {
    await choose(name)
    all.push(heard())
  }
  await choose('C13')
  await logIn()
  await choose('A1')
  expect([...all, heard()]).toEqual([
    'C 12 is chosen. Who is buying? The next Tab after the map reaches the answers.',
    'C 13 is chosen. Now 2 seats.',
    'C 12 is no longer chosen.',
    'Somebody else holds B 3. It can be free again within two minutes.',
    'A 1 is chosen. The next Tab after the map reaches the button.',
  ])
})

test.each([
  ['B12', 'B 12'],
  ['B13 B12', 'B 12 and B 13'],
  ['B14 B12 B13', 'B 12 to 14'],
  ['C5 B13 B12 B14', 'B 12 to 14 and C 5'],
  ['A1 A2 B2 B3 B4 C1', 'A 1, A 2, B 2 to 4 and C 1'],
  ['A20 B1 B2 B3', 'A 20 and B 1 to 3'], // A 20 and B 1 are no neighbours
  ['J9 J10 J11 J2', 'J 2 and J 9 to 11'],
])('the seats %s are called "%s"', (clicked, words) => {
  const places = clicked.split(' ').map((one) => ({ row: one[0]!, number: Number(one.slice(1)) }))
  expect(seatNames(places).replaceAll('\u00a0', ' ')).toBe(words)
})

test('the hint above the map goes away when no other seat can be chosen', async () => {
  const hint = () => [...document.querySelectorAll('.title p')].map((one) => one.className)
  expect(text()).toContain('Choose up to 6 seats.')
  expect(hint()).toEqual([''])
  await asGuestOn(2, 12)
  expect(hint()).toEqual(['gone']) // its place stays, so the map does not move
  await push('Let go')
  expect(hint()).toEqual([''])
  const all = Object.fromEntries(seats().map((one) => [one.row + one.number, 'booked' as const]))
  service.map = () => json(seats(all))
  await pass(6 * SECOND)
  expect(hint()).toEqual([])
  service.map = () => json(seats())
  service.evenings = () => json([...EVENINGS.slice(1), evening(4, '2027-01-02T19:30:00+05:30')])
  await pass(60 * SECOND)
  expect(text()).toContain('This evening has begun.')
  expect(hint()).toEqual([])
})
