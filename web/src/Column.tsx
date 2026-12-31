import { Fragment, useEffect, useRef, type FormEvent, type ReactNode } from 'react'
import { inOneLine, MOST_SEATS, NAME_RULE, noAnswerYet, PASSWORD_RULE } from './buyer'
import { seatName, seatNames, type Buyer, type Buying, type Place, type Ticket } from './buyer'
import { longDay, shortDay, time } from './time'

type Props = { buyer: Buyer; state: Buying }
// shown: the evening on the screen. It can be another one than the evening of the seats.
type PropsOfSeats = Props & { shown: number | undefined }

// \u00a0 is a space at which no line ends. It keeps "7:30 pm" together.
const when = (place: Place) =>
  `${longDay(place.starts_at)}, ${time(place.starts_at).replace(/\s/, '\u00a0')}`
const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

// What stands in "now". other: the ticket, or how it works.
function viewOf({ hold, busy, form, wanted, name }: Buying) {
  if (hold) return 'hold'
  if (busy === 'holding') return 'asking'
  if (form) return 'form'
  if (wanted.length === 0) return 'other'
  return name === null ? 'who' : 'chosen'
}

// The column on the right. On a narrow screen it stands below the map, and "now" stays at the
// bottom of the screen as long as there is a seat or something to say.
export function Column({ buyer, state, shown }: PropsOfSeats) {
  const { hold, wanted, form, name, ticket, news, said, busy } = state
  const view = viewOf(state)
  const stays = view !== 'form' && (view !== 'other' || news)
  const many = (hold?.places ?? wanted).length > 1
  const heading = useFocus(view, ticket)

  return (
    <div className="column">
      <section className={stays ? 'now stays' : 'now'} aria-labelledby="your-seat">
        <h2 id="your-seat" ref={heading} tabIndex={-1}>
          {ticket ? 'Your ticket' : many ? 'Your seats' : 'Your seat'}
        </h2>
        {news && <p className="news">{news}</p>}
        {view === 'hold' && hold && <Held buyer={buyer} state={state} shown={shown} />}
        {view === 'asking' && (
          <>
            <Seats places={wanted} shown={shown} /> <p>Asking the service.</p>{' '}
            <StillWaiting state={state} />
          </>
        )}
        {view === 'chosen' && (
          <>
            <Seats places={wanted} shown={shown} />
            <p className="more">{MORE}</p>
            <div className="buttons below">
              <Button busy={busy !== null} onClick={() => void buyer.holdThem()}>
                {many ? `Hold ${wanted.length} seats` : 'Hold this seat'}
              </Button>
            </div>
          </>
        )}
        {view === 'who' && (
          <>
            <Seats places={wanted} shown={shown} />
            <p className="more">{MORE}</p>
            <WhoIsBuying buyer={buyer} state={state} />
          </>
        )}
        {view === 'form' && <Form key={form} buyer={buyer} state={state} shown={shown} />}
        {view === 'other' && ticket && <TicketOf ticket={ticket} />}
        {view === 'other' && !ticket && (
          <p className="how">
            {`Choose up to ${MOST_SEATS} free seats, and hold them together for two\u00a0minutes.`}
          </p>
        )}
        {view === 'form' && <StillWaiting state={state} />}
      </section>
      <div className="rest">
        {name !== null && <Bookings buyer={buyer} state={state} />}
        {view !== 'form' && <Account buyer={buyer} state={state} />}
      </div>
      <p className="unseen" role="status">
        <span key={said.times}>{said.text}</span>
      </p>
    </div>
  )
}

// If the button with the focus is gone, the focus goes to the heading, and not to the top of the
// page. A new ticket is scrolled into view, because on a phone it stands below the map.
function useFocus(view: string, ticket: Ticket[] | null) {
  const heading = useRef<HTMLHeadingElement>(null)
  const wasHere = useRef(false)
  const before = useRef(view)
  useEffect(() => {
    const follow = (event: Event) => {
      const column = heading.current?.closest('.column')
      wasHere.current = column?.contains(event.target as Node) ?? false
    }
    document.addEventListener('focusin', follow)
    return () => document.removeEventListener('focusin', follow)
  }, [])
  useEffect(() => {
    const lost = document.activeElement === document.body || document.activeElement === null
    const changed = before.current !== view
    before.current = view
    if (changed && wasHere.current && lost) heading.current?.focus({ preventScroll: true })
  }, [view])
  useEffect(() => {
    if (ticket) heading.current?.parentElement?.scrollIntoView({ block: 'nearest' })
  }, [ticket])
  return heading
}

