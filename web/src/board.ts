// What the page knows, and when it asks the service again. Entry 51 of docs/decisions.md.
//
// Once a second beat() looks at the clock and decides. There is never more than one request on its
// way, and none while the page is not in front.

import { ask, isOffline, UNKNOWN, type Answer, type Evening, type Seat } from './service'

export const SECOND = 1000
export const MINUTE = 60 * SECOND
const MAP_AGAIN = 5 * SECOND
const EVENINGS_AGAIN = MINUTE
const COPY_IS_OLD = 2 * SECOND
const AFTER_AN_ERROR = 5 * SECOND
const SLOW = 3 * SECOND // after this the page says that the service is waking up
const LONGEST_REQUEST = 30 * SECOND
const GIVE_UP = 3 * MINUTE
const NOBODY_THERE = 10 * MINUTE

export type State = {
  evenings: Evening[] | null
  chosen: number | null
  seats: Seat[] | null
  begun: number[] // the evenings on the screen that can no longer be chosen
  // waking: no answer yet. lost: no answer for three minutes. resting: nobody touched the page.
  // offline: no answer, and the browser says that this device has no connection.
  service: 'answers' | 'waking' | 'offline' | 'lost' | 'resting'
  awake: boolean // the last thing we know is an answer. The rush waits for this
  everAnswered: boolean // since this page was opened
  error: string | null // a sentence of the service
}

type Question = 'evenings' | 'map'

export class Board {
  state: State = {
    evenings: null,
    chosen: null,
    seats: null,
    begun: [],
    service: 'answers',
    awake: false,
    everAnswered: false,
    error: null,
  }

  private listeners = new Set<() => void>()
  private due: Record<Question, number> = { evenings: 0, map: 0 }
  private onItsWay: { question: Question; since: number; stop: AbortController } | null = null
  private notBefore = 0 // after an error or a 429 nothing is asked before this moment
  private silentSince: number | null = null
  private touched = Date.now()
  private eveningsFrom = 0 // when the evenings on the screen were asked for
  private onSale: number[] = [] // the evenings that the service named the last time
  private errorFrom: Question | null = null
  private onceMore = false
  private known = new Map<number, { state: Seat['state']; until: number }>() // see mapNow()

