// The sale: every buyer loads the seat map of the big hall, holds a seat and confirms it.
//
// The list of wanted seats is fixed. In every round there are fewer different seats than buyers:
// the last buyers want the same seats as the first ones. So the number of bookings is known before.
import exec from 'k6/execution';
import { addressOf, ask, confirm, shared, SHOW, tokens, work } from './common.js';
export { handleSummary } from './common.js';

const { buyers, rounds, different } = work.sale;

export const options = {
  ...shared,
  scenarios: {
    sale: { executor: 'per-vu-iterations', vus: buyers, iterations: rounds, maxDuration: '10m' },
  },
};

export function setup() {
  return tokens(buyers);
}

export default function (tokens) {
  const buyer = exec.vu.idInTest - 1;
  const seat = exec.vu.iterationInScenario * different + (buyer % different) + 1;
  const address = addressOf(buyer);
  ask('map', 'GET', `/shows/${SHOW}/seats`, address);
  const held = ask('hold', 'POST', `/seats/${seat}/hold`, address, null, tokens[buyer]);
  if (held.status === 201) confirm(seat, held, address, tokens[buyer]);
}
