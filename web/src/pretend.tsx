// For the tests: a pretended service, a pretended clock, and the page in a pretended browser.

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { vi } from 'vitest'
import { App } from './App'
import { Board, SECOND } from './board'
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
export const problem = (status: number, detail: string, headers = {}) =>
  json({ detail, code: 'x', request: '0f3a' }, status, headers)

type Reply = () => Response | Promise<Response>

export class Service {
  evenings: Reply = () => json(EVENINGS)
  map: Reply = () => json(seats())
  asked: string[] = []

  constructor() {
    vi.stubGlobal('fetch', (address: string, { signal }: { signal: AbortSignal }) => {
      const path = address.replace('https://service.example', '')
      this.asked.push(path)
      return new Promise<Response>((resolve, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason))
        const reply = path === '/shows' ? this.evenings : this.map
        Promise.resolve().then(reply).then(resolve, reject)
      })
    })
  }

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

let close = () => {}

export async function open() {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
  document.body.innerHTML = '<div id="page"></div>'
  const root = createRoot(document.getElementById('page')!)
  const board = new Board()
  await act(async () => root.render(<App board={board} />))
  const stop = board.start()
  close = () => {
    stop()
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
export const button = () => document.querySelector('[role=status] button')
export const radios = () => [...document.querySelectorAll<HTMLInputElement>('input[type=radio]')]
export const labels = () => radios().map((one) => one.getAttribute('aria-label'))
export const seat = (row: number, number: number) =>
  document.querySelector<HTMLElement>(`[data-seat="${row}-${number}"]`)