type ButtonProps = { busy: boolean; plain?: boolean; onClick?: () => void; children: ReactNode }

function Button(props: ButtonProps) {
  // Not "disabled", because then the button would lose the focus of the keyboard.
  const { busy, plain, onClick, children } = props
  return (
    <button
      type={onClick ? 'button' : 'submit'}
      className={plain ? 'plain' : undefined}
      aria-disabled={busy}
      onClick={onClick}
    >
      {children}
    </button>
  )
}

// Above the buttons, because in the bar of a phone they cover what stands below them.
function StillWaiting({ state: { slow, busy } }: { state: Buying }) {
  return slow && busy ? <p>{noAnswerYet(busy)}</p> : null
}

const MORE = 'A click on a chosen seat removes it.'

// They are all of one evening. In a small bar its date steps back, because it stands above the map.
// If the map shows another evening, the day stands there instead, as on its card: "Wed 13".
function Seats({ places, shown }: { places: Place[]; shown: number | undefined }) {
  const [first] = places
  if (!first) return null
  const elsewhere = first.show_id !== shown
  return (
    <p className={elsewhere ? 'which elsewhere' : 'which'}>
      <b className={places.length > 1 ? 'place several' : 'place'}>{seatNames(places)}</b>{' '}
      <span className="date">{when(first)}</span>
      {elsewhere && <span className="day">{shortDay(first.starts_at)}</span>}
    </p>
  )
}

function Held({ buyer, state, shown }: PropsOfSeats) {
  const { hold, left, busy, slow } = state
  if (!hold) return null
  const unclear = hold.asked && !busy
  const many = hold.places.length > 1
  return (
    <>
      <Seats places={hold.places} shown={shown} />{' '}
      {!hold.asked && (
        <p>
          Held for <b className="time">{clock(left)}</b>.
          <span className="after"> After that {many ? 'they are' : 'it is'} free again.</span>
        </p>
      )}{' '}
      {busy === 'confirming' && !slow && <p>Booking {many ? 'the seats' : 'the seat'}.</p>}
      <StillWaiting state={state} />
      <div className="buttons below">
        <Button busy={busy !== null} onClick={() => void buyer.confirm()}>
          {unclear ? 'Ask again' : 'Confirm'}
        </Button>
        {!unclear && (
          <Button plain busy={busy !== null} onClick={() => void buyer.letGo()}>
            Let go
          </Button>
        )}
      </div>
    </>
  )
}

const GUEST = 'A guest sees the bookings only in this tab, and for one hour.'

function WhoIsBuying({ buyer, state }: Props) {
  const busy = state.busy !== null
  return (
    <>
      {!state.slow && <p className="who">Who is buying? {GUEST}</p>}
      <StillWaiting state={state} />
      <div className="buttons">
        <Button busy={busy} onClick={() => void buyer.asGuest()}>
          Go on as a guest
        </Button>
        <Button plain busy={busy} onClick={() => buyer.open('log in')}>
          Log in
        </Button>
        <Button plain busy={busy} onClick={() => buyer.open('sign up')}>
          Sign up
        </Button>
      </div>
    </>
  )
}

