// The rush: one click, and pretend buyers want one seat at the same moment. Entries 62 and 66 of
// docs/decisions.md. The service does the whole rush and sends the times. The page only shows them.

import type { Board } from './board'
import { ask, silence } from './service'

const SECOND = 1000
const SLOW = 5 * SECOND // after this the page says that there is no answer yet
const LONGEST_REQUEST = 45 * SECOND // the service itself gives up earlier

// The service decides how many there are. The walk in a real browser compares both numbers.
export const BUYERS = 50

export type OneBuyer = { buyer: number; result: 'won' | 'lost' | 'no answer'; ms: number | null }
export type Result = { buyers: OneBuyer[]; seat_is_free: boolean }

export type Rushing = {
  // waiting: somebody clicked, and the service has to answer something first.
  now: 'nothing' | 'waiting' | 'running'
  number: number // of the last rush on this page, so that every picture grows once
  result: Result | null
  news: string // what happens now. The sentence of a result belongs to its picture
}

const WAITING = 'The service is waking up. The rush starts by itself as soon as it answers.'
const OFFLINE = 'This device is offline. The rush starts by itself when the connection is back.'
const GAVE_UP = 'The service has not answered for three minutes. Please start the rush again.'
const NOT_POSSIBLE = 'The rush is not possible right now.'

export class Rush {
  state: Rushing = { now: 'nothing', number: 0, result: null, news: '' }

  private listeners = new Set<() => void>()
  private later: ReturnType<typeof setTimeout> | undefined

  constructor(private board: Board) {
    board.subscribe(this.look)
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  read = () => this.state

  click() {
    if (this.state.now !== 'nothing') return
    clearTimeout(this.later)
    const { service } = this.board.state
    this.show({ now: 'waiting', news: WAITING })
    // Then the page no longer asks by itself, so nobody would notice when the service answers.
    if (service === 'lost' || service === 'resting') this.board.goOn()
    this.look()
  }

  // Something changed on the board. A sleeping service would let the request of a rush wait for a
  // minute, and it would end without a rush. So a remembered click waits for the first answer.
  private look = () => {
    if (this.state.now !== 'waiting') return
    const { awake, service } = this.board.state
    if (awake) void this.begin()
    else if (service === 'lost') this.show({ now: 'nothing', news: GAVE_UP })
    else this.say(service === 'offline' ? OFFLINE : WAITING)
  }

  private async begin() {
    this.show({ now: 'running', news: 'The rush is running.' })
    this.later = setTimeout(() => {
      this.say('The rush is running. There is no answer yet.')
    }, SLOW)
    const stop = new AbortController()
    const tooLong = setTimeout(() => stop.abort(), LONGEST_REQUEST)
    const answer = await ask<Result>('/rush', stop.signal, { method: 'POST' })
    clearTimeout(tooLong)
    clearTimeout(this.later)
    if (answer.kind === 'good') {
      const result = answer.data
      this.show({ now: 'nothing', number: this.state.number + 1, result, news: '' })
      return
    }
    if (answer.kind === 'silent') {
      this.show({ now: 'nothing', news: `${silence()} Please start the rush again.` })
      return
    }
    // During a deploy and after a rollback the page can meet a service that knows no rush yet.
    const known = answer.code !== 'unknown_address'
    this.show({ now: 'nothing', news: known ? answer.sentence : NOT_POSSIBLE })
    // "Try again in 7 seconds" is wrong after 7 seconds.
    if (answer.seconds > 0) {
      this.later = setTimeout(() => {
        this.say('You can start a rush now.')
      }, answer.seconds * SECOND)
    }
  }

  private say(news: string) {
    if (news !== this.state.news) this.show({ news })
  }

  private show(change: Partial<Rushing>) {
    this.state = { ...this.state, ...change }
    for (const listener of this.listeners) listener()
  }
}

// The winner first, then the others by their times, and those without an answer at the end.
export function inOrder(buyers: OneBuyer[]): OneBuyer[] {
  const place = ({ result, ms }: OneBuyer) => (result === 'won' ? -1 : (ms ?? Infinity))
  return buyers.toSorted((a, b) => place(a) - place(b) || a.buyer - b.buyer)
}

// Was somebody told no before the winner heard yes?
export function noCameFirst(buyers: OneBuyer[]): boolean {
  const winner = buyers.find((one) => one.result === 'won')
  return buyers.some((one) => one.result === 'lost' && one.ms! < (winner?.ms ?? 0))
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