  start(): () => void {
    const timer = setInterval(this.beat, SECOND)
    const events: [EventTarget, string, () => void][] = [
      [document, 'visibilitychange', this.cameBack],
      [window, 'pointerdown', this.touch],
      [window, 'keydown', this.touch],
      [window, 'online', this.connection],
      [window, 'offline', this.connection],
    ]
    for (const [where, name, work] of events) where.addEventListener(name, work)
    this.beat()
    return () => {
      clearInterval(timer)
      this.onItsWay?.stop.abort()
      this.onItsWay = null
      for (const [where, name, work] of events) where.removeEventListener(name, work)
    }
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  read = () => this.state

  choose(id: number) {
    if (id === this.state.chosen || this.state.begun.includes(id)) return
    if (this.onItsWay?.question === 'map') this.forget()
    this.due.map = 0
    this.show({ chosen: id, seats: null })
    this.beat()
  }

  // The button after ten quiet minutes, and the one after three minutes without an answer.
  goOn() {
    this.touch()
    this.silentSince = null
    this.due = { evenings: 0, map: 0 }
    this.show({ service: 'answers', awake: false }) // it may have fallen asleep since then
    this.beat()
  }

  // Something happened to a seat, so the map is asked for at once. The service may answer with a
  // copy that is one second old (entry 29), so the page asks once more after two seconds.
  // ids, state: what the service has just said about these seats. Until that second answer the page
  // knows them better than the copy, so it marks them itself.
  mapNow = (ids: number[] = [], state: Seat['state'] = 'free') => {
    const now = Date.now()
    for (const id of ids) this.known.set(id, { state, until: now + COPY_IS_OLD })
    if (this.state.seats) this.show({ seats: this.corrected(this.state.seats, now) })
    if (this.onItsWay?.question === 'map') this.forget()
    this.due.map = 0
    this.onceMore = true
    this.beat()
  }

  private corrected = (seats: Seat[], asked: number): Seat[] =>
    seats.map((one) => {
      const known = this.known.get(one.id)
      return known && asked < known.until ? { ...one, state: known.state } : one
    })

  private touch = () => {
    this.touched = Date.now()
  }

  // Coming back to the page is a touch too, so it asks at once, also if it rested or had given up.
  private cameBack = () => {
    if (document.hidden) return
    this.touch()
    this.silentSince = null // the time in the background does not count as waiting
    if (this.state.service === 'resting' || this.state.service === 'lost') this.goOn()
    else this.beat()
  }

  // The connection came or went. In both cases a new request shows at once how things are now.
  private connection = () => {
    if (this.state.service === 'resting') return
    this.forget()
    this.notBefore = 0
    this.silentSince = null
    this.due = { evenings: 0, map: 0 }
    if (this.state.service === 'lost') this.show({ service: 'waking' })
    this.beat()
  }

  private forget() {
    this.onItsWay?.stop.abort()
    this.onItsWay = null
  }

  private beat = () => {
    const now = Date.now()
    this.closeEvenings()
    if (document.hidden || this.state.service === 'lost' || this.state.service === 'resting') return
    if (now - this.touched >= NOBODY_THERE) {
      this.forget()
      this.show({ service: 'resting' })
      return
    }
    if (this.onItsWay && now - this.onItsWay.since >= SLOW) this.noAnswer(this.onItsWay.since)
    if (this.silentSince !== null && now - this.silentSince >= GIVE_UP) {
      this.forget()
      this.show({ service: 'lost' })
      return
    }
    if (this.onItsWay && now - this.onItsWay.since >= LONGEST_REQUEST) {
      this.askSoon(this.onItsWay.question, 0)
      this.forget()
    }
    if (this.onItsWay || now < this.notBefore) return
    const { chosen, begun } = this.state
    const mapWanted = chosen !== null && !begun.includes(chosen)
    if (now >= this.due.evenings && (!mapWanted || this.due.evenings <= this.due.map)) {
      void this.send('evenings', '/shows', this.newEvenings)
    } else if (mapWanted && now >= this.due.map) {
      void this.send('map', `/shows/${chosen}/seats`, (seats: Seat[], asked) =>
        this.show({ seats: this.corrected(seats, asked) }),
      )
    }
  }

  private async send<T>(question: Question, path: string, keep: (data: T, asked: number) => void) {
    const since = Date.now()
    const mine = { question, since, stop: new AbortController() }
    this.onItsWay = mine
    if (question === 'evenings') this.due.evenings = since + EVENINGS_AGAIN
    else {
      this.due.map = since + (this.onceMore ? COPY_IS_OLD : MAP_AGAIN)
      this.onceMore = false
    }
    const answer: Answer<T> = await ask<T>(path, mine.stop.signal)
    if (this.onItsWay !== mine) return // another evening was chosen, or it took too long
    this.onItsWay = null

    if (answer.kind === 'silent') {
      this.askSoon(question, 0)
      this.noAnswer(since)
      return
    }
    this.silentSince = null
    this.show({ service: 'answers', awake: true, everAnswered: true })
    if (answer.kind === 'error') {
      this.askSoon(question, answer.seconds * SECOND)
      this.errorFrom = question
      const again = answer.sentence === UNKNOWN ? ' The page asks again.' : ''
      this.show({ error: answer.sentence + again })
      return
    }
    if (this.errorFrom === question) this.show({ error: null })
    keep(answer.data, since)
    if (question === 'evenings') this.beat() // so that the map does not wait for the next second
  }

  private askSoon(question: Question, wait: number) {
    this.notBefore = Date.now() + Math.max(wait, AFTER_AN_ERROR)
    this.due[question] = this.notBefore
  }

  private noAnswer(since: number) {
    // Without a connection the service is not to blame, so the three minutes do not run. The page
    // still asks, because a browser can be wrong about the connection.
    this.silentSince = isOffline() ? null : (this.silentSince ?? since)
    this.show({ service: isOffline() ? 'offline' : 'waking', awake: false })
  }

  private newEvenings = (evenings: Evening[], asked: number) => {
    this.eveningsFrom = asked
    this.onSale = evenings.map((one) => one.id)
    const first = evenings.find((one) => one.free_seats > 0) ?? evenings[0]
    const chosen = this.state.chosen ?? first?.id ?? null
    // If the chosen evening has begun, the service no longer names it. It stays on the screen.
    const gone = chosen !== null && !this.onSale.includes(chosen)
    const old = this.state.evenings?.filter((one) => gone && one.id === chosen)
    this.show({ evenings: [...(old ?? []), ...evenings], chosen })
    this.closeEvenings()
  }

  // An evening closes at its time. The clock of the visitor can be wrong, so the service is asked
  // right after that. If it still sells the evening, it opens again.
  private closeEvenings() {
    const over = (one: Evening) => {
      const start = Date.parse(one.starts_at)
      return !this.onSale.includes(one.id) || (Date.now() >= start && this.eveningsFrom < start)
    }
    const begun = (this.state.evenings ?? []).filter(over).map((one) => one.id)
    if (begun.join() === this.state.begun.join()) return
    this.show({ begun })
    this.due.evenings = 0
  }

  private show(change: Partial<State>) {
    this.state = { ...this.state, ...change }
    for (const listener of this.listeners) listener()
  }
}
