// The greedy client: 50 connections that ask to hold seats and never wait, all with one token.
// Beside it 20 normal buyers load the map, hold a seat and confirm it, and think in between.
//
// GREEDY=no leaves the greedy client out. The first normal buyers are behind the same internet
// address as the greedy client, like in a hostel.
import exec from 'k6/execution';
import { sleep } from 'k6';
import { addressOf, ask, confirm, shared, SHOW, tokens, work } from './common.js';
export { handleSummary } from './common.js';

const { buyers, seats_each, behind_the_same_address, connections, seconds, first_seat, seats } =
  work.greedy;

const scenarios = {
  normal: { executor: 'per-vu-iterations', vus: buyers, iterations: 1, exec: 'normal' },
};
if (__ENV.GREEDY !== 'no') {
  const duration = `${seconds}s`;
  scenarios.greedy = { executor: 'constant-vus', vus: connections, duration, exec: 'greedy' };
}
export const options = { ...shared, scenarios };

export function setup() {
  return tokens(buyers + 1); // the last one belongs to the greedy client
}

export function normal(tokens) {
  const buyer = exec.scenario.iterationInTest;
  const address = addressOf(buyer < behind_the_same_address ? buyers : buyer);
  sleep(buyer * 0.15); // they do not all begin at the same moment
  for (let n = 0; n < seats_each; n++) {
    const seat = buyer * seats_each + n + 1;
    ask('map', 'GET', `/shows/${SHOW}/seats`, address);
    sleep(1);
    const held = ask('hold', 'POST', `/seats/${seat}/hold`, address, null, tokens[buyer]);
    sleep(1);
    if (held.status === 201) confirm(seat, held, address, tokens[buyer]);
    sleep(1.5);
  }
}

export function greedy(tokens) {
  const seat = first_seat + (exec.scenario.iterationInTest % seats);
  ask('greedy', 'POST', `/seats/${seat}/hold`, addressOf(buyers), null, tokens[buyers]);
}
