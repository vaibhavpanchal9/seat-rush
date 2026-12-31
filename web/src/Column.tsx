import { useEffect, useRef, type FormEvent, type ReactNode } from 'react'
import { NAME_RULE, noAnswerYet, PASSWORD_RULE, seatName } from './buyer'
import type { Buyer, Buying, Place, Ticket } from './buyer'
import { longDay, time } from './time'

type Props = { buyer: Buyer; state: Buying }

const when = (place: Place) => `${longDay(place.starts_at)}, ${time(place.starts_at)}`
const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

// The column on the right. On a narrow screen it stands below the map, and "now" stays at the
// bottom of the screen as long as there is a seat or something to say.
export function Column({ buyer, state }: Props) {
  const { hold, wanted, form, name, ticket, news, said, busy, slow } = state
  const asks = wanted !== null && name === null
  const view = hold ? 'hold' : wanted && !asks ? 'asking' : form ? 'form' : asks ? 'who' : 'other'
  const stays = view === 'hold' || view === 'asking' || view === 'who' || (view === 'other' && news)
  const heading = useFocus(view, ticket)

  return (
    <div className="column">
      <section className={stays ? 'now stays' : 'now'} aria-labelledby="your-seat">
        <h2 id="your-seat" ref={heading} tabIndex={-1}>
          {ticket ? 'Your ticket' : 'Your seat'}
        </h2>
        {news && <p className="news">{news}</p>}
        {view === 'hold' && hold && <Held buyer={buyer} state={state} />}
        {view === 'asking' && wanted && (
          <>
            <Seat place={wanted} />
            <p>Asking the service.</p>
          </>
        )}
        {view === 'who' && wanted && (
          <>
            <Seat place={wanted} />
            <WhoIsBuying buyer={buyer} busy={busy !== null} />
          </>
        )}
        {view === 'form' && <Form key={form} buyer={buyer} state={state} />}
        {view === 'other' && ticket && <TicketOf ticket={ticket} />}
        {view === 'other' && !ticket && (
          // \u00a0 keeps the last two words together, so that none stands alone on a line.
          <p className="how">{'Choose a free seat. It is held for you for two\u00a0minutes.'}</p>
        )}
        {slow && busy && <p>{noAnswerYet(busy)}</p>}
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
function useFocus(view: string, ticket: Ticket | null) {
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

function Seat({ place }: { place: Place }) {
  return (
    <p className="which">
      <b className="place">{seatName(place)}</b> <span>{when(place)}</span>
    </p>
  )
}

function Held({ buyer, state }: Props) {
  const { hold, left, busy, wanted } = state
  if (!hold) return null
  const unclear = hold.asked && !busy
  return (
    <>
      <Seat place={hold.place} />
      {!hold.asked && (
        <p>
          Held for <b className="time">{clock(left)}</b>.
          <span className="after"> After that it is free again.</span>
        </p>
      )}
      {busy === 'confirming' && <p>Booking the seat.</p>}
      {busy === 'holding' && wanted && <p>Asking for {seatName(wanted)}.</p>}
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

function WhoIsBuying({ buyer, busy }: { buyer: Buyer; busy: boolean }) {
  return (
    <>
      <p>Who is buying? {GUEST}</p>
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

function Form({ buyer, state }: Props) {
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
      {wanted && <Seat place={wanted} />}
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

function TicketOf({ ticket }: { ticket: Ticket }) {
  return (
    <div className="ticket">
      <p>{ticket.title}</p>
      <p className="place">{seatName(ticket)}</p>
      <dl>
        <dt>Evening</dt>
        <dd>{longDay(ticket.starts_at)}</dd>
        <dt>Time</dt>
        <dd>{time(ticket.starts_at)} in India</dd>
        <dt>Row</dt>
        <dd>{ticket.row}</dd>
        <dt>Seat</dt>
        <dd>{ticket.number}</dd>
        <dt>Booking</dt>
        <dd>{ticket.booking_id}</dd>
      </dl>
    </div>
  )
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
          {bookings.map((one) => (
            <li key={one.booking_id}>
              <b>{seatName(one)}</b> {when(one)}. Booking {one.booking_id}
            </li>
          ))}
        </ul>
      )}
      {more && <p>There are older ones that are not in this list.</p>}
    </section>
  )
}

function Account({ buyer, state }: Props) {
  const { name, guest, busy, wanted } = state
  if (name === null) {
    if (wanted) return null // the question is on the screen already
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