function Form({ buyer, state, shown }: PropsOfSeats) {
  const { form, wanted, wrong, busy } = state
  const isNew = form === 'sign up'
  const fields = useRef<HTMLFormElement>(null)

  // On a phone the form stands below the map.
  // The braces matter: in Chrome scrollIntoView gives back a promise, and an effect may only give
  // back a function (entry 59).
  useEffect(() => {
    fields.current?.scrollIntoView({ block: 'nearest' })
    fields.current?.querySelector('input')?.focus({ preventScroll: true })
  }, [])

  // After a mistake to the first field that is wrong. If the focus is there already, a screen
  // reader hears nothing new by itself. So the sentence is said.
  useEffect(() => {
    const sentence = wrong.name ?? wrong.password
    if (!sentence) return
    const field = fields.current?.querySelector('input[aria-invalid=true]') as HTMLInputElement
    if (field === document.activeElement) buyer.say(sentence)
    else field.focus()
  }, [wrong, buyer])

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const typed = new FormData(event.currentTarget)
    void buyer.enter(String(typed.get('name')), String(typed.get('password')))
  }

  return (
    <form ref={fields} onSubmit={send} noValidate>
      <Seats places={wanted} shown={shown} />
      <h3>{isNew ? 'Sign up' : 'Log in'}</h3>
      {isNew && <p>An account cannot be deleted, so a made-up name is best.</p>}
      <label htmlFor="name">Name</label>
      <input
        id="name"
        name="name"
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        aria-invalid={Boolean(wrong.name)}
        aria-describedby="name-rule name-wrong"
      />
      {isNew && <p id="name-rule">{NAME_RULE}</p>}
      {wrong.name && (
        <p id="name-wrong" className="wrong">
          {wrong.name}
        </p>
      )}
      <label htmlFor="password">Password</label>
      <input
        id="password"
        name="password"
        type="password"
        autoComplete={isNew ? 'new-password' : 'current-password'}
        aria-invalid={Boolean(wrong.password)}
        aria-describedby="password-rule password-wrong"
      />
      {isNew && (
        <p id="password-rule">{PASSWORD_RULE} Do not take one that you use somewhere else.</p>
      )}
      {wrong.password && (
        <p id="password-wrong" className="wrong">
          {wrong.password}
        </p>
      )}
      <div className="buttons">
        <Button busy={busy !== null}>{isNew ? 'Sign up' : 'Log in'}</Button>
        <Button plain busy={busy !== null} onClick={() => buyer.open(null)}>
          Back
        </Button>
      </div>
    </form>
  )
}

// One ticket for all seats of an order. Every seat has a booking of its own.
function TicketOf({ ticket }: { ticket: Ticket[] }) {
  const [first] = ticket
  if (!first) return null
  return (
    <div className="ticket">
      <p>{first.title}</p>
      <p className={ticket.length > 1 ? 'place several' : 'place'}>{seatNames(ticket)}</p>
      <dl>
        <dt>Evening</dt>
        <dd>{longDay(first.starts_at)}</dd>
        <dt>Time</dt>
        <dd>{time(first.starts_at)} in India</dd>
        {ticket.map((one) => (
          <Fragment key={one.booking_id}>
            <dt>Seat {seatName(one)}</dt>
            <dd>Booking {one.booking_id}</dd>
          </Fragment>
        ))}
      </dl>
    </div>
  )
}

// The seats of one order stand in one line. A seat that was booked alone has no order.
function inOrders(bookings: Ticket[]) {
  const orders = new Map<string, Ticket[]>()
  for (const one of bookings) {
    const key = one.order_id ?? `alone ${one.booking_id}`
    orders.set(key, [...(orders.get(key) ?? []), one])
  }
  return [...orders.values()]
}

function Bookings({ buyer, state }: Props) {
  const { bookings, more, noBookings } = state
  return (
    <section aria-labelledby="my-bookings">
      <h2 id="my-bookings">My bookings</h2>
      {noBookings && (
        <p>
          The service did not send them.{' '}
          <button type="button" className="plain" onClick={() => void buyer.loadBookings()}>
            Ask again
          </button>
        </p>
      )}
      {bookings?.length === 0 && <p>None yet.</p>}
      {bookings && bookings.length > 0 && (
        <ul>
          {inOrders(bookings).map((order) => {
            const numbers = order.map((one) => one.booking_id).toSorted((a, b) => a - b)
            const word = numbers.length === 1 ? 'Booking' : 'Bookings'
            return (
              <li key={numbers[0]}>
                <b>{seatNames(order)}</b> {when(order[0]!)}. {word} {inOneLine(numbers)}
              </li>
            )
          })}
        </ul>
      )}
      {more && <p>There are older ones that are not in this list.</p>}
    </section>
  )
}

function Account({ buyer, state }: Props) {
  const { name, guest, busy, wanted } = state
  if (name === null) {
    if (wanted.length > 0) return null // the question is on the screen already
    return (
      <div className="buttons">
        <Button plain busy={busy !== null} onClick={() => buyer.open('log in')}>
          Log in
        </Button>
        <Button plain busy={busy !== null} onClick={() => buyer.open('sign up')}>
          Sign up
        </Button>
      </div>
    )
  }
  return (
    <div className="account">
      <p>
        You are {name}. {guest && GUEST}
      </p>
      <Button plain busy={busy !== null} onClick={() => void buyer.logOut()}>
        Log out
      </Button>
    </div>
  )
}
