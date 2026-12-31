// Who is buying, the chosen seats, the order and its countdown, and the bookings. Entries 56 to 58
// and 85 of docs/decisions.md.
//
// A click only chooses a seat. Up to six of them become one order: all are held together, or none,
// and one "Confirm" books them all.
//
// There is never more than one action at a time. While one is running, "busy" says which one, and
// every other click is ignored. The service decides everything. The page only asks and shows.

import { ask, isOffline, silence, UNKNOWN } from './service'
import type { Answer, Request, Seat } from './service'

const SECOND = 1000
const MINUTE = 60 * SECOND
const ASK_AGAIN = 5 * SECOND
const SLOW = 3 * SECOND // after this the page says that there is no answer yet
const LONGEST_REQUEST = 10 * SECOND
const KEEP_ASKING = 2 * MINUTE
const LAST_CALL = 30 // seconds. A screen reader hears the time then
const STORED = 'seat-rush' // the name in sessionStorage
export const MOST_SEATS = 6 // in one order. The service has the same number

export type Place = {
  seat_id: number
  show_id: number
  title: string
  starts_at: string
  row: string
  number: number
}
export type Ticket = Place & { booking_id: number; order_id: string | null }
// The page makes the number of an order. So the same request twice is one order.
export type Order = { id: string; buyer: string; places: Place[] }
export type Hold = Order & {
  ends: number // by the clock of this computer, see holdThem()
  key: string // the Idempotency-Key: one for each order
  asked: boolean // "Confirm" was sent, and there is no clear answer yet
}
export type Wrong = { name?: string; password?: string }

export type Buying = {
  name: string | null // null: nobody is logged in
  guest: boolean
  form: 'log in' | 'sign up' | null
  wanted: Place[] // the seats that were clicked and are not held yet, the newest last
  unclear: Order | null // it was asked for, and there is no clear answer. Its seats may be held
  hold: Hold | null
  left: number // seconds
  busy: 'entering' | 'holding' | 'confirming' | 'letting go' | 'leaving' | null
  slow: boolean
  ticket: Ticket[] | null // the bookings that were made just now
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
  wanted: [],
  unclear: null,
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
  // An answer before this one got lost, and the two minutes of the order are over by now.
  order_ended: 'That took too long, so nothing is held. Please try again.',
  key_used: `${UNKNOWN} Please try again.`,
  wrong_key: `${UNKNOWN} Please try again.`,
}
export const NAME_RULE = '3 to 20 letters from a to z, digits, - or _.'
export const PASSWORD_RULE = '8 to 128 characters.'

type Named = { row: string; number: number }
// \u00a0 is a space at which no line ends, so a row never stands without its number.
export const seatName = (place: Named) => `${place.row}\u00a0${place.number}`

// "B 12", "B 12 and B 13", "B 12 to 14 and C 5"
export function seatNames(places: Named[]) {
  const runs: Named[][] = [] // seats side by side
  const sorted = places.toSorted((a, b) => a.row.localeCompare(b.row) || a.number - b.number)
  for (const one of sorted) {
    const last = runs.at(-1)?.at(-1)
    if (last?.row === one.row && last.number + 1 === one.number) runs.at(-1)!.push(one)
    else runs.push([one])
  }
  const names = runs.flatMap((run) =>
    run.length > 2 ? `${seatName(run[0]!)} to\u00a0${run.at(-1)!.number}` : run.map(seatName),
  )
  return inOneLine(names)
}

