// The rush: one click, and pretend buyers want one seat at the same moment. Entry 62 of
// docs/decisions.md. The service does the whole rush and sends the times. The page only shows them.

import { ask, silence } from './service'

const SECOND = 1000
const SLOW = 5 * SECOND // after this the page says that there is no answer yet
const LONGEST_REQUEST = 45 * SECOND // the service itself gives up earlier

// The service decides how many there are. The walk in a real browser compares both numbers.
export const BUYERS = 30

export type OneBuyer = { buyer: number; result: 'won' | 'lost' | 'no answer'; ms: number | null }
export type Result = { buyers: OneBuyer[]; seat_is_free: boolean }

export type Rushing = {
  running: boolean
  number: number // of the last rush on this page, so that every picture grows once
  result: Result | null // sorted by the answers, those without one at the end
  news: string // one sentence, also for a screen reader
}

export class Rush {
  state: Rushing = { running: false, number: 0, result: null, news: '' }

  private listeners = new Set<() => void>()
  private later: ReturnType<typeof setTimeout> | undefined

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  read = () => this.state

  async begin() {
    if (this.state.running) return
    clearTimeout(this.later)
    this.show({ running: true, news: 'The rush is running.' })
    this.later = setTimeout(() => {
      this.show({ news: 'The rush is running. There is no answer yet.' })
    }, SLOW)
    const stop = new AbortController()
    const tooLong = setTimeout(() => stop.abort(), LONGEST_REQUEST)
    const answer = await ask<Result>('/rush', stop.signal, { method: 'POST' })
    clearTimeout(tooLong)
    clearTimeout(this.later)
    if (answer.kind === 'good') {
      const buyers = answer.data.buyers.toSorted((a, b) => (a.ms ?? Infinity) - (b.ms ?? Infinity))
      const result = { ...answer.data, buyers }
      const number = this.state.number + 1
      this.show({ running: false, number, result, news: inWords(result) })
      return
    }
    if (answer.kind === 'silent') {
      this.show({ running: false, news: `${silence()} Please start the rush again.` })
      return
    }
    this.show({ running: false, news: answer.sentence })
    // "Try again in 7 seconds" is wrong after 7 seconds.
    if (answer.seconds > 0) {
      this.later = setTimeout(() => {
        this.show({ news: 'You can start a rush now.' })
      }, answer.seconds * SECOND)
    }
  }

  private show(change: Partial<Rushing>) {
    this.state = { ...this.state, ...change }
    for (const listener of this.listeners) listener()
  }
}

// Whole milliseconds, always rounded up, so that nothing looks faster than it was.
export const inMs = (ms: number) => `${Math.ceil(ms).toLocaleString('en')} ms`

export function inWords({ buyers, seat_is_free }: Result): string {
  const winner = buyers.find((one) => one.result === 'won')
  const lost = buyers.filter((one) => one.result === 'lost')
  const silent = buyers.filter((one) => one.result === 'no answer').length
  const last = Math.max(...buyers.map((one) => one.ms ?? 0))
  const words = [
    winner
      ? `Buyer ${winner.buyer} had the seat after ${inMs(winner.ms ?? 0)}.`
      : 'Nobody got the seat.',
  ]
  if (lost.length > 0) {
    words.push(`${lost.length} were told no, and the last answer came after ${inMs(last)}.`)
  }
  if (silent > 0) words.push(`${silent} got no answer in time.`)
  if (!seat_is_free) {
    words.push('The winner could not let the seat go, so it is free again within two minutes.')
  }
  return words.join(' ')
}
