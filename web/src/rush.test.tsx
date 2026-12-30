// The rush on the page: one sentence with the real numbers, a picture of all, and all as text.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import css from './style.css?raw'
import { SECOND } from './board'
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
const rushes = () => service.count('POST /rush')

test('before the first click it says what it is, and asks nothing', () => {
  expect(crowd().textContent).toBe(
    `${BUYERS} buyers want the same seat at the same moment. One gets it.Start the rush` +
      'The buyers are pretended and start inside the service. So the way through the internet is' +
      ' not in these times.',
  )
  expect(rushes()).toBe(0)
})

test('one sentence with the real numbers, for the screen and for a screen reader', async () => {
  await startRush()
  expect(outcome()).toBe(
    `Buyer 17 had the seat after 201 ms. ${BUYERS - 1} were told no, and the last answer came` +
      ` after ${200 + 10 * BUYERS} ms.`,
  )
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

test('a rush without a connection says that this device is offline', async () => {
  service.rush = nobody
  await online(false)
  await startRush()
  expect(outcome()).toBe('This device is offline. Please start the rush again.')
})

test('a rush changes nothing for the visitor: no login, no seat', async () => {
  await startRush()
  expect(service.got.at(-1)?.headers).toEqual({})
  expect(text()).toContain('Choose a free seat.')
  expect(seat(0, 1)).not.toBeNull()
})
