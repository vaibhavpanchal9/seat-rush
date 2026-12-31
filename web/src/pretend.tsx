// For the tests: a pretended service, a pretended clock, and the page in a pretended browser.

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { vi } from 'vitest'
import { Page } from './App'
import { Board, SECOND } from './board'
import { Buyer } from './buyer'
import { BUYERS, Rush, type Result } from './rush'
import type { Evening, Seat } from './service'

export const NOON = Date.parse('2026-12-30T12:00:00+05:30')

export const evening = (id: number, starts_at: string, free_seats = 147): Evening => ({
  id,
  title: 'The Evening Show',
  starts_at,
  free_seats,
})
export const EVENINGS = [
  evening(1, '2026-12-30T19:30:00+05:30'),
  evening(2, '2026-12-31T19:30:00+05:30', 0),
  evening(3, '2027-01-01T19:30:00+05:30', 200),
]

export function seats(states: Record<string, Seat['state']> = {}): Seat[] {
  return [...'ABCDEFGHIJ'].flatMap((row, r) =>
    Array.from({ length: 20 }, (_, n) => ({
      id: r * 20 + n + 1,
      row,
      number: n + 1,
      state: states[`${row}${n + 1}`] ?? 'free',
    })),
  )
}

export const json = (body: unknown, status = 200, headers = {}) =>
  Response.json(body, { status, headers })
export const problem = (status: number, detail: string, headers = {}, code = 'x', more = {}) =>
  json({ detail, code, request: '0f3a', ...more }, status, headers)
export const refuse = (status: number, code: string, detail = code, headers = {}) => () =>
  problem(status, detail, headers, code)

// Buyer 17 wins after 200.4 ms. The others are told no, buyer 1 after 210 ms, then every 10 ms.
export const rushed = (change: Partial<Result> = {}): Result => ({
  buyers: Array.from({ length: BUYERS }, (_, n) =>
    n === 16
      ? { buyer: 17, result: 'won', ms: 200.4 }
      : { buyer: n + 1, result: 'lost', ms: 210 + 10 * n },
  ),
  seat_is_free: true,
  ...change,
})

type Reply = () => Response | Promise<Response>

// One request to change something, as the service sees it.
export type Got = { what: string; headers: Record<string, string>; body: any; at: number }

const idIn = (what: string) => Number(what.match(/\d+/)?.[0])

export class Service {
  evenings: Reply = () => json(EVENINGS)
  map: Reply = () => json(seats())
  asked: string[] = []

  // What only a buyer asks. Each action is a function, so a test can put another one in its place.
  got: Got[] = []
  clock = 0 // how much the clock of the service is ahead of the one of the visitor
  signUp: (got: Got) => ReturnType<Reply> = ({ body }) => json({ name: body.name }, 201)
  logIn: Reply = () => json({ access_token: `token-${this.count('POST /auth/login')}` })
  hold: (got: Got) => ReturnType<Reply> = ({ what }) =>
    json(
      {
        hold_id: `hold-${idIn(what)}`,
        seat_id: idIn(what),
        ends_at: new Date(Date.now() + this.clock + 120 * SECOND).toISOString(),
        seconds_left: 120,
      },
      201,
    )
  confirm: Reply = () => json({ booking_id: 17 }, 201)
  letGo: Reply = () => new Response(null, { status: 204 })
  bookings: Reply = () => json({ bookings: [], more: false })
  rush: Reply = () => json(rushed())