export const inOneLine = (words: (string | number)[]) =>
  words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`

const are = (places: Named[]) => `${seatNames(places)} ${places.length === 1 ? 'is' : 'are'}`

// For a sentence that stands right above the names of the seats. On a phone there is no room for
// six names twice.
const theyAre = (places: Named[]) => (places.length === 1 ? are(places) : 'the seats are')

const numbersOf = (places: Place[]) => places.map((one) => one.seat_id)

type Sent<T> = { answer: Answer<T>; at: number; tries: number }

export class Buyer {
  state: Buying = NOBODY

  private token = ''
  private listeners = new Set<() => void>()
  private stop = new AbortController()

  // Something happened to a seat, so the page needs a new map. ids, state: what the service has
  // just said about these seats.
  constructor(private mapNow: (ids?: number[], state?: Seat['state']) => void) {}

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

  // --- Choosing seats ----------------------------------------------------------------------------

  // One click on a seat. state: what the map says about it.
  choose(place: Place, state: Seat['state'], begun: boolean) {
    const { busy, hold, bookings, name, wanted, unclear } = this.state
    if (busy) return
    const seat = seatName(place)
    const isIn = (places?: Place[] | null) => places?.some((one) => one.seat_id === place.seat_id)
    this.show({ ticket: null, news: null })
    if (isIn(wanted)) {
      this.show({ wanted: wanted.filter((one) => one.seat_id !== place.seat_id) })
      this.say(`${seat} is no longer chosen.`)
    } else if (isIn(bookings)) {
      this.tell(`${seat} is yours. You have booked it.`)
    } else if (hold?.asked) {
      this.tell(`It is not clear yet if ${theyAre(hold.places)} booked. Please ask again first.`)
    } else if (isIn(hold?.places)) {
      this.tell(`You already hold ${seat}.`)
    } else if (hold) {
      const [these, them] = hold.places.length === 1 ? ['this seat', 'it'] : ['these seats', 'them']
      this.tell(`First confirm ${these}, or let ${them} go.`)
    } else if (begun) {
      this.tell('This evening has begun. Its seats are no longer for sale.')
    } else if (state === 'booked') {
      this.tell(`${seat} is booked. Please choose a free seat.`)
    } else if (state === 'held' && !isIn(unclear?.places)) {
      this.tell(`Somebody else holds ${seat}. It can be free again within two minutes.`)
    } else if (wanted.some((one) => one.show_id !== place.show_id)) {
      this.show({ wanted: [place] })
      const old = wanted.length === 1 ? are(wanted) : 'the other seats are'
      this.tell(`An order is for one evening, so ${old} no longer chosen.`)
    } else if (wanted.length === MOST_SEATS) {
      this.tell(`An order has at most ${MOST_SEATS} seats. A click on one removes it.`)
    } else {
      this.show({ wanted: [...wanted, place] })
      const [question, next] = name === null ? ['Who is buying? ', 'answers'] : ['', 'button']
      const first = `${question}The next Tab after the map reaches the ${next}.`
      const count = wanted.length + 1
      this.say(`${seat} is chosen. ${count === 1 ? first : `Now ${count} seats.`}`)
    }
  }

  // "Hold 3 seats", or somebody has just logged in. All chosen seats are held, or none.
  async holdThem() {
    const { wanted, unclear, hold, busy, name } = this.state
    if (wanted.length === 0 || hold || busy || name === null) return
    this.begin('holding', { news: null })
    const places = wanted.toSorted((a, b) => a.seat_id - b.seat_id)
    const seat_ids = numbersOf(places)
    // As long as there is no clear answer, the same seats keep the same number.
    const isSame = unclear !== null && numbersOf(unclear.places).join() === seat_ids.join()
    if (unclear && !isSame) {
      // The old order may hold some of these seats, so it must go first.
      const answer = await this.giveBack(unclear, { alsoAfterErrors: true })
      if (this.gone) return
      const neverArrived = isCode(answer, 'no_such_order')
      if (answer.kind !== 'good' && !neverArrived) return this.notHeld(answer)
    }
    const order = isSame ? unclear : { id: crypto.randomUUID(), buyer: name, places }
    this.show({ unclear: order })
    const request = { method: 'PUT', body: { seat_ids } } as const
    const { answer, at } = await this.send<{ seconds_left: number }>(`/orders/${order.id}`, request)
    if (this.gone) return
    if (answer.kind !== 'good') return this.notHeld(answer)
    // The countdown begins with the moment when the request was sent. So it never ends too late,
    // and a wrong clock of the visitor does not matter.
    const ends = at + answer.data.seconds_left * SECOND
    const left = secondsTo(ends)
    const held: Hold = { ...order, ends, key: crypto.randomUUID(), asked: false }
    this.end({ wanted: [], unclear: null, hold: held, left })
    this.say(`${are(places)} held for you for ${inFull(left)}.`)
    this.mapNow()
  }

  private notHeld(answer: Failure) {
    if (isLoginEnded(answer)) return this.loginHasEnded()
    if (answer.kind === 'error' && answer.code === 'seats_taken') {
      return this.someAreTaken(answer.taken)
    }
    if (!isClear(answer)) this.end({}) // they may be held, so the next try needs the same number
    else if (isCode(answer, 'order_ended')) this.end({ unclear: null })
    else this.end({ wanted: [], unclear: null })
    this.tell(inWords(answer))
  }

  // Nothing is held. The others stay chosen, and the buyer decides if they are enough.
  private someAreTaken(numbers: number[]) {
    const { wanted } = this.state
    const taken = wanted.filter((one) => numbers.includes(one.seat_id))
    const rest = wanted.filter((one) => !numbers.includes(one.seat_id))
    this.end({ wanted: rest, unclear: null })
    const others = rest.length === 1 ? are(rest) : 'The others are'
    const yet = rest.length === 0 ? '' : ` ${others} not held yet.`
    this.tell(`Somebody was faster: ${are(taken)} taken.${yet}`)
    this.mapNow(numbers, 'held')
  }

  // Lets the seats of an order go. If the service says yes, they look free at once.
  private async giveBack({ id, places }: Order, rules: Rules) {
    const { answer } = await this.send(`/orders/${id}`, { method: 'DELETE' }, rules)
    if (answer.kind === 'good' && !this.gone) this.mapNow(numbersOf(places), 'free')
    return answer
  }

  // --- The order ---------------------------------------------------------------------------------

  private beat = () => {
    const { hold, busy, left: before } = this.state
    if (!hold) return
    const left = secondsTo(hold.ends)
    if (left !== before) this.show({ left })
    if (left > 0) {
      if (before > LAST_CALL && left <= LAST_CALL && !hold.asked) {
        this.say(`${are(hold.places)} held for ${inFull(left)} more.`)
      }
      return
    }
    // While an answer is missing, the hold may have become a booking.
    if (hold.asked || busy === 'letting go' || busy === 'leaving') return
    this.isOver(hold)
  }

  private isOver(hold: Hold) {
    this.show({ hold: null })
    this.tell(`Your two minutes are over. ${are(hold.places)} free again.`)
    this.mapNow()
  }

  async confirm() {
    const { hold, busy } = this.state
    if (!hold || busy) return
    this.begin('confirming', { hold: { ...hold, asked: true }, news: null })
    // The same key for every try, so nothing can be booked twice.
    const request = { method: 'POST', key: hold.key } as const
    type Booked = { bookings: { booking_id: number; seat_id: number }[] }
    const path = `/orders/${hold.id}/confirm`
    const { answer, tries } = await this.send<Booked>(path, request, { alsoAfterErrors: true })
    if (this.gone) return
    if (answer.kind === 'good') {
      const numbers = new Map(answer.data.bookings.map((one) => [one.seat_id, one.booking_id]))
      const booked = (one: Place) => ({
        ...one,
        order_id: hold.id,
        booking_id: numbers.get(one.seat_id)!,
      })
      return this.isBooked(hold.places.map(booked))
    }
    if (answer.kind === 'silent' || !isClear(answer) || answer.code === 'already_paid') {
      return this.lookForBooking(hold)
    }
    switch (answer.code) {
      case 'not_logged_in':
        // If a try before had no answer, only the bookings can say how it ended.
        return this.loginHasEnded(tries > 1)
      case 'order_ended':
      case 'no_such_order':
        this.end({})
        return this.isOver(hold)
      case 'payment_refused':
        // This key now always says "refused". A new try is a new payment, so it needs a new key.
        this.end({ hold: { ...hold, key: crypto.randomUUID(), asked: false } })
        return this.tell('The payment was refused. Please try again.')
      default:
        this.end({ hold: { ...hold, asked: false } })
        return this.tell(inWords(answer))
    }
  }

  // There was no clear answer to "Confirm". The list of the bookings knows it.
  private async lookForBooking(hold: Hold) {
    const { answer } = await this.askForBookings({ until: Date.now() + 20 * SECOND })
    if (this.gone) return
    if (answer.kind !== 'good') {
      if (isLoginEnded(answer)) return this.loginHasEnded(true)
      this.end({})
      return this.tell(`${silence()} It is not clear yet if ${theyAre(hold.places)} booked.`)
    }
    // An order is booked completely or not at all. The list has the newest booking first. A ticket
    // has its seats in their order.
    const found = answer.data.bookings
      .filter((one) => one.order_id === hold.id)
      .toSorted((a, b) => a.seat_id - b.seat_id)
    if (found.length > 0) return this.isBooked(found)
    if (secondsTo(hold.ends) > 0) {
      this.end({ hold: { ...hold, asked: false } })
      return this.tell('Nothing is booked yet. Please confirm again.')
    }
    this.end({ hold: null })
    this.tell(`Your two minutes are over, and ${are(hold.places)} not booked.`)
    this.mapNow()
  }

  private isBooked(ticket: Ticket[]) {
    const { bookings } = this.state
    const numbers = ticket.map((one) => one.booking_id)
    const others = bookings?.filter((one) => !numbers.includes(one.booking_id))
    this.end({ hold: null, ticket, news: null, bookings: others ? [...ticket, ...others] : null })
    if (!others) void this.loadBookings()
    const [number, yours] =
      numbers.length === 1 ? ['number', 'your booking is'] : ['numbers', 'your bookings are']
    this.say(`${are(ticket)} booked. The ${number} of ${yours} ${inOneLine(numbers)}.`)
    this.mapNow()
  }

  async letGo() {
    const { hold, busy } = this.state
    if (!hold || busy || hold.asked) return
    this.begin('letting go', { news: null })
    const answer = await this.giveBack(hold, { until: hold.ends, alsoAfterErrors: true })
    if (this.gone) return
    const one = hold.places.length === 1
    if (answer.kind === 'good') {
      this.end({ hold: null })
      const they = one ? 'It is' : 'They are'
      return this.tell(`You let ${seatNames(hold.places)} go. ${they} free again.`)
    }
    if (isLoginEnded(answer)) {
      // Nobody wants these seats any more, but they are still held.
      this.show({ hold: null, unclear: hold })
      return this.loginHasEnded()
    }
    if (isCode(answer, 'booking_is_final')) return this.lookForBooking(hold)
    // The time stands below this sentence. A longer one does not fit into the bar of a phone.
    this.end({})
    this.tell(`No answer. After this time ${one ? 'it is' : 'they are'} free.`)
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
    const { wanted, unclear } = this.state
    // An order belongs to its buyer. If somebody else has logged in, its number is of no use.
    const mine = unclear?.buyer === name ? unclear : null
    this.end({ name, guest, unclear: mine, form: null, wrong: {}, bookings: isNew ? [] : null })
    if (!isNew) void this.loadBookings()
    if (wanted.length > 0) void this.holdThem()
    else this.say(`You are logged in as ${name}.`)
  }

  private notEntered(answer: Failure) {
    const wrong: Wrong = {}
    if (answer.kind === 'error' && this.state.form) {
      if (answer.code === 'name_taken') wrong.name = answer.sentence
      if (answer.code === 'wrong_login') wrong.password = answer.sentence
      if (answer.fields.includes('name')) wrong.name = `A name has ${NAME_RULE}`
      if (answer.fields.includes('password')) wrong.password = 'Please take another password.'
    }
    this.end({ wrong })
    if (wrong.name || wrong.password) return // it stands at its field
    this.tell(inWords(answer))
  }

  // The seats stay chosen, and their order keeps its number. So the same buyer gets the same seats
  // back after a new login. But nobody can log in as a guest again. And if "Confirm" may have
  // worked (maybeBooked), only the bookings know it.
  private loginHasEnded(maybeBooked = false) {
    const { hold, guest, wanted, unclear } = this.state
    if (maybeBooked || (hold && guest)) this.forget({})
    else this.forget({ wanted: hold?.places ?? wanted, unclear: hold ?? unclear })
    const look = maybeBooked ? ' Log in again and look at your bookings.' : ''
    this.tell(`Your login has ended.${look}`)
  }

  async logOut() {
    const { hold, unclear, busy } = this.state
    if (busy) return
    this.begin('leaving', { news: null })
    const living = hold && !hold.asked && secondsTo(hold.ends) > 0 ? hold : null
    const order = living ?? unclear
    // Only one try. Who wants to leave should not wait for minutes.
    const answer = order && (await this.giveBack(order, { until: 0 }))
    if (this.gone) return
    const soon = answer?.kind === 'good' ? '' : ' within two minutes'
    this.forget({})
    this.tell(`You are logged out.${living ? ` ${are(living.places)} free again${soon}.` : ''}`)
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
    const { busy, hold } = this.state
    if (isLoginEnded(answer) && !busy) this.loginHasEnded(hold?.asked)
    else if (answer.kind !== 'good') this.show({ noBookings: this.state.bookings === null })
  }

  private async askForBookings(rules: Rules) {
    const token = this.token
    const sent = await this.send<{ bookings: Ticket[]; more: boolean }>('/me/bookings', {}, rules)
    if (sent.answer.kind === 'good' && !this.gone && this.token === token) {
      const { bookings, more } = sent.answer.data
      // One that was booked while this answer was on its way is not in it.
      const { ticket } = this.state
      const newer = (ticket ?? []).filter(
        (mine) => !bookings.some((one) => one.booking_id === mine.booking_id),
      )
      this.show({ bookings: [...newer, ...bookings], more, noBookings: false })
    }
    return sent
  }

  // --- Asking ------------------------------------------------------------------------------------

  // Asks again every five seconds while there is no answer. alsoAfterErrors: also after an error
  // that does not say how it ended. After a try without an answer such an error is never the end.
  // The same order again counts again for the limit, so a 429 can hide that its seats are held.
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
      const goOn = alsoAfterErrors || tries > 1
      const unclear = answer.kind === 'silent' || (goOn && !isClear(answer))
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
    if ('hold' in change || 'unclear' in change || 'name' in change) this.store()
    for (const listener of this.listeners) listener()
  }

  // sessionStorage lasts as long as this tab, also over a reload. A browser can refuse it. Then the
  // page works without it, and only a reload forgets everything.
  private store() {
    const { name, guest, hold, unclear } = this.state
    try {
      const kept = JSON.stringify({ token: this.token, name, guest, hold, unclear })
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
      // An order without an answer: its seats are chosen again, and the next try has its number.
      const unclear: Order | null = isOrder(kept.unclear) ? kept.unclear : null
      const wanted = unclear?.places ?? []
      this.show({ name: kept.name, guest: kept.guest === true, hold, left, unclear, wanted })
    } catch {
      return
    }
    void this.loadBookings()
    // "Confirm" was sent before the reload. The same key gives the same answer.
    if (this.state.hold?.asked) void this.confirm()
  }
}

type Rules = { until?: number; alsoAfterErrors?: boolean; quiet?: boolean }
type Failure = Exclude<Answer<unknown>, { kind: 'good' }>

// After a 429 or a mistake of the service nobody knows how the action ended.
const isClear = (answer: Answer<unknown>) =>
  answer.kind === 'good' ||
  (answer.kind === 'error' && answer.status !== 429 && answer.status < 500)

const isCode = (answer: Answer<unknown>, code: string) =>
  answer.kind === 'error' && answer.code === code

const isLoginEnded = (answer: Answer<unknown>) => isCode(answer, 'not_logged_in')

// Another page of the same address can write into sessionStorage. A broken order would break the
// page again after every reload.
const isOrder = (kept: Partial<Order> | null | undefined) =>
  typeof kept?.id === 'string' &&
  Array.isArray(kept.places) &&
  kept.places.length > 0 &&
  kept.places.every(
    (one) => typeof one?.row === 'string' && !Number.isNaN(Date.parse(one.starts_at)),
  )
const isHold = (kept: Partial<Hold> | null | undefined) =>
  isOrder(kept) && typeof kept?.key === 'string' && typeof kept.ends === 'number'

const inWords = (answer: Failure) =>
  answer.kind === 'silent'
    ? `${silence()} Please try again.`
    : (OUR_WORDS[answer.code] ?? answer.sentence)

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
