// The rush on the page: one sentence with the real numbers, a picture of all, and all as text.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import css from './style.css?raw'
import { MINUTE, SECOND } from './board'
import { BUYERS, type OneBuyer } from './rush'
import {
  closePage, crowd, hangs, json, NOON, nobody, online, open, outcome, pass, refuse, rushed, seat,
  Service, startRush, text,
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
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const bars = () => [...crowd().querySelectorAll<HTMLElement>('.bars .bar')]
const list = () => [...crowd().querySelectorAll('details li')].map((one) => one.textContent)
const note = () => crowd().querySelector('.note')?.textContent ?? ''
const recorded = () => crowd().querySelector('.recorded')?.textContent ?? ''
const rushes = () => service.count('POST /rush')

test('before the first click it is small, says what it is, and asks nothing', () => {
  expect(crowd().textContent).toBe(
    `${BUYERS} buyers want the same seat at the same moment. One gets it.Start the rush` +
      'The buyers are pretended. The service, the database and the times are real.',
  )
  expect(rushes()).toBe(0)
})

test('it is the first thing below the title and the message, above the evenings', () => {
  const order = [...document.querySelectorAll('h1, .message, .rush, .evenings, .field')]
  expect(order.map((one) => one.className || one.tagName)).toEqual([
    'H1',
    'message',
    'rush',
    'evenings',
    'field',
  ])
})

test('one sentence with the real numbers, for the screen and for a screen reader', async () => {
  await startRush()
  expect(outcome()).toBe(
    `Buyer 17 had the seat after 201 ms. ${BUYERS - 1} were told no, and the last answer came` +
      ` after ${200 + 10 * BUYERS} ms.`,
  )
})

test('the winner stands first, also if somebody was told no before', async () => {
  const early = 'Some were told no before the winner heard yes'
  await startRush()
  expect(note()).not.toContain(early)
  expect(note()).toContain('the way through the internet is not in these times')

  const buyers = rushed().buyers.map((one) => (one.buyer < 3 ? { ...one, ms: 190 + one.buyer } : one))
  service.rush = () => json(rushed({ buyers }))
  await startRush()
  expect(list().slice(0, 4)).toEqual([
    'Buyer 17: got the seat, 201 ms',
    'Buyer 1: was told no, 191 ms',
    'Buyer 2: was told no, 192 ms',
    'Buyer 3: was told no, 230 ms',
  ])
  expect(bars()[0]!.className).toBe('bar won')
  expect(note()).toContain(early)
})

test('the picture has all of them, sorted, and each bar grows as long as its buyer waited', async () => {
  await startRush()
  expect(bars()).toHaveLength(BUYERS)
  const waited = bars().map((one) => parseFloat(one.style.animationDuration))
  expect(waited).toEqual(waited.toSorted((a, b) => a - b))
  expect(waited.slice(0, 2)).toEqual([200.4, 210])
  expect(bars()[0]!.className).toBe('bar won')
  expect(bars().filter((one) => one.className === 'bar lost')).toHaveLength(BUYERS - 1)
  expect(bars().at(-1)!.style.width).toBe('100%')
  expect(parseFloat(bars()[0]!.style.width)).toBeCloseTo((200.4 / (200 + 10 * BUYERS)) * 100, 3)
})

test('all times can be read as text', async () => {
  await startRush()
  expect(crowd().querySelector('summary')?.textContent).toBe(`All ${BUYERS} times as text`)
  expect(list()).toHaveLength(BUYERS)
  expect(list().slice(0, 2)).toEqual([
    'Buyer 17: got the seat, 201 ms',
    'Buyer 1: was told no, 210 ms',
  ])
  expect(crowd().querySelector('.bars')?.getAttribute('aria-hidden')).toBe('true')
})

test('who has no answer in time is in the sentence, the picture and the text', async () => {
  const buyers = rushed().buyers.map((one): OneBuyer =>
    one.buyer <= 2 ? { ...one, result: 'no answer', ms: null } : one,
  )
  service.rush = () => json(rushed({ buyers, seat_is_free: false }))
  await startRush()
  expect(outcome()).toContain(`${BUYERS - 3} were told no`)
  expect(outcome()).toContain('2 got no answer in time.')
  expect(outcome()).toContain('The winner could not let the seat go')
  expect(bars().slice(-2).map((one) => one.className)).toEqual(['bar silent', 'bar silent'])
  expect(list().at(-1)).toBe('Buyer 2: no answer in time')
  expect(crowd().querySelector('.legend')?.textContent).toContain('No answer in time')
})

test('if nobody wins, it does not name a winner', async () => {
  const buyers = [{ buyer: 1, result: 'no answer' as const, ms: null }]
  service.rush = () => json(rushed({ buyers }))
  await startRush()
  expect(outcome()).toBe('Nobody got the seat. 1 got no answer in time.')
  expect(note()).not.toContain('Some were told no')
})

test('every picture grows once: a new one is drawn only for a new rush', async () => {
  await startRush()
  const first = bars()[0]
  await pass(20 * SECOND) // the page asks for the map again and again
  expect(bars()[0]).toBe(first)
  await startRush()
  expect(bars()[0]).not.toBe(first)
})

test('nothing moves for a visitor who wants less motion', () => {
  const moving = css.split('animation:')
  expect(moving).toHaveLength(2)
  expect(moving[0]!.trimEnd()).toMatch(
    /@media \(prefers-reduced-motion: no-preference\) {\s+\.bars \.bar {$/,
  )
  expect(moving[1]).toMatch(/^ grow linear backwards;/)
})

test('two quick clicks send one request, and the button keeps the focus', async () => {
  service.rush = hangs
  await startRush()
  await startRush()
  expect(rushes()).toBe(1)
  expect(crowd().querySelector('button')?.getAttribute('aria-disabled')).toBe('true')
  expect(outcome()).toBe('The rush is running.')
  await pass(6 * SECOND)
  expect(outcome()).toBe('The rush is running. There is no answer yet.')
  await pass(40 * SECOND)
  expect(outcome()).toBe('The service does not answer. Please start the rush again.')
  expect(crowd().querySelector('button')?.getAttribute('aria-disabled')).toBe('false')
})

test('a sentence with seconds goes away when they are over, and the last picture stays', async () => {
  await startRush()
  const sentence = 'The last rush has just ended. Try again in 7 seconds.'
  service.rush = refuse(429, 'rush_needs_a_pause', sentence, { 'Retry-After': '7' })
  await startRush()
  expect(outcome()).toBe(sentence)
  expect(bars()).toHaveLength(BUYERS)
  await pass(7 * SECOND)
  expect(outcome()).toBe('You can start a rush now.')
})

// --- A service that sleeps ---

const WAITING = 'The service is waking up. The rush starts by itself as soon as it answers.'

async function asleep(reply = nobody) {
  await closePage()
  service = new Service()
  service.both(reply)
  await open()
}

test.each([
  ['nobody answers', nobody],
  ['the answer does not come', hangs],
])('a click is remembered until the service answers: %s', async (_, reply) => {
  await asleep(reply)
  await startRush()
  await startRush() // a second click changes nothing
  expect(outcome()).toBe(WAITING)
  await pass(MINUTE)
  expect(outcome()).toBe(WAITING)
  expect(rushes()).toBe(0) // a request now would wait, and end without a rush

  service.both(() => json([]))
  await pass(40 * SECOND)
  expect(rushes()).toBe(1)
  expect(outcome()).toContain('Buyer 17 had the seat')
})

test('the same without a connection: it starts when the device is online', async () => {
  await online(false)
  await asleep()
  await startRush()
  expect(outcome()).toBe(
    'This device is offline. The rush starts by itself when the connection is back.',
  )
  service.both(() => json([]))
  await online(true)
  expect(rushes()).toBe(1)
  expect(outcome()).toContain('Buyer 17 had the seat')
})

test('the service falls asleep later: then a click waits too', async () => {
  service.both(nobody)
  await pass(6 * SECOND)
  await startRush()
  expect(outcome()).toBe(WAITING)
  expect(rushes()).toBe(0)
  expect(recorded()).toBe('') // it had answered before, so nothing jumps into the page
})

test('after three minutes it no longer promises anything, and a new click asks again', async () => {
  await asleep()
  await startRush()
  await pass(3 * MINUTE)
  expect(outcome()).toBe(
    'The service has not answered for three minutes. Please start the rush again.',
  )
  service.both(() => json([]))
  await pass(MINUTE)
  expect(rushes()).toBe(0)
  await startRush()
  expect(rushes()).toBe(1)
})

test('after ten quiet minutes the service may sleep again, so it is asked first', async () => {
  await pass(11 * MINUTE)
  service.both(hangs)
  await startRush()
  expect(rushes()).toBe(0)
  expect(outcome()).toBe(WAITING)
})

test('a sleeping service: a recorded rush, clearly marked, until a real one takes its place', async () => {
  expect(recorded()).toBe('') // an awake service needs none
  await asleep()
  await pass(3 * SECOND)
  expect(recorded()).toMatch(
    /^A recorded rush of \d+ \w+ 202\d, in Docker, with a tenth of a processor\. Buyer \d+ had the seat/,
  )
  expect(bars()).toHaveLength(BUYERS)
  expect(outcome()).toBe('') // a screen reader does not hear it as news

  service.both(() => json([]))
  await pass(6 * SECOND)
  expect(recorded()).not.toBe('') // it stays, otherwise the page would jump
  await startRush()
  expect(recorded()).toBe('')
  expect(bars()).toHaveLength(BUYERS)
})

test('a service that knows no rush yet: during a deploy and after a rollback', async () => {
  service.rush = refuse(404, 'unknown_address', 'There is nothing at this address.')
  await startRush()
  expect(outcome()).toBe('The rush is not possible right now.')
})

test('if the connection breaks during a rush, it says that this device is offline', async () => {
  service.rush = nobody
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  await startRush()
  expect(outcome()).toBe('This device is offline. Please start the rush again.')
})

test('a rush changes nothing for the visitor: no login, no seat', async () => {
  await startRush()
  expect(service.got.at(-1)?.headers).toEqual({})
  expect(text()).toContain('Choose a free seat.')
  expect(seat(0, 1)).not.toBeNull()
})
