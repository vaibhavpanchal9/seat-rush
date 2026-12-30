import { useSyncExternalStore } from 'react'
import { BUYERS, inMs, type OneBuyer, type Result, type Rush } from './rush'

const WORDS = { won: 'got the seat', lost: 'was told no', 'no answer': 'no answer in time' }

const oneInWords = ({ buyer, result, ms }: OneBuyer) =>
  `Buyer ${buyer}: ${WORDS[result]}${ms === null ? '' : `, ${inMs(ms)}`}`

// The section below the map: the button, one sentence with the numbers, and the picture.
export function Crowd({ rush }: { rush: Rush }) {
  const { running, number, result, news } = useSyncExternalStore(rush.subscribe, rush.read)
  return (
    <section className="rush" aria-labelledby="the-rush">
      <h2 id="the-rush">{BUYERS} buyers want the same seat at the same moment. One gets it.</h2>
      <button type="button" aria-disabled={running} onClick={() => void rush.begin()}>
        Start the rush
      </button>
      <p className="outcome" role="status">
        {news}
      </p>
      {result && <Picture key={number} result={result} />}
      <p className="honest">
        The buyers are pretended and start inside the service. So the way through the internet is
        not in these times.
      </p>
    </section>
  )
}

// One bar for each buyer. All begin together, and each one grows until its answer came. The colours
// are not the only difference: the winner is thicker, and who has no answer is only an outline.
function Picture({ result: { buyers } }: { result: Result }) {
  const last = Math.max(1, ...buyers.map((one) => one.ms ?? 0))
  const silent = buyers.some((one) => one.result === 'no answer')
  return (
    <div className="picture">
      <ul className="legend">
        <li>
          <span className="bar won" /> Got the seat
        </li>
        <li>
          <span className="bar lost" /> Told no
        </li>
        {silent && (
          <li>
            <span className="bar silent" /> No answer in time
          </li>
        )}
      </ul>
      <div className="bars" aria-hidden="true">
        {buyers.map((one) => (
          <div key={one.buyer} title={oneInWords(one)}>
            <span
              className={`bar ${one.result === 'no answer' ? 'silent' : one.result}`}
              style={{
                width: `${((one.ms ?? last) / last) * 100}%`,
                animationDuration: `${one.ms ?? last}ms`,
              }}
            />
          </div>
        ))}
      </div>
      <p className="scale" aria-hidden="true">
        <span>0 ms, the common start</span>
        <span>{inMs(last)}</span>
      </p>
      <details>
        <summary>All {buyers.length} times as text</summary>
        <ol>
          {buyers.map((one) => (
            <li key={one.buyer}>{oneInWords(one)}</li>
          ))}
        </ol>
      </details>
    </div>
  )
}
