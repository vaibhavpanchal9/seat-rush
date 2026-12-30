// Who is buying, the hold and its countdown, and the bookings. Entries 56 to 58 of
// docs/decisions.md.
//
// There is never more than one action at a time. While one is running, "busy" says which one, and
// every other click is ignored. The service decides everything. The page only asks and shows.

import { ask, isOffline, silence, UNKNOWN, type Answer, type Refusal, type Request } from './service'

const SECOND = 1000
const MINUTE = 60 * SECOND
const ASK_AGAIN = 5 * SECOND
const SLOW = 3 * SECOND // after this the page says that there is no answer yet
const LONGEST_REQUEST = 10 * SECOND
const KEEP_ASKING = 2 * MINUTE
const LAST_CALL = 30 // seconds. A screen reader hears the time then
const STORED = 'seat-rush' // the name in sessionStorage

export type Place = {
  seat_id: number
  show_id: number
  title: string
  starts_at: string
  row: string
  number: number
}
export type Ticket = Place & { booking_id: number }
export type Hold = {
  id: string
  place: Place
  ends: number // by the clock of this computer, see holdSeat()
  key: string // the Idempotency-Key: one for each hold
  asked: boolean // "Confirm" was sent, and there is no clear answer yet
}
export type Wrong = { name?: string; password?: string }

export type Buying = {
  name: string | null // null: nobody is logged in
  guest: boolean
  form: 'log in' | 'sign up' | null
  wanted: Place | null // the seat that was clicked and is not held yet
  hold: Hold | null
  left: number // seconds
  busy: 'entering' | 'holding' | 'confirming' | 'letting go' | 'leaving' | null
  slow: boolean
  ticket: Ticket | null // of the booking that was made just now
  bookings: Ticket[] | null // null: not known yet
  more: boolean // there are older ones that the service did not send
  noBookings: boolean // the service did not send them
  news: string | null // one sentence: what happened
  wrong: Wrong // a sentence for each field of the form
  said: { text: string; times: number } // what a screen reader hears
}

const NOBODY: Buying = {
  name: null,
  guest: false,
  form: null,
  wanted: null,
  hold: null,
  left: 0,
  busy: null,
  slow: false,
  ticket: null,
  bookings: null,
  more: false,
  noBookings: false,
  news: null,
  wrong: {},
  said: { text: '', times: 0 },
}

// Some sentences of the service are for programs. These are for people.
const OUR_WORDS: Record<string, string> = {
  payment_refused: 'The payment was refused. You still hold the seat, so please try again.',
  key_used: `${UNKNOWN} Please try again.`,
  wrong_key: `${UNKNOWN} Please try again.`,
}
export const NAME_RULE = '3 to 20 letters from a to z, digits, - or _.'
export const PASSWORD_RULE = '8 to 128 characters.'

export const seatName = (place: { row: string; number: number }) => `${place.row} ${place.number}`

type Sent<T> = { answer: Answer<T>; at: number; tries: number }

export class Buyer {
  state: Buying = NOBODY

  private token = ''
  private listeners = new Set<() => void>()
  private stop = new AbortController()

  constructor(private mapNow: () => void) {}

