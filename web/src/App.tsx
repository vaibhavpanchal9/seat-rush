import { useSyncExternalStore, type ReactNode } from 'react'
import type { Board, State } from './board'
import type { Buyer } from './buyer'
import { Column } from './Column'
import { Evenings } from './Evenings'
import { Hall, Legend, type Own } from './Hall'
import { Safe } from './Safe'
import type { Seat } from './service'
import { longDay, time } from './time'

const REPOSITORY = 'https://github.com/vaibhavpanchal9/seat-rush'

type Props = { board: Board; buyer: Buyer }

// The whole page, with the net below it.
export function Page({ again, ...props }: Props & { again: () => void }) {
  return (
    <Safe again={again}>
      <App {...props} />
    </Safe>
  )
}

function App({ board, buyer }: Props) {
  const state = useSyncExternalStore(board.subscribe, board.read)
  const buying = useSyncExternalStore(buyer.subscribe, buyer.read)
  const { evenings, chosen, begun, seats } = state
  // The own seats are marked at once, without waiting for the next map.
  const own: Own = new Map(buying.bookings?.map((one) => [one.seat_id, 'booked']))
  if (buying.ticket) own.set(buying.ticket.seat_id, 'booked')
  if (buying.hold) own.set(buying.hold.place.seat_id, 'held')
  const free = seats?.filter((seat) => seat.state === 'free' && !own.has(seat.id)).length
  // The map is newer than the list, so the number of the chosen evening comes from the map.
  const shown = evenings?.map((one) =>
    one.id === chosen && free !== undefined ? { ...one, free_seats: free } : one,
  )
  const evening = shown?.find((one) => one.id === chosen)

  function choose({ id, row, number, state: now }: Seat) {
    if (!evening) return
    const { id: show_id, title, starts_at } = evening
    const place = { seat_id: id, show_id, title, starts_at, row, number }
    buyer.choose(place, now, begun.includes(show_id))
  }

  return (
    <>
      <header>
        <h1>The Evening Show</h1>
        <p>A demo: no real show, no money</p>
      </header>
      <main>
        <div className="message" role="status">
          <Message state={state} goOn={() => board.goOn()} />
        </div>
        {shown && (
          <Evenings
            evenings={shown}
            chosen={chosen}
            begun={begun}
            choose={(id) => board.choose(id)}
          />
        )}
        <div className="columns">
          <section className="field" aria-label="The hall">
            <h2>
              {evening
                ? `${longDay(evening.starts_at)}, ${time(evening.starts_at)} in India`
                : 'The hall'}
            </h2>
            {begun.includes(chosen ?? 0) && (
              <p>This evening has begun. Please choose another one.</p>
            )}
            <p className="stage">Stage</p>
            {seats && <Hall key={chosen} seats={seats} own={own} choose={choose} />}
            {!seats && state.service !== 'lost' && <p className="wait">The seats are coming.</p>}
            <Legend />
          </section>
          <Column buyer={buyer} state={buying} />
        </div>
      </main>
      <footer>
        <p>
          200 seats every evening, many buyers, and each seat is sold once.{' '}
          <a href={REPOSITORY}>See how it is built</a>
        </p>
      </footer>
    </>
  )
}

function Message({ state, goOn }: { state: State; goOn: () => void }): ReactNode {
  switch (state.service) {
    case 'waking':
      return <p>The service is waking up. This takes about a minute.</p>
    case 'lost':
      return (
        <p>
          Something is wrong. The service has not answered for three minutes. Please check your
          connection or come back later. <button onClick={goOn}>Try again</button>
        </p>
      )
    case 'resting':
      return (
        <p>
          Nobody touched this page for ten minutes, so the seats are no longer up to date.{' '}
          <button onClick={goOn}>Go on</button>
        </p>
      )
    case 'answers':
      if (state.error) return <p>{state.error}</p>
      if (state.evenings?.length === 0) return <p>No evening is on sale right now.</p>
      return null
  }
}