  constructor() {
    vi.stubGlobal('fetch', (address: string, sent: RequestInit) => {
      const path = address.replace('https://service.example', '')
      const signal = sent.signal!
      const what = `${sent.method} ${path}`
      const headers = sent.headers as Record<string, string>
      const got = { what, headers, body: JSON.parse(String(sent.body ?? null)), at: Date.now() }
      this.asked.push(path)
      if (!path.startsWith('/shows')) this.got.push(got)
      return new Promise<Response>((resolve, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason))
        Promise.resolve(got).then(this.replyTo(what)).then(resolve, reject)
      })
    })
  }

  private replyTo(what: string): (got: Got) => ReturnType<Reply> {
    if (what === 'GET /shows') return this.evenings
    if (what.startsWith('GET /shows/')) return this.map
    if (what === 'GET /me/bookings') return this.bookings
    if (what === 'POST /rush') return this.rush
    if (what === 'POST /auth/signup') return this.signUp
    if (what === 'POST /auth/login') return this.logIn
    if (what.startsWith('POST /seats/')) return this.hold
    if (what.startsWith('POST /holds/')) return this.confirm
    return this.letGo
  }

  // The actions of a buyer so far, in their order.
  actions = () => this.got.map((one) => one.what)
  count = (start: string) => this.actions().filter((one) => one.startsWith(start)).length

  both(reply: Reply) {
    this.evenings = reply
    this.map = reply
  }

  // How many requests came during this work?
  async during(work: Promise<unknown> | (() => Promise<unknown>), path = '') {
    const before = this.asked.length
    await (typeof work === 'function' ? work() : work)
    return this.asked.slice(before).filter((one) => one.startsWith(path)).length
  }
}

export const nobody: Reply = () => Promise.reject(new TypeError('Failed to fetch'))
export const hangs: Reply = () => new Promise(() => {})

export const pass = (time: number) => act(() => vi.advanceTimersByTimeAsync(time))

export function inFront(yes: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, value: !yes })
  return act(async () => document.dispatchEvent(new Event('visibilitychange')))
}

export const press = (key: string, where: EventTarget = document.activeElement ?? window) =>
  act(async () => where.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })))

export const click = (element: Element | null | undefined) =>
  act(async () => (element as HTMLElement).click())

export function online(yes: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(yes)
  return act(async () => window.dispatchEvent(new Event(yes ? 'online' : 'offline')))
}

// jsdom has no scrollIntoView. Since Chrome 150 it gives back a promise, so this one does it too.
// An effect of React that gives this promise back takes the whole page away (entry 59).
export const scrolled: Element[] = []
Element.prototype.scrollIntoView = function (this: Element) {
  scrolled.push(this)
  return Promise.resolve() as unknown as void
}

// jsdom has no matchMedia either. Here nobody has asked for less motion.
window.matchMedia = () => ({ matches: false }) as MediaQueryList

let close = () => {}

export async function open(again = () => {}) {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
  document.body.innerHTML = '<div id="page"></div>'
  const root = createRoot(document.getElementById('page')!)
  const board = new Board()
  const buyer = new Buyer(() => board.mapNow())
  await act(async () => root.render(<Page board={board} buyer={buyer} rush={new Rush(board)} again={again} />))
  const stop = board.start()
  let leave = () => {}
  await act(async () => {
    leave = buyer.start()
  })
  close = () => {
    stop()
    leave()
    act(() => root.unmount())
  }
  await pass(SECOND / 2)
}

export async function closePage() {
  close()
  close = () => {}
  await inFront(true)
}

export const text = () => document.body.textContent ?? ''
export const message = () => document.querySelector('[role=status]')?.textContent ?? ''
export const crowd = () => document.querySelector('.rush')!
export const outcome = () => crowd().querySelector('[role=status]')?.textContent ?? ''
export const sentence = () => crowd().querySelector('.sentence[role=status]')?.textContent ?? ''
export const startRush = () => click(crowd().querySelector('button'))
export const button = () => document.querySelector('[role=status] button')
export const radios = () => [...document.querySelectorAll<HTMLInputElement>('input[type=radio]')]
export const labels = () => radios().map((one) => one.getAttribute('aria-label'))
export const seat = (row: number, number: number) =>
  document.querySelector<HTMLElement>(`[data-seat="${row}-${number}"]`)

// --- Buying ---

export const column = () => document.querySelector('.column')!
export const now = () => document.querySelector('.now')?.textContent ?? ''
export const heard = () => document.querySelector('.column [role=status]')?.textContent ?? ''
export const buttons = () => [...column().querySelectorAll('button')].map((one) => one.textContent)
export const push = (name: string) =>
  click([...column().querySelectorAll('button')].find((one) => one.textContent === name)!)

export async function type(values: Record<string, string>) {
  for (const [id, value] of Object.entries(values)) {
    document.querySelector<HTMLInputElement>(`#${id}`)!.value = value
  }
}

export async function asGuestOn(row: number, number: number) {
  await click(seat(row, number))
  await push('Go on as a guest')
}