  start(): () => void {
    this.stop = new AbortController()
    this.remember()
    const timer = setInterval(this.beat, SECOND / 4)
    return () => {
      clearInterval(timer)
      this.stop.abort()
    }
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  read = () => this.state

  // --- Choosing a seat ---------------------------------------------------------------------------

  // state: what the map says about this seat.
  choose(place: Place, state: 'free' | 'held' | 'booked', begun: boolean) {
    const { busy, hold, bookings, name } = this.state
    if (busy) return
    const seat = seatName(place)
    this.show({ ticket: null, news: null })
    if (bookings?.some((one) => one.seat_id === place.seat_id)) {
      this.tell(`${seat} is yours. You have booked it.`)
    } else if (hold?.asked) {
      this.tell(`It is not clear yet if ${seatName(hold.place)} is booked. Please ask again first.`)
    } else if (hold?.place.seat_id === place.seat_id) {
      this.tell(`You already hold ${seat}.`)
    } else if (begun) {
      this.tell('This evening has begun. Its seats are no longer for sale.')
    } else if (state === 'booked') {
      this.tell(`${seat} is booked. Please choose a free seat.`)
    } else if (state === 'held') {
      this.tell(`Somebody else holds ${seat}. It can be free again within two minutes.`)
    } else if (name === null) {
      this.show({ wanted: place })
      this.say(`Who is buying ${seat}? The next Tab after the map reaches the answers.`)
    } else {
      void this.holdSeat(place)
    }
  }

  private async holdSeat(place: Place) {
    const seat = seatName(place)
    this.begin('holding', { wanted: place, news: null })
    type Held = { hold_id: string; ends_at: string; seconds_left?: number }
    const { answer, at } = await this.send<Held>(`/seats/${place.seat_id}/hold`, { method: 'POST' })
    if (this.gone) return
    if (answer.kind === 'silent') {
      this.end({ wanted: null })
      this.tell(`${silence()} Please choose ${seat} again.`)
      return
    }
    if (answer.kind === 'error') {
      if (answer.code === 'not_logged_in') return this.loginHasEnded(place)
      this.end({ wanted: null })
      const { hold } = this.state
      const still = hold ? ` You still hold ${seatName(hold.place)}.` : ''
      const taken = answer.code === 'seat_taken'
      this.tell((taken ? `Somebody was faster: ${seat} is taken.` : inWords(answer)) + still)
      if (taken) this.mapNow()
      return
    }
    const { hold_id, ends_at, seconds_left } = answer.data
    // The countdown begins with the moment when the request was sent. So it never ends too late,
    // and a wrong clock of the visitor does not matter. An old service does not send the seconds.
    const ends = seconds_left === undefined ? Date.parse(ends_at) : at + seconds_left * SECOND
    const old = this.state.hold
    const hold = { id: hold_id, place, ends, key: crypto.randomUUID(), asked: false }
    const left = secondsTo(ends)
    this.end({ wanted: null, hold, left, news: null })
    this.say(`${seat} is held for you for ${inFull(left)}.`)
    this.mapNow()
    // Only now, when the new seat is safe. So nobody ends up without a seat.
    if (old) void this.letOldGo(old)
  }

  private async letOldGo(old: Hold) {
    const rules = { until: old.ends, quiet: true }
    const { answer } = await this.send(`/holds/${old.id}`, { method: 'DELETE' }, rules)
    if (this.gone || answer.kind !== 'good') return // then it ends by itself
    this.mapNow()
  }

  // --- The hold ----------------------------------------------------------------------------------

  private beat = () => {
    const { hold, busy, left: before } = this.state
    if (!hold) return
    const left = secondsTo(hold.ends)
    if (left !== before) this.show({ left })
    if (left > 0) {
      if (before > LAST_CALL && left <= LAST_CALL && !hold.asked) {
        this.say(`${seatName(hold.place)} is held for ${inFull(left)} more.`)
      }
      return
    }
    // While an answer is missing, the hold may have become a booking.
    if (hold.asked || busy === 'letting go' || busy === 'leaving') return
    this.isOver(hold)
  }

  private isOver(hold: Hold) {
    this.show({ hold: null })
    this.tell(`Your two minutes are over. ${seatName(hold.place)} is free again.`)
    this.mapNow()
  }

  async confirm() {
    const { hold, busy } = this.state
    if (!hold || busy) return
    this.begin('confirming', { hold: { ...hold, asked: true }, news: null })
    // The same key for every try, so nothing can be booked twice.
    const request = { method: 'POST', key: hold.key } as const
    const { answer, tries } = await this.send<{ booking_id: number }>(
      `/holds/${hold.id}/confirm`,
      request,
      { alsoAfterErrors: true },
    )
    if (this.gone) return
    if (answer.kind === 'good') {
      return this.isBooked({ ...hold.place, booking_id: answer.data.booking_id })
    }
    if (answer.kind === 'silent' || !isClear(answer) || answer.code === 'already_booked') {
      return this.lookForBooking(hold)
    }
    switch (answer.code) {
      case 'not_logged_in':
        // If a try before had no answer, only the bookings can say how it ended.
        return this.loginHasEnded(tries === 1 && !this.state.guest ? hold.place : null, tries > 1)
      case 'hold_ended':
      case 'no_such_hold':
        this.end({})
        return this.isOver(hold)
      case 'payment_refused':
        // This key now always says "refused". A new try is a new payment, so it needs a new key.
        this.end({ hold: { ...hold, key: crypto.randomUUID(), asked: false } })
        return this.tell(inWords(answer))
      default:
        this.end({ hold: { ...hold, asked: false } })
        return this.tell(inWords(answer))
    }
  }

  // There was no clear answer to "Confirm". The list of the bookings knows it.
  private async lookForBooking(hold: Hold) {
    const { answer } = await this.askForBookings({ until: Date.now() + 20 * SECOND })
    if (this.gone) return
    const seat = seatName(hold.place)
    if (answer.kind !== 'good') {
      if (isLoginEnded(answer)) return this.loginHasEnded(null, true)
      this.end({})
      return this.tell(`${silence()} It is not clear yet if ${seat} is booked.`)
    }
    const found = answer.data.bookings.find((one) => one.seat_id === hold.place.seat_id)
    if (found) return this.isBooked(found)
    if (secondsTo(hold.ends) > 0) {
      this.end({ hold: { ...hold, asked: false } })
      return this.tell(`${seat} is not booked yet. Please confirm again.`)
    }
    this.end({ hold: null })
    this.tell(`Your two minutes are over, and ${seat} is not booked.`)
    this.mapNow()
  }

  private isBooked(ticket: Ticket) {
    const { bookings } = this.state
    const others = bookings?.filter((one) => one.booking_id !== ticket.booking_id)
    this.end({ hold: null, ticket, news: null, bookings: others ? [ticket, ...others] : null })
    if (!others) void this.loadBookings()
    this.say(`${seatName(ticket)} is booked. The number of your booking is ${ticket.booking_id}.`)
    this.mapNow()
  }

  async letGo() {
    const { hold, busy } = this.state
    if (!hold || busy || hold.asked) return
    this.begin('letting go', { news: null })
    const { answer } = await this.send(
      `/holds/${hold.id}`,
      { method: 'DELETE' },
      { until: hold.ends, alsoAfterErrors: true },
    )
    if (this.gone) return
    const seat = seatName(hold.place)
    if (answer.kind === 'good') {
      this.end({ hold: null })
      this.tell(`You let ${seat} go. It is free again.`)
      return this.mapNow()
    }
    if (answer.kind === 'error') {
      if (answer.code === 'not_logged_in') return this.loginHasEnded(null)
      if (answer.code === 'booking_is_final') return this.lookForBooking(hold)
    }
    this.end({})
    this.tell(`${silence()} ${seat} is free again when its two minutes are over.`)
  }

  // --- Who is buying -----------------------------------------------------------------------------

  open(form: Buying['form']) {
    if (!this.state.busy) this.show({ form, wrong: {}, news: null })
  }

  // The page makes the account itself. Nobody ever sees the password, and it is kept nowhere.
  async asGuest() {
    if (this.state.busy) return
    this.begin('entering', { news: null })
    for (let n = 1; ; n += 1) {
      const name = `guest-${letters(6)}`
      const answer = await this.signUp(name, letters(40)) // one after the other, never together
      if (this.gone) return
      if (answer.kind === 'good') return this.hasEntered(name, answer.data.access_token, true, true)
      const taken = answer.kind === 'error' && answer.code === 'name_taken'
      if (!taken || n === 5) return this.notEntered(answer)
    }
  }

  async enter(typed: string, password: string) {
    const { form, busy } = this.state
    if (busy || !form) return
    const wrong: Wrong = {}
    if (!/^[A-Za-z0-9_-]{3,20}$/.test(typed)) wrong.name = `A name has ${NAME_RULE}`
    const length = [...password].length
    if (length < 8 || length > 128) wrong.password = `A password has ${PASSWORD_RULE}`
    this.show({ wrong, news: null })
    if (wrong.name || wrong.password) return
    const name = typed.toLowerCase() // as the service does it
    this.begin('entering', {})
    const isNew = form === 'sign up'
    const answer = await (isNew ? this.signUp(name, password) : this.logIn(name, password))
    if (this.gone) return
    if (answer.kind === 'good') this.hasEntered(name, answer.data.access_token, false, isNew)
    else this.notEntered(answer)
  }

  private async signUp(name: string, password: string): Promise<Answer<{ access_token: string }>> {
    const body = { name, password }
    const { answer, tries } = await this.send<object>('/auth/signup', { method: 'POST', body })
    // If the first answer was lost, the name can be taken by this very account.
    const maybeOurs = answer.kind === 'error' && answer.code === 'name_taken' && tries > 1
    if (answer.kind !== 'good' && !maybeOurs) return answer
    const entered = await this.logIn(name, password)
    const notOurs = maybeOurs && entered.kind === 'error' && entered.code === 'wrong_login'
    return notOurs ? answer : entered
  }

  private async logIn(name: string, password: string) {
    const body = { name, password }
    const sent = await this.send<{ access_token: string }>('/auth/login', { method: 'POST', body })
    return sent.answer
  }

  private hasEntered(name: string, token: string, guest: boolean, isNew: boolean) {
    this.token = token
    const { wanted } = this.state
    this.end({ name, guest, form: null, wrong: {}, bookings: isNew ? [] : null })
    if (!isNew) void this.loadBookings()
    if (wanted) void this.holdSeat(wanted)
    else this.say(`You are logged in as ${name}.`)
  }

  private notEntered(answer: Exclude<Answer<unknown>, { kind: 'good' }>) {
    const wrong: Wrong = {}
    if (answer.kind === 'error' && this.state.form) {
      if (answer.code === 'name_taken') wrong.name = answer.sentence
      if (answer.code === 'wrong_login') wrong.password = answer.sentence
      if (answer.fields.includes('name')) wrong.name = `A name has ${NAME_RULE}`
      if (answer.fields.includes('password')) wrong.password = 'Please take another password.'
    }
    this.end({ wrong })
    if (wrong.name || wrong.password) return // it stands at its field
    const silent = `${silence()} Please try again.`
    this.tell(answer.kind === 'silent' ? silent : inWords(answer))
  }

  private loginHasEnded(wanted: Place | null, unclear = false) {
    this.forget({ wanted })
    this.tell(`Your login has ended.${unclear ? ' Log in again and look at your bookings.' : ''}`)
  }

  async logOut() {
    const { hold, busy } = this.state
    if (busy) return
    this.begin('leaving', { news: null })
    let end = ''
    if (hold && !hold.asked && secondsTo(hold.ends) > 0) {
      // Only one try. Who wants to leave should not wait for minutes.
      const { answer } = await this.send(`/holds/${hold.id}`, { method: 'DELETE' }, { until: 0 })
      if (this.gone) return
      const seat = seatName(hold.place)
      end = ` ${seat} is free again${answer.kind === 'good' ? '' : ' within two minutes'}.`
    }
    this.forget({})
    this.tell(`You are logged out.${end}`)
    if (hold) this.mapNow()
  }

  private forget(change: Partial<Buying>) {
    this.token = ''
    this.show({ ...NOBODY, said: this.state.said, ...change })
  }

  // --- The bookings ------------------------------------------------------------------------------

  async loadBookings() {
    const token = this.token
    this.show({ noBookings: false })
    const { answer } = await this.askForBookings({ quiet: true })
    if (this.gone || this.token !== token) return
    if (isLoginEnded(answer) && !this.state.busy) this.loginHasEnded(null)
    else if (answer.kind !== 'good') this.show({ noBookings: this.state.bookings === null })
  }

  private async askForBookings(rules: Rules) {
    const token = this.token
    const sent = await this.send<{ bookings: Ticket[]; more: boolean }>('/me/bookings', {}, rules)
    if (sent.answer.kind === 'good' && !this.gone && this.token === token) {
      const { bookings, more } = sent.answer.data
      // One that was booked while this answer was on its way is not in it.
      const { ticket } = this.state
      const newer = ticket && !bookings.some((one) => one.booking_id === ticket.booking_id)
      this.show({ bookings: newer ? [ticket, ...bookings] : bookings, more, noBookings: false })
    }
    return sent
  }

  // --- Asking ------------------------------------------------------------------------------------

  // Asks again every five seconds while there is no answer. alsoAfterErrors: also after an error
  // that does not say how it ended.
  private async send<T>(path: string, request: Request, rules: Rules = {}): Promise<Sent<T>> {
    const { until = Date.now() + KEEP_ASKING, alsoAfterErrors = false, quiet = false } = rules
    const slow = quiet ? undefined : setTimeout(this.isSlow, SLOW)
    const token = this.token
    for (let tries = 1; ; tries += 1) {
      const at = Date.now()
      const one = new AbortController()
      const tooLong = setTimeout(() => one.abort(), LONGEST_REQUEST)
      const stop = AbortSignal.any([one.signal, this.stop.signal])
      const answer = await ask<T>(path, stop, { ...request, token })
      clearTimeout(tooLong)
      const unclear = answer.kind === 'silent' || (alsoAfterErrors && !isClear(answer))
      const seconds = answer.kind === 'error' ? answer.seconds : 0
      const wait = Math.max(seconds * SECOND, ASK_AGAIN)
      if (!unclear || this.gone || Date.now() + wait >= until) {
        clearTimeout(slow)
        return { answer, at, tries }
      }
      await new Promise((resolve) => setTimeout(resolve, wait))
    }
  }

  private isSlow = () => {
    this.show({ slow: true })
    this.say(noAnswerYet(this.state.busy))
  }

  private get gone() {
    return this.stop.signal.aborted
  }

  // --- What the page knows -----------------------------------------------------------------------

  private begin(busy: Buying['busy'], change: Partial<Buying>) {
    this.show({ ...change, busy, slow: false })
  }

  private end(change: Partial<Buying>) {
    this.show({ ...change, busy: null, slow: false })
  }

  // On the screen and for a screen reader.
  private tell(news: string) {
    this.show({ news })
    this.say(news)
  }

  say(text: string) {
    this.show({ said: { text, times: this.state.said.times + 1 } })
  }

  private show(change: Partial<Buying>) {
    this.state = { ...this.state, ...change }
    if ('hold' in change || 'name' in change) this.store()
    for (const listener of this.listeners) listener()
  }

  // sessionStorage lasts as long as this tab, also over a reload. A browser can refuse it. Then the
  // page works without it, and only a reload forgets everything.
  private store() {
    const { name, guest, hold } = this.state
    try {
      const kept = JSON.stringify({ token: this.token, name, guest, hold })
      if (this.token) sessionStorage.setItem(STORED, kept)
      else sessionStorage.removeItem(STORED)
    } catch {
      // It stays in the memory of the page.
    }
  }

  private remember() {
    try {
      const kept = JSON.parse(sessionStorage.getItem(STORED) ?? 'null')
      if (typeof kept?.token !== 'string' || typeof kept.name !== 'string') return
      this.token = kept.token
      const hold: Hold | null = isHold(kept.hold) ? kept.hold : null
      const left = hold ? secondsTo(hold.ends) : 0
      this.show({ name: kept.name, guest: kept.guest === true, hold, left })
    } catch {
      return
    }
    void this.loadBookings()
    // "Confirm" was sent before the reload. The same key gives the same answer.
    if (this.state.hold?.asked) void this.confirm()
  }
}

type Rules = { until?: number; alsoAfterErrors?: boolean; quiet?: boolean }

// After a 429 or a mistake of the service nobody knows how the action ended.
const isClear = (answer: Answer<unknown>) =>
  answer.kind === 'good' ||
  (answer.kind === 'error' && answer.status !== 429 && answer.status < 500)

// Another page of the same address can write into sessionStorage. A broken hold would break the
// page again after every reload.
const isHold = (kept: Partial<Hold> | null | undefined) =>
  typeof kept?.id === 'string' &&
  typeof kept.key === 'string' &&
  typeof kept.ends === 'number' &&
  typeof kept.place?.row === 'string' &&
  !Number.isNaN(Date.parse(kept.place.starts_at))

const isLoginEnded = (answer: Answer<unknown>) =>
  answer.kind === 'error' && answer.code === 'not_logged_in'

const inWords = (answer: Refusal) => OUR_WORDS[answer.code] ?? answer.sentence

const secondsTo = (moment: number) => Math.max(0, Math.ceil((moment - Date.now()) / SECOND))

export const noAnswerYet = (busy: Buying['busy']) =>
  `${isOffline() ? 'This device is offline.' : 'No answer yet.'} The page asks again by itself.` +
  (busy === 'confirming' ? ' Nothing can be booked twice.' : '')

// 103 is "1 minute 43 seconds"
function inFull(seconds: number) {
  const count = (n: number, word: string) => (n === 0 ? '' : `${n} ${word}${n === 1 ? '' : 's'}`)
  return [count(Math.floor(seconds / 60), 'minute'), count(seconds % 60, 'second')].join(' ').trim()
}

// 32 letters and digits, so each byte chooses all of them equally often. No l and no o, because
// they look like 1 and 0.
const ALPHABET = 'abcdefghijkmnpqrstuvwxyz23456789'
const letters = (count: number) =>
  Array.from(crypto.getRandomValues(new Uint8Array(count)), (byte) => ALPHABET[byte % 32]).join('')
