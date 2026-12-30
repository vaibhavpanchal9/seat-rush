import type { Evening } from './service'
import { longDay, shortDay, time } from './time'

type Props = {
  evenings: Evening[]
  chosen: number | null
  begun: number[]
  choose: (id: number) => void
}

// They look like buttons and are radio buttons. So one Tab reaches them, the arrow keys choose, and
// one more Tab reaches the map, all by the browser itself.
export function Evenings({ evenings, chosen, begun, choose }: Props) {
  return (
    <fieldset className="evenings">
      <legend className="unseen">Choose an evening</legend>
      {evenings.map((one) => {
        const over = begun.includes(one.id)
        const free = one.free_seats === 0 ? 'none free' : `${one.free_seats} free`
        const words = over ? 'has begun' : free
        return (
          <label key={one.id} className="evening">
            <input
              type="radio"
              name="evening"
              className="unseen"
              checked={one.id === chosen}
              disabled={over}
              onChange={() => choose(one.id)}
              aria-label={`${longDay(one.starts_at)}, ${time(one.starts_at)}, ${words}`}
            />
            <span className="face">
              <b>{shortDay(one.starts_at)}</b>
              <span>{words}</span>
            </span>
          </label>
        )
      })}
    </fieldset>
  )
}
