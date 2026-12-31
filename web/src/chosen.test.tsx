// The seat that was clicked and is not held yet. Rule a of entry 78 of docs/decisions.md. The rules
// about sizes and places are checked in a real Chrome, by walk/look.mjs.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SECOND } from './board'
import {
  asGuestOn, click, closePage, hangs, json, NOON, now, open, pass, push, refuse, scrolled, seat,
  seats, Service,
} from './pretend'

let service: Service

beforeEach(async () => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  service = new Service()
  service.map = () => json(seats({ B3: 'held' }))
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
const look = (one: Element | null) => [one?.className, one?.getAttribute('aria-label')]
const chosen = () => document.querySelectorAll('.hall .chosen')

test('a clicked seat is marked at once, and a screen reader hears that it is not held yet', async () => {
  expect(chosen()).toHaveLength(0)
  await click(C12())
  expect(look(C12())).toEqual(['seat chosen', 'Row C, seat 12, chosen, not held yet'])
  await click(D5()) // another choice takes its place
  expect(look(C12())).toEqual(['seat free', 'Row C, seat 12, free'])
  expect(look(D5())).toEqual(['seat chosen', 'Row D, seat 5, chosen, not held yet'])
  expect(chosen()).toHaveLength(1)
})

test('the choice stays in the form, and a held seat is yours and no longer chosen', async () => {
  await click(C12())
  await push('Sign up')
  expect(C12()?.className).toBe('seat chosen')
  await push('Back')
  await push('Go on as a guest')
  expect(look(C12())).toEqual(['seat yours', 'Row C, seat 12, yours, held'])
  expect(chosen()).toHaveLength(0)
})

test('also with an account the seat is marked while the service is asked', async () => {
  await asGuestOn(2, 12)
  service.hold = hangs
  await click(D5())
  expect(D5()?.className).toBe('seat chosen')
  expect(C12()?.className).toBe('seat yours') // the old one stays until the new one is safe
})

test('if somebody else was faster, the map shows that and no longer the choice', async () => {
  await click(C12())
  service.map = () => json(seats({ C12: 'held' }))
  await pass(6 * SECOND) // the next map comes, and the question is still open
  expect(now()).toContain('Who is buying?')
  expect(look(C12())).toEqual(['seat held', 'Row C, seat 12, held'])
  service.hold = refuse(409, 'seat_taken')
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
