import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import type { Place } from './buyer'
import type { Seat } from './service'

const AISLE = 10 // after this seat
const HALVES = [
  { name: 'Seats 1 to 10', first: 1 },
  { name: 'Seats 11 to 20', first: AISLE + 1 },
]

// The seats of this buyer. The map of the service does not say whose a seat is.
export type Own = Map<number, 'held' | 'booked'>
// wanted: the seats that were clicked and are not held yet, the newest last.
type Props = { seats: Seat[]; own: Own; wanted: Place[]; choose: (seat: Seat) => void }

// One Tab reaches the map. Inside it the arrow keys move, and Home and End go to the ends of a row.
export function Hall({ seats, own, wanted, choose }: Props) {
  const rows = [...new Set(seats.map((seat) => seat.row))]
  const last = seats.length / rows.length
  const [here, setHere] = useState({ row: 0, number: 1 })
  const map = useRef<HTMLDivElement>(null)

  // If somebody else was faster, the map shows that, and no longer the choice.
  const isChosen = (seat: Seat) =>
    seat.state === 'free' && wanted.some((one) => one.seat_id === seat.id)
  const look = (seat: Seat) => (own.has(seat.id) ? 'yours' : isChosen(seat) ? 'chosen' : seat.state)

  // On a phone the bar at the bottom comes up after a click. A seat that was just chosen moves
  // above it. If a seat is removed again, nothing moves.
  const before = useRef(wanted)
  useEffect(() => {
    const newest = wanted.at(-1)
    const isNew = newest && !before.current.includes(newest)
    before.current = wanted
    if (!isNew) return
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const seat = map.current?.querySelector(`[data-id="${newest.seat_id}"]`)
    seat?.scrollIntoView({ block: 'nearest', behavior: calm ? 'instant' : 'smooth' })
  }, [wanted])

  // What a screen reader says.
  const label = (seat: Seat) => {
    const mine = own.get(seat.id)
    const state = mine ? `yours, ${mine}` : isChosen(seat) ? 'chosen, not held yet' : seat.state
    return `Row ${seat.row}, seat ${seat.number}, ${state}`
  }

  function press(event: KeyboardEvent) {
    const { row, number } = here
    const steps: Record<string, { row: number; number: number }> = {
      ArrowLeft: { row, number: number - 1 },
      ArrowRight: { row, number: number + 1 },
      ArrowUp: { row: row - 1, number },
      ArrowDown: { row: row + 1, number },
      Home: { row, number: 1 },
      End: { row, number: last },
    }
    const next = steps[event.key]
    if (event.altKey || event.ctrlKey || event.metaKey) return
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      const seat = seats.find((one) => one.row === rows[row] && one.number === number)
      if (seat && !event.repeat) choose(seat)
    }
    if (!next) return
    event.preventDefault() // the page must not scroll
    map.current?.querySelector<HTMLElement>(`[data-seat="${next.row}-${next.number}"]`)?.focus()
  }

  function click(event: MouseEvent) {
    const id = Number((event.target as HTMLElement).dataset['id'])
    const seat = seats.find((one) => one.id === id)
    if (seat) choose(seat)
  }

  return (
    <div
      className="hall"
      role="grid"
      tabIndex={-1}
      aria-label="The seats. The arrow keys move between them. Enter chooses one, or removes it."
      aria-rowcount={rows.length}
      aria-colcount={last}
      ref={map}
      onKeyDown={press}
      onClick={click}
    >
      {HALVES.map(({ name, first }) => (
        <div key={name} role="rowgroup" className="half">
          <p className="half-name" aria-hidden="true">
            {name}
          </p>
          <div className="row numbers" aria-hidden="true">
            <span className="left" />
            {Array.from({ length: AISLE }, (_, n) => (
              <span key={n}>{first + n}</span>
            ))}
            <span className="right" />
          </div>
          {rows.map((letter, row) => (
            <div key={letter} role="row" aria-rowindex={row + 1} className="row">
              <span className="letter left" aria-hidden="true">
                {letter}
              </span>
              {seats
                .filter((seat) => seat.row === letter && seat.number >= first)
                .slice(0, AISLE)
                .map((seat) => (
                  <span
                    key={seat.id}
                    role="gridcell"
                    className={`seat ${look(seat)}`}
                    data-id={seat.id}
                    data-seat={`${row}-${seat.number}`}
                    aria-colindex={seat.number}
                    aria-label={label(seat)}
                    tabIndex={row === here.row && seat.number === here.number ? 0 : -1}
                    onFocus={() => setHere({ row, number: seat.number })}
                  />
                ))}
              <span className="letter right" aria-hidden="true">
                {letter}
              </span>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

export function Legend() {
  return (
    <ul className="legend">
      {['Free', 'Held', 'Booked', 'Chosen', 'Yours'].map((word) => (
        <li key={word}>
          <span className={`seat ${word.toLowerCase()}`} aria-hidden="true" />
          {word}
        </li>
      ))}
    </ul>
  )
}
