import { useSyncExternalStore, type ReactNode } from 'react'
import type { Board, State } from './board'
import { MOST_SEATS, type Buyer } from './buyer'
import { Column } from './Column'
import { Crowd } from './Crowd'
import { Evenings } from './Evenings'
import { Hall, Legend, type Own } from './Hall'
import { REPOSITORY } from './links'
import type { Rush } from './rush'
import { Safe } from './Safe'
import type { Seat } from './service'
import { longDay, time } from './time'

type Props = { board: Board; buyer: Buyer; rush: Rush }

// The whole page, with the net below it.
export function Page({ again, ...props }: Props & { again: () => void }) {
  return (
    <Safe again={again}>
      <App {...props} />
    </Safe>
  )
}

function App({ board, buyer, rush }: Props) {
  const state = useSyncExternalStore(board.subscribe, board.read)
  const buying = useSyncExternalStore(buyer.subscribe, buyer.read)
  const { evenings, chosen, begun, seats } = state
  // The own seats are marked at once, without waiting for the next map.
  const own: Own = new Map(buying.bookings?.map((one) => [one.seat_id, 'booked']))
  for (const one of buying.ticket ?? []) own.set(one.seat_id, 'booked')
  for (const one of buying.hold?.places ?? []) own.set(one.seat_id, 'held')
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
        <p>A ticket service that sells each seat only once. A demo: no real show, no money.</p>
      </header>
      <main>
        <div className="message" role="status">
          <Message state={state} goOn={() => board.goOn()} />
        </div>
        <Crowd rush={rush} asleep={!state.everAnswered && isSilent(state)} />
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
            <div className="title">
              <h2>
                {evening
                  ? `${longDay(evening.starts_at)}, ${time(evening.starts_at)} in India`
                  : 'The hall'}
              </h2>
              {evening && free !== 0 && !begun.includes(evening.id) && (
                // While seats are held, no other one can be chosen. The map must not move for that.
                <p className={buying.hold ? 'gone' : undefined}>Choose up to {MOST_SEATS} seats.</p>
              )}
            </div>
            {begun.includes(chosen ?? 0) && (
              <p>This evening has begun. Please choose another one.</p>
            )}
            {seats && free === 0 && !begun.includes(chosen ?? 0) && (
              <p className="full">{fullInWords(seats, own)}</p>
            )}
            <p className="stage">Stage</p>
            {seats && (
              <Hall
                key={chosen}
                seats={seats}
                own={own}
                wanted={buying.wanted}
                choose={choose}
              />
            )}
            {!seats && state.service !== 'lost' && <p className="wait">The seats are coming.</p>}
            <Legend />
          </section>
          <Column buyer={buyer} state={buying} shown={evening?.id} />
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

const isSilent = ({ service }: State) =>
  service === 'waking' || service === 'offline' || service === 'lost'

// No seat of this evening is free. A seat that somebody else holds can come back.
const fullInWords = (seats: Seat[], own: Own) =>
  seats.some((seat) => seat.state === 'held' && !own.has(seat.id))
    ? 'No seat is free right now. But some are only held, and one of them can come back within two minutes.'
    : 'No seat of this evening is free any more. Please choose another evening.'

function Message({ state, goOn }: { state: State; goOn: () => void }): ReactNode {
  switch (state.service) {
    case 'waking':
      return <p>The service is waking up. This takes about a minute.</p>
    case 'offline':
      return <p>This device is offline. The page goes on by itself when the connection is back.</p>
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
