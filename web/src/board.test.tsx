// When the page asks, when it waits, and what it says. Entry 51 of docs/decisions.md.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MINUTE, SECOND } from './board'
import {
  button, click, closePage, evening, EVENINGS, hangs, inFront, json, labels, message, nobody, NOON,
  open, pass, press, problem, radios, seat, seats, Service, text,
} from './pretend'

let service: Service

beforeEach(() => {
  vi.useFakeTimers({ now: NOON })
  service = new Service()
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

// --- The service sleeps ---

const badGateway = () => new Response('<html>Bad Gateway</html>', { status: 502 })

test.each([
  ['nobody answers', nobody],
  ['the host says 502', badGateway],
  ['the answer does not come', hangs],
])('waking up: %s', async (_, reply) => {
  service.both(reply)
  await open()
  await pass(3 * SECOND)
  expect(message()).toBe('The service is waking up. This takes about a minute.')
  expect(button()).toBeNull()

  // It asks again by itself: after 5 seconds, or if an answer does not come, after 30 and 5.
  expect(await service.during(pass(36 * SECOND))).toBeGreaterThanOrEqual(1)
  service = new Service()
  await pass(36 * SECOND)
  expect(message()).toBe('')
  expect(radios()).toHaveLength(3)
})

test.each([
  ['nobody answers', nobody],
  ['the answer does not come', hangs],
])('after three minutes something is wrong: %s', async (_, reply) => {
  service.both(reply)
  await open()
  await pass(3 * MINUTE - 2 * SECOND)
  expect(message()).toContain('waking up')
  await pass(3 * SECOND)
  expect(message()).toContain('Something is wrong')
  expect(text()).not.toContain('The seats are coming')
  expect(await service.during(pass(5 * MINUTE))).toBe(0)

  service = new Service()
  await click(button())
  await pass(SECOND)
  expect(message()).toBe('')
  expect(seat(0, 1)).not.toBeNull()
})

test('an outage in the middle keeps the map on the screen', async () => {
  await open()
  service.both(nobody)
  await pass(6 * SECOND)
  expect(message()).toContain('waking up')
  expect(seat(0, 1)).not.toBeNull()
})

// --- How often it asks ---

test('the map is asked for every 5 seconds', async () => {
  await open()
  expect(service.asked).toEqual(['/shows', '/shows/1/seats'])
  expect(await service.during(pass(MINUTE), '/shows/1/seats')).toBe(12)
  // And the list of the evenings once a minute.
  expect(service.asked.filter((path) => path === '/shows')).toHaveLength(2)
})

test('a new state of a seat is on the screen after 5 seconds', async () => {
  await open()
  service.map = () => json(seats({ C12: 'booked' }))
  await pass(6 * SECOND)
  expect(seat(2, 12)?.getAttribute('aria-label')).toBe('Row C, seat 12, booked')
})

test('while the page is not in front it asks nothing, and then at once', async () => {
  await open()
  await inFront(false)
  expect(await service.during(pass(5 * MINUTE))).toBe(0)
  expect(await service.during(() => inFront(true))).toBeGreaterThanOrEqual(1)
  expect(message()).toBe('')
})

test('after a 429 it waits as long as Retry-After says', async () => {
  await open()
  const sentence = 'Too many requests. Try again in 23 seconds.'
  service.both(() => problem(429, sentence, { 'Retry-After': '23' }))
  await pass(5 * SECOND)
  expect(message()).toBe(sentence)

  service.both(() => json(seats()))
  service.evenings = () => json(EVENINGS)
  const waiting = async () => {
    await pass(10 * SECOND)
    await click(radios()[2]) // also another evening has to wait
    await inFront(false)
    await inFront(true)
    await pass(12 * SECOND)
  }
  expect(await service.during(waiting)).toBe(0)
  expect(await service.during(pass(2 * SECOND))).toBeGreaterThanOrEqual(1)
  expect(message()).toBe('')
})

// --- Nobody is there ---

test('after 10 quiet minutes it stops, and a button goes on', async () => {
  await open()
  await pass(9 * MINUTE + 50 * SECOND)
  expect(message()).toBe('')
  await pass(10 * SECOND)
  expect(message()).toContain('Nobody touched this page for ten minutes')
  expect(await service.during(pass(60 * MINUTE))).toBe(0)

  expect(await service.during(() => click(button()))).toBeGreaterThanOrEqual(1)
  expect(message()).toBe('')
  expect(await service.during(pass(MINUTE), '/shows/1/seats')).toBeGreaterThanOrEqual(11)
})

test.each([
  ['a key', () => press('Tab', window)],
  ['a touch', async () => void window.dispatchEvent(new Event('pointerdown'))],
])('%s begins the 10 minutes anew', async (_, touch) => {
  await open()
  await pass(9 * MINUTE)
  await touch()
  await pass(9 * MINUTE)
  expect(message()).toBe('')
  await pass(MINUTE + SECOND)
  expect(message()).toContain('Nobody touched')
})

test.each([11, 60])('coming back after %i minutes in another tab is a touch', async (minutes) => {
  await open()
  await inFront(false)
  await pass(minutes * MINUTE)
  expect(await service.during(() => inFront(true))).toBeGreaterThanOrEqual(1)
  expect(message()).toBe('')
  await pass(9 * MINUTE)
  expect(message()).toBe('')
})

test('coming back to a page that already rests goes on at once', async () => {
  await open()
  await pass(10 * MINUTE)
  expect(message()).toContain('Nobody touched')
  await inFront(false)
  await pass(MINUTE)
  expect(await service.during(() => inFront(true))).toBeGreaterThanOrEqual(1)
  expect(message()).toBe('')
})

// --- The evenings ---

test('all times are times in India, wherever the visitor is', async () => {
  vi.stubEnv('TZ', 'America/New_York')
  // 00:30 in India is still the day before in New York.
  service.evenings = () => json([evening(1, '2026-12-31T00:30:00+05:30')])
  await open()
  expect(new Date('2026-12-31T00:30:00+05:30').getDate()).toBe(30)
  expect(labels()).toEqual(['Thursday 31 December, 12:30 am, 200 free'])
  expect(text()).toContain('Thu 31')
  expect(text()).toContain('Thursday 31 December, 12:30 am in India')
  vi.unstubAllEnvs()
})

test('an evening without free seats says "none free"', async () => {
  await open()
  expect(labels()[1]).toBe('Thursday 31 December, 7:30 pm, none free')
  service.map = () => json(seats(Object.fromEntries(seats().map((s) => [s.row + s.number, 'booked']))))
  await pass(6 * SECOND)
  expect(labels()[0]).toBe('Wednesday 30 December, 7:30 pm, none free') // the map is newer
})

test('it begins with the first evening that has free seats', async () => {
  service.evenings = () => json(EVENINGS.slice(1))
  await open()
  expect(radios().map((one) => one.checked)).toEqual([false, true])
  expect(service.asked).toContain('/shows/3/seats')
})

const START = Date.parse('2026-12-30T19:30:00+05:30')

test('an evening that begins can no longer be chosen', async () => {
  vi.setSystemTime(START - MINUTE - SECOND)
  await open()
  await click(radios()[2])
  await pass(MINUTE - SECOND)
  expect(radios()[0]?.disabled).toBe(false)
  service.evenings = nobody // also if the service does not answer now
  await pass(3 * SECOND)
  expect(radios()[0]?.disabled).toBe(true)
  expect(labels()[0]).toBe('Wednesday 30 December, 7:30 pm, has begun')
  await click(radios()[0])
  expect(radios()[2]?.checked).toBe(true)
})

test('the chosen evening begins: it stays, and its map is not asked for any more', async () => {
  vi.setSystemTime(START - 10 * SECOND)
  await open()
  service.evenings = () => json(EVENINGS.slice(1))
  await pass(12 * SECOND)
  expect(labels()).toHaveLength(3)
  expect(radios()[0]?.disabled).toBe(true)
  expect(text()).toContain('This evening has begun. Please choose another one.')
  expect(await service.during(pass(3 * MINUTE), '/shows/1')).toBe(0)

  await click(radios()[2])
  await pass(MINUTE + SECOND)
  expect(labels()).toHaveLength(2) // now it is gone
})

test('the clock of the visitor is wrong: the service decides', async () => {
  vi.setSystemTime(START - 10 * SECOND)
  await open()
  await pass(12 * SECOND) // the service still names the evening, so it has not begun
  expect(radios()[0]?.disabled).toBe(false)
  expect(await service.during(pass(MINUTE), '/shows/1')).toBe(12)
})

test('the map of an evening that was left behind changes nothing', async () => {
  await open()
  service.map = hangs
  await click(radios()[2])
  await click(radios()[0]) // the page stops the first request, and that is no outage
  expect(message()).toBe('')
  expect(service.asked.slice(-2)).toEqual(['/shows/3/seats', '/shows/1/seats'])
})

// --- Errors ---

test('an error shows the sentence of the service, until it works again', async () => {
  await open()
  const sentence = 'The service cannot reach its data right now. Try again in a moment.'
  service.both(() => problem(503, sentence, { 'Retry-After': '5' }))
  await pass(6 * SECOND)
  expect(message()).toBe(sentence)
  service.both(() => json(seats()))
  service.evenings = () => json(EVENINGS)
  await pass(7 * SECOND)
  expect(message()).toBe('')
})

test.each([
  ['no JSON', () => new Response('Traceback', { status: 500 })],
  ['another shape', () => json({ detail: [{ loc: 'body' }] }, 422)],
])('an error with %s shows nothing technical', async (_, reply) => {
  service.both(reply)
  await open()
  expect(message()).toBe('Something went wrong. The page asks again.')
})
