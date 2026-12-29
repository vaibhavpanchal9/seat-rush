// The rush: all buyers want the same seat at the same moment. The winner confirms it. Only when
// everybody has an answer and the seat is booked, all want the next one.
//
// For k6 this is one user that sends the requests of all buyers together. With one k6 user for each
// buyer they drift apart: in a trial they asked for 3 or 4 different seats at one moment.
import { addressOf, allHold, confirm, shared, tokens, work } from './common.js';
export { handleSummary } from './common.js';

const { buyers, seats } = work.rush;

export const options = {
  ...shared,
  scenarios: {
    rush: { executor: 'per-vu-iterations', vus: 1, iterations: 1, maxDuration: '10m' },
  },
};

export function setup() {
  return tokens(buyers);
}

export default function (tokens) {
  for (let seat = 1; seat <= seats; seat++) {
    allHold(seat, tokens).forEach((held, buyer) => {
      if (held.status === 201) confirm(seat, held, addressOf(buyer), tokens[buyer]);
    });
  }
}
