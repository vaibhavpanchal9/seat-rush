// What is on the screen, the keyboard, the colours, and the addresses that the page may reach.

import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import html from '../index.html?raw'
import css from './style.css?raw'
import {
  click, closePage, json, NOON, open, press, push, seat, seats, Service, text,
} from './pretend'

beforeEach(async () => {
  vi.useFakeTimers({ now: NOON })
  sessionStorage.clear()
  const service = new Service()
  service.map = () => json(seats({ B3: 'held', C12: 'booked' }))
  await open()
})

afterEach(async () => {
  await closePage()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('a screen reader hears the row, the number and the state', () => {
  const heard = [seat(2, 11), seat(2, 12), seat(1, 3)].map((one) => one?.getAttribute('aria-label'))
  expect(heard).toEqual(['Row C, seat 11, free', 'Row C, seat 12, booked', 'Row B, seat 3, held'])
  expect(document.querySelectorAll('[role=gridcell]')).toHaveLength(200)
})

test('one Tab reaches the map, and the arrow keys move inside it', async () => {
  const stops = () => [...document.querySelectorAll('[role=gridcell][tabindex="0"]')]
  expect(stops()).toEqual([seat(0, 1)])
  await act(async () => seat(0, 1)?.focus())
  const at = () => (document.activeElement as HTMLElement).dataset['seat']

  await press('ArrowUp')
  await press('ArrowLeft')
  expect(at()).toBe('0-1') // it stops at the edge
  await press('ArrowDown')
  await press('ArrowRight')
  expect(at()).toBe('1-2')
  await press('End')
  expect(at()).toBe('1-20')
  await press('Home')
  for (let n = 1; n < 11; n += 1) await press('ArrowRight')
  expect(at()).toBe('1-11') // over the aisle
  expect(stops()).toEqual([seat(1, 11)])
})

test('what does not work yet is not on the screen', () => {
  expect([...document.querySelectorAll('button')].map((one) => one.textContent)).toEqual([
    'Start the rush',
    'Log in',
    'Sign up',
  ])
  expect([...document.querySelectorAll('a')].map((one) => one.textContent)).toEqual([
    'See how it is built',
  ])
  expect(text()).toContain('Choose up to 6 free seats, and hold them together for two minutes.')
  expect(text()).not.toContain('You can only look')
  expect(text()).toContain('A demo: no real show, no money')
})

// --- The colours ---

const colour = (name: string) => {
  const found = css.match(new RegExp(`--${name}: #([0-9a-f]{6});`))
  return found![1]!
}

function light(name: string) {
  const [red, green, blue] = [0, 2, 4].map((at) => {
    const part = parseInt(colour(name).slice(at, at + 2), 16) / 255
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * red! + 0.7152 * green! + 0.0722 * blue!
}

const contrast = (one: string, other: string) => {
  const [dark, bright] = [light(one), light(other)].toSorted((a, b) => a - b)
  return (bright! + 0.05) / (dark! + 0.05)
}

test.each([
  ['text', 'page'],
  ['text', 'field'],
  ['second', 'page'],
  ['second', 'field'],
  ['field', 'text'], // the chosen evening and the main button
])('the text %s on %s can be read: 4.5 or more', (front, back) => {
  expect(contrast(front, back)).toBeGreaterThanOrEqual(4.5)
})

test.each([
  ['free', 'field'],
  ['yours', 'field'],
  ['lost', 'field'],
])('the colour %s on %s can be seen: 3 or more', (front, back) => {
  expect(contrast(front, back)).toBeGreaterThanOrEqual(3)
})

test('text has only the colours that are checked above', () => {
  const used = [...css.matchAll(/(?<![-\w])color: ([^;]+);/g)].map((found) => found[1])
  expect(new Set(used)).toEqual(new Set(['var(--text)', 'var(--second)', 'var(--field)']))
})

test('the time that is left is dark, bigger, and has digits of equal width', () => {
  const [, rule] = css.match(/^\.time {([^}]+)}/m)!
  for (const words of ['color: var(--text);', 'font-size: 32px;', 'font-variant-numeric: tabular-nums;'])
    expect(rule).toContain(words)
})

// jsdom draws nothing. So this only holds the rule. The height was measured in Chrome.
test('on a narrow screen the seat stays at the bottom, at most a quarter of the height', async () => {
  const [, bar] = css.match(/\.stays {([^}]+)}/)!
  expect(bar).toContain('position: sticky;')
  expect(bar).toContain('bottom: 0;')
  expect(bar).toContain('max-height: 25vh;')
  const stays = () => document.querySelector('.now')!.classList.contains('stays')
  expect(stays()).toBe(false)
  await click(seat(0, 1))
  expect(stays()).toBe(true)
  await push('Go on as a guest')
  expect(stays()).toBe(true)
  await push('Confirm')
  expect(stays()).toBe(false) // the ticket is too high for the bar
})

// --- Other addresses ---

test('the page may reach only itself and the service', () => {
  const [, policy] = html.match(/content="(default-src[^"]+)"/)!
  expect(policy!.split('; ')).toEqual([
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "font-src 'self'",
    "img-src 'self'",
    'connect-src %VITE_SERVICE%',
    "base-uri 'none'",
    "form-action 'none'",
  ])
  expect(html + css).not.toMatch(/(src|href)="https?:|url\(/)
})

test('the line at the title says what this is, and no word of the hint stands alone', () => {
  expect(document.querySelector('header p')!.textContent).toBe(
    'A ticket service that sells each seat only once. A demo: no real show, no money.',
  )
  expect(document.querySelector('.how')!.textContent).toMatch(/for two\u00a0minutes\.$/)
})
