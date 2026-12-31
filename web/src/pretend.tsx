// For the tests: a pretended service, a pretended clock, and the page in a pretended browser.

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { vi } from 'vitest'
import { Page } from './App'
import { Board, MINUTE, SECOND } from './board'
import { Buyer, type Ticket } from './buyer'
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

const ROWS = 'ABCDEFGHIJ'

// The seats of the first evening have the numbers 1 to 200, those of the next one 201 to 400.
export function seats(states: Record<string, Seat['state']> = {}, show_id = 1): Seat[] {
  return [...ROWS].flatMap((row, r) =>
    Array.from({ length: 20 }, (_, n) => ({
      id: (show_id - 1) * 200 + r * 20 + n + 1,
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
export const refuse =
  (status: number, code: string, detail = code, headers = {}, more = {}) =>
  () =>
    problem(status, detail, headers, code, more)
// Somebody else has these seats of the order.
export const taken = (...seat_ids: number[]) =>
  refuse(409, 'seats_taken', 'Some of these seats are taken.', {}, { seat_ids })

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

type Reply = (got: Got) => Response | Promise<Response>

// One request, as the service sees it.
export type Got = { what: string; headers: Record<string, string>; body: any; at: number }

// "PUT /orders/7/confirm" is about number 7.
export const idIn = (what: string) => what.split('/')[2]!

// An order, as the service keeps it.
type Kept = { buyer: string; seat_ids: number[]; ends: number; bookings: Ticket[] }

// A row of "My bookings". Without an order: booked alone, with version 1.1.
export const booking = (booking_id: number, seat_id: number, order_id: string | null = null) => ({
  booking_id,
  order_id,
  seat_id,
  row: ROWS[Math.floor((seat_id - 1) / 20)]!,
  number: ((seat_id - 1) % 20) + 1,
  show_id: 1,
  title: 'The Evening Show',
  starts_at: EVENINGS[0]!.starts_at,
})

export class Service {
  evenings: Reply = () => json(EVENINGS)
  map: Reply = ({ what }) => json(seats({}, Number(idIn(what))))
  asked: string[] = []

  // What only a buyer asks. Each action is a function, so a test can put another one in its place.
  got: Got[] = []
  clock = 0 // how much the clock of the service is ahead of the one of the visitor
  signUp: Reply = ({ body }) => json({ name: body.name }, 201)
  logIn: Reply = ({ body }) => {
    const token = `token-${this.count('POST /auth/login')}`
    this.names.set(`Bearer ${token}`, body.name)
    return json({ access_token: token })
  }
  rush: Reply = () => json(rushed())

  // Orders work as in the real service (app/orders.py). One number is one order of one buyer, its
  // end never moves, and its seats are held all together or not at all.
  orders = new Map<string, Kept>()
  private names = new Map<string, string>()

  hold: Reply = ({ what, body: { seat_ids }, headers }) => {
    const buyer = this.names.get(headers['Authorization']!) ?? ''
    const old = this.orders.get(idIn(what))
    if (old && (old.buyer !== buyer || old.seat_ids.join() !== seat_ids.join()))
      return refuse(409, 'order_used')()
    if (old && old.bookings.length > 0) return refuse(409, 'already_paid')()
    if (old && old.ends <= Date.now()) return refuse(410, 'order_ended')()
    const others = [...this.orders.values()].filter(
      (one) => one !== old && (one.ends > Date.now() || one.bookings.length > 0),
    )
    const theirs = others.flatMap((one) => one.seat_ids)
    const gone = seat_ids.filter((id: number) => theirs.includes(id))
    if (gone.length > 0) return taken(...gone)()
    const order = old ?? { buyer, seat_ids, ends: Date.now() + 2 * MINUTE, bookings: [] }
    this.orders.set(idIn(what), order)
    const ends_at = new Date(order.ends + this.clock).toISOString()
    const seconds_left = (order.ends - Date.now()) / SECOND
    return json({ order_id: idIn(what), seat_ids, ends_at, seconds_left }, old ? 200 : 201)
  }

  confirm: Reply = ({ what }) => {
    const order = this.orders.get(idIn(what))!
    const last = 16 + [...this.orders.values()].flatMap((one) => one.bookings).length
    // The same request again gets the same answer.
    if (order.bookings.length === 0)
      order.bookings = order.seat_ids.map((id, n) => booking(last + 1 + n, id, idIn(what)))
    const booked = order.bookings.map(({ booking_id, seat_id }) => ({ booking_id, seat_id }))
    return json({ order_id: idIn(what), bookings: booked }, 201)
  }

  letGo: Reply = ({ what }) => {
    const order = this.orders.get(idIn(what))
    if (!order) return refuse(404, 'no_such_order')()
    if (order.bookings.length > 0) return refuse(409, 'booking_is_final')()
    order.ends = Math.min(order.ends, Date.now())
    return new Response(null, { status: 204 })
  }

  bookings: Reply = ({ headers }) => {
    const buyer = this.names.get(headers['Authorization']!)
    const mine = [...this.orders.values()].filter((one) => one.buyer === buyer)
    const rows = mine.flatMap((one) => one.bookings).toSorted((a, b) => b.booking_id - a.booking_id)
    return json({ bookings: rows, more: false }) // the newest first
  }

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

  private replyTo(what: string): Reply {
    if (what === 'GET /shows') return this.evenings
    if (what.startsWith('GET /shows/')) return this.map
    if (what === 'GET /me/bookings') return this.bookings
    if (what === 'POST /rush') return this.rush
    if (what === 'POST /auth/signup') return this.signUp
    if (what === 'POST /auth/login') return this.logIn
    if (what.startsWith('PUT /orders/')) return this.hold
    if (what.startsWith('POST /orders/')) return this.confirm
    if (what.startsWith('DELETE /orders/')) return this.letGo
    return refuse(404, 'unknown_address') // as the real one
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
// The service does what it was asked for, but its answer gets lost.
export const lost =
  (reply: Reply): Reply =>
  async (got) => {
    await reply(got)
    return nobody(got)
  }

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
  const buyer = new Buyer(board.mapNow)
  const page = <Page board={board} buyer={buyer} rush={new Rush(board)} again={again} />
  await act(async () => root.render(page))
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

// As a person reads it. The page has \u00a0 where no line may end, and orders.test.tsx looks at it.
const words = (one: Element | null) => (one?.textContent ?? '').replaceAll('\u00a0', ' ')

export const text = () => words(document.body)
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
export const now = () => words(document.querySelector('.now'))
export const heard = () => words(document.querySelector('.column [role=status]'))
export const myBookings = () => [...column().querySelectorAll('.rest li')].map(words)
export const ticket = () => words(document.querySelector('.ticket'))
export const buttons = () => [...column().querySelectorAll('button')].map((one) => one.textContent)
export const push = (name: string) =>
  click([...column().querySelectorAll('button')].find((one) => one.textContent === name)!)

export async function type(values: Record<string, string>) {
  for (const [id, value] of Object.entries(values)) {
    document.querySelector<HTMLInputElement>(`#${id}`)!.value = value
  }
}

// choose('A11', 'B13') clicks on these seats, one after the other.
const at = (name: string) => seat(ROWS.indexOf(name[0]!), Number(name.slice(1)))
export async function choose(...names: string[]) {
  for (const name of names) await click(at(name))
}
// What the map shows and what a screen reader hears: "seat chosen", "Row A, seat 11, chosen, ..."
export const look = (name: string) => [at(name)?.className, at(name)?.getAttribute('aria-label')]
export const chosen = () =>
  [...document.querySelectorAll('.hall .chosen')].map((one) => one.getAttribute('data-id'))

export async function asGuestOn(row: number, number: number) {
  await click(seat(row, number))
  await push('Go on as a guest')
}

export async function logIn(name = 'Asha') {
  await push('Log in')
  await type({ name, password: 'long enough' })
  await push('Log in')
}
