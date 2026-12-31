// Every state in plain words. No two of them share a sentence.

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MINUTE, SECOND } from './board'
import {
  asGuestOn, click, closePage, evening, EVENINGS, json, message, NOON, nobody, now, online, open,
  outcome, pass, radios, refuse, seat, seats, Service, startRush, taken, text,
} from './pretend'

let service: Service

beforeEach(() => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  service = new Service()
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

type State = 'free' | 'held' | 'booked'
const states = (state: State, others: Record<string, State> = {}) =>
  seats({ ...Object.fromEntries(seats().map((one) => [`${one.row}${one.number}`, state])), ...others })
const full = () => document.querySelector('.full')?.textContent ?? ''
const allGone = 'No seat of this evening is free any more. Please choose another evening.'
const someHeld =
  'No seat is free right now. But some are only held, and one of them can come back within two minutes.'

const STATES: Record<string, { way: () => Promise<unknown>; where: () => string; words: string }> = {
  waking: {
    way: async () => {
      service.both(nobody)
      await open()
    },
    where: message,
    words: 'The service is waking up. This takes about a minute.',
  },
  offline: {
    way: async () => {
      await open()
      service.both(nobody)
      await online(false)
    },
    where: message,
    words: 'This device is offline. The page goes on by itself when the connection is back.',
  },
  'no free seat': {
    way: async () => {
      service.map = () => json(states('booked'))
      await open()
    },
    where: full,
    words: allGone,
  },
  'no free seat, but some are held': {
    way: async () => {
      service.map = () => json(states('booked', { C12: 'held' }))
      await open()
    },
    where: full,
    words: someHeld,
  },
  'seat taken': {
    way: async () => {
      await open()
      service.hold = taken(52)
      await asGuestOn(2, 12)
    },
    where: now,
    words: 'Somebody was faster: C 12 is taken.',
  },
  'hold ended': {
    way: async () => {
      await open()
      await asGuestOn(2, 12)
      await pass(2 * MINUTE)
    },
    where: now,
    words: 'Your two minutes are over. C 12 is free again.',
  },
  'too many requests': {
    way: async () => {
      const sentence = 'Too many requests. Try again in 23 seconds.'
      service.both(refuse(429, 'too_many_requests', sentence, { 'Retry-After': '23' }))
      await open()
    },
    where: message,
    words: 'Too many requests. Try again in 23 seconds.',
  },
  'no answer': {
    way: async () => {
      await open()
      service.hold = nobody
      await asGuestOn(2, 12)
      await pass(4 * SECOND)
    },
    where: now,
    words: 'No answer yet. The page asks again by itself.',
  },
  'a rush is already running': {
    way: async () => {
      await open()
      const sentence = 'A rush is already running. Try again in 12 seconds.'
      service.rush = refuse(429, 'rush_is_running', sentence, { 'Retry-After': '12' })
      await startRush()
    },
    where: outcome,
    words: 'A rush is already running. Try again in 12 seconds.',
  },
}

const ALL = Object.values(STATES).map((one) => one.words)

test('no two states share a sentence', () => {
  expect(new Set(ALL).size).toBe(9)
})

test.each(Object.entries(STATES))('%s: its own sentence and no other', async (_, state) => {
  await state.way()
  expect(state.where()).toContain(state.words)
  expect(ALL.filter((one) => text().includes(one))).toEqual([state.words])
})

// --- Offline ---

test('offline: it does not blame the service, and goes on by itself', async () => {
  await open()
  service.both(nobody)
  await online(false)
  await pass(5 * MINUTE)
  expect(message()).toBe(STATES['offline']!.words) // never "something is wrong"
  expect(seat(0, 1)).not.toBeNull()

  service = new Service()
  await online(true)
  expect(message()).toBe('')
  expect(service.asked.length).toBeGreaterThan(0) // at once, not after five seconds
})

test('offline from the beginning, and the connection comes', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  service.both(nobody)
  await open()
  expect(message()).toBe(STATES['offline']!.words)
  service = new Service()
  await online(true)
  await pass(SECOND)
  expect(message()).toBe('')
  expect(radios()).toHaveLength(3)
})

test('if the browser is wrong about the connection, the page works', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  await open()
  await pass(6 * SECOND)
  expect(message()).toBe('')
  expect(seat(0, 1)).not.toBeNull()
})

test('the connection comes back after the page had given up', async () => {
  service.both(nobody)
  await open()
  await pass(3 * MINUTE)
  expect(message()).toContain('Something is wrong')
  service = new Service()
  await online(true)
  await pass(SECOND)
  expect(message()).toBe('')
})

test('buying while offline says so too', async () => {
  await open()
  service.hold = nobody
  service.both(nobody)
  await online(false)
  await asGuestOn(2, 12)
  await pass(4 * SECOND)
  expect(now()).toContain('This device is offline. The page asks again by itself.')
  await pass(2 * MINUTE)
  expect(now()).toContain('This device is offline. Please try again.')
  expect(now()).toContain('C 12') // it is still chosen
})

// --- No free seat ---

test('the own hold is not a seat that can come back', async () => {
  await open()
  service.map = () => json(states('booked', { C12: 'held' }))
  await asGuestOn(2, 12)
  expect(full()).toBe(allGone)
})

test('the sentence goes away with the first free seat, and an evening that began has its own', async () => {
  service.evenings = () => json([evening(1, '2026-12-30T12:01:00+05:30', 0), ...EVENINGS.slice(1)])
  service.map = () => json(states('held'))
  await open()
  await click(radios()[0])
  await pass(SECOND)
  expect(full()).toBe(someHeld)
  service.map = () => json(states('held', { A1: 'free' }))
  await pass(6 * SECOND)
  expect(full()).toBe('')
  service.map = () => json(states('held'))
  await pass(6 * SECOND)
  expect(full()).toBe(someHeld)
  service.evenings = () => json(EVENINGS.slice(1)) // the first one has begun
  await pass(MINUTE)
  expect(full()).toBe('')
  expect(text()).toContain('This evening has begun.')
})
