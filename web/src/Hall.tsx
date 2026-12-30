import { useRef, useState, type KeyboardEvent } from 'react'
import type { Seat } from './service'

const AISLE = 10 // after this seat
const HALVES = [
  { name: 'Seats 1 to 10', first: 1 },
  { name: 'Seats 11 to 20', first: AISLE + 1 },
]

// What a screen reader says. No seat can be "yours" before the next step (6.4).
const label = (seat: Seat) => `Row ${seat.row}, seat ${seat.number}, ${seat.state}`

// One Tab reaches the map. Inside it the arrow keys move, and Home and End go to the ends of a row.
export function Hall({ seats }: { seats: Seat[] }) {
  const rows = [...new Set(seats.map((seat) => seat.row))]
  const last = seats.length / rows.length
  const [here, setHere] = useState({ row: 0, number: 1 })
  const map = useRef<HTMLDivElement>(null)

  function move(event: KeyboardEvent) {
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
    if (!next || event.altKey || event.ctrlKey || event.metaKey) return
    event.preventDefault() // the page must not scroll
    map.current?.querySelector<HTMLElement>(`[data-seat="${next.row}-${next.number}"]`)?.focus()
  }

  return (
    <div
      className="hall"
      role="grid"
      tabIndex={-1}
      aria-label="The seats. The arrow keys move from seat to seat."
      aria-rowcount={rows.length}
      aria-colcount={last}
      ref={map}
      onKeyDown={move}
    >
      {HALVES.map(({ name, first }) => (
        <div key={name} role="rowgroup" className="half">
          <p className="half-name" aria-hidden="true">
            {name}
          </p>
          <div className="row numbers" aria-hidden="true">
            <span />
            {Array.from({ length: AISLE }, (_, n) => (
              <span key={n}>{first + n}</span>
            ))}
          </div>
          {rows.map((letter, row) => (
            <div key={letter} role="row" aria-rowindex={row + 1} className="row">
              <span className="letter" aria-hidden="true">
                {letter}
              </span>
              {seats
                .filter((seat) => seat.row === letter && Math.ceil(seat.number / AISLE) === Math.ceil(first / AISLE))
                .map((seat) => (
                  <span
                    key={seat.id}
                    role="gridcell"
                    className={`seat ${seat.state}`}
                    data-seat={`${row}-${seat.number}`}
                    aria-colindex={seat.number}
                    aria-label={label(seat)}
                    tabIndex={row === here.row && seat.number === here.number ? 0 : -1}
                    onFocus={() => setHere({ row, number: seat.number })}
                  />
                ))}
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
      {['Free', 'Held', 'Booked', 'Yours'].map((word) => (
        <li key={word}>
          <span className={`seat ${word.toLowerCase()}`} aria-hidden="true" />
          {word}
        </li>
      ))}
    </ul>
  )
}
