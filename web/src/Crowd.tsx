import { useState, useSyncExternalStore, type ReactNode } from 'react'
import recorded from './recorded.json'
import {
  BUYERS, inMs, inOrder, inWords, noCameFirst, type OneBuyer, type Result, type Rush,
} from './rush'
import { day } from './time'

const WORDS = { won: 'got the seat', lost: 'was told no', 'no answer': 'no answer in time' }

const oneInWords = ({ buyer, result, ms }: OneBuyer) =>
  `Buyer ${buyer}: ${WORDS[result]}${ms === null ? '' : `, ${inMs(ms)}`}`

const RECORDED: Result = { ...(recorded as { buyers: OneBuyer[] }), seat_is_free: true }

type Props = { rush: Rush; asleep: boolean }

// The first thing on the page: the button, one sentence with the numbers, and the picture. Before
// the first click it is small. asleep: the service has not answered since the page was opened.
export function Crowd({ rush, asleep }: Props) {
  const { now, number, result, news } = useSyncExternalStore(rush.subscribe, rush.read)
  // Once it is there, the recorded rush stays until a real one takes its place. Otherwise the page
  // would jump under the finger in the moment when the service wakes up.
  const [shown, setShown] = useState(asleep)
  if (asleep && !shown) setShown(true)
  return (
    <section className="rush" aria-labelledby="the-rush">
      <div className="call">
        <h2 id="the-rush">
          {BUYERS} buyers want the same seat at the same moment. <span>One gets it.</span>
        </h2>
        <button type="button" aria-disabled={now !== 'nothing'} onClick={() => rush.click()}>
          Start the rush
        </button>
      </div>
      <p className="honest">
        The buyers are pretended. The service, the database and the times are real.
      </p>
      <p className="outcome" role="status">
        {news}
      </p>
      {result && <Picture key={number} result={result} />}
      {!result && shown && (
        <Picture result={RECORDED}>
          <p className="recorded">
            <b>A recorded rush</b> of {day(recorded.date)}, in Docker, with a tenth of a processor.{' '}
            {inWords(RECORDED)}
          </p>
        </Picture>
      )}
    </section>
  )
}

// One bar for each buyer. All begin together, and each one grows until its answer came. The colours
// are not the only difference: the winner is thicker, and who has no answer is only an outline.
function Picture({ result, children }: { result: Result; children?: ReactNode }) {
  const buyers = inOrder(result.buyers)
  const last = Math.max(1, ...buyers.map((one) => one.ms ?? 0))
  const silent = buyers.some((one) => one.result === 'no answer')
  return (
    <div className="picture">
      {children}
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
      <p className="note">
        {noCameFirst(buyers) &&
          'Some were told no before the winner heard yes: the database had already decided, and the' +
            ' answer to the winner was still on its way. '}
        The buyers start inside the service, so the way through the internet is not in these times.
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
