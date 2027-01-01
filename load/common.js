// What the four scripts share: asking and counting, logging in, and the numbers at the end.
import http from 'k6/http';
import { Counter, Trend } from 'k6/metrics';

export const work = JSON.parse(open('./work.json'));
export const SHOW = 1; // load/reset.py makes the big hall first: show 1, with the seats 1 to 5000
const SERVICE = 'http://service:8000';
// With ORDERS=yes every hold is an order with one seat, as the page of version 2.0 does it (entry 88).
const ORDERS = __ENV.ORDERS === 'yes';
const PASSWORD = 'only-for-the-load-runs'; // of the made-up buyers in Docker, see load/reset.py

// The right answers for each kind of request. Everything else is an error, also no answer at all.
// By itself k6 counts every 409 as failed. Here it is right: somebody else has the seat.
// A 429 is right only for the greedy client. A normal buyer that is refused is an error.
const RIGHT = {
  map: [200],
  hold: [200, 201, 409],
  confirm: [201],
  login: [200],
  greedy: [200, 201, 429],
};

const times = {};
const answers = {};
for (const kind of Object.keys(RIGHT)) {
  times[kind] = new Trend(`time_${kind}`);
  for (const status of RIGHT[kind]) {
    answers[`${kind} ${status}`] = new Counter(`answers_${kind}_${status}`);
  }
}
const errors = new Counter('wrong_answers');
const copies = new Counter('copies'); // seat maps that were a copy, says their header
const together = new Trend('together'); // one number for each wave of the rush, see allHold()
const clock = new Trend('clock'); // from the first request (smallest) to the last answer (largest)

// Every buyer has an internet address of their own. In Docker the service reads it from the same
// header as on the live server. The first buyer is number 0.
export function addressOf(buyer) {
  return `10.1.${Math.floor(buyer / 250)}.${(buyer % 250) + 1}`;
}

// The request that holds one seat. The buyer of an order makes its number, by chance.
function toHold(seat) {
  if (!ORDERS) return { method: 'POST', path: `/seats/${seat}/hold`, body: null };
  const path = `/orders/${crypto.randomUUID()}`;
  return { method: 'PUT', path, body: { seat_ids: [seat] } };
}

export function hold(seat, address, token) {
  const { method, path, body } = toHold(seat);
  return ask('hold', method, path, address, body, token);
}

// One measured request. An error also writes a line, so that load/collect.py can count each kind.
export function ask(kind, method, path, address, body, token, more = {}) {
  const headers = { ...more, 'CF-Connecting-IP': address };
  const params = { headers, responseType: kind === 'map' ? 'none' : 'text' };
  if (token) params.headers.Authorization = `Bearer ${token}`;
  if (kind === 'map') params.headers['Accept-Encoding'] = 'gzip'; // like a browser
  if (body) params.headers['Content-Type'] = 'application/json';

  clock.add(Date.now());
  const answer = http.request(method, SERVICE + path, body ? JSON.stringify(body) : null, params);
  clock.add(Date.now());
  count(kind, answer);
  return answer;
}

// Many buyers ask for the same seat at the same moment. Gives back their answers, in their order.
//
// Were they really together? Then the slowest one waited about as long as the whole wave took. If k6
// sends them in small groups, everyone waits only a short part of it. load/collect.py looks at that.
export function allHold(seat, tokens) {
  const requests = tokens.map((token, buyer) => {
    const headers = { Authorization: `Bearer ${token}`, 'CF-Connecting-IP': addressOf(buyer) };
    const params = { headers, responseType: 'text' };
    const { method, path, body } = toHold(seat);
    if (body) headers['Content-Type'] = 'application/json';
    return [method, SERVICE + path, body && JSON.stringify(body), params];
  });
  const begin = Date.now();
  const answers = http.batch(requests);
  const end = Date.now();
  clock.add(begin);
  clock.add(end);
  const slowest = Math.max(...answers.map((answer) => answer.timings.duration));
  together.add((100 * slowest) / (end - begin));
  answers.forEach((answer) => count('hold', answer));
  return answers;
}

function count(kind, answer) {
  times[kind].add(answer.timings.duration);
  let complete = true;
  if (kind === 'map') {
    const word = answer.headers['X-Seat-Map'];
    if (word === 'copy') copies.add(1);
    complete = answer.headers['Content-Encoding'] === 'gzip' && ['copy', 'new'].includes(word);
  }
  if (RIGHT[kind].includes(answer.status) && complete) {
    answers[`${kind} ${answer.status}`].add(1);
  } else {
    errors.add(1);
    console.error(`LOAD-ERROR ${kind} ${answer.status} ${answer.error_code}`);
  }
}

export function credentials(number) {
  return { name: `buyer-${number}`, password: PASSWORD };
}

// Before the measuring: the tokens of the first buyers. Only 4 log in at the same time, because the
// service makes only 4 hashes at a time and lets nobody wait longer than 2 seconds.
export function tokens(count) {
  const found = [];
  for (let first = 1; first <= count; first += 4) {
    const batch = [];
    for (let number = first; number < first + 4 && number <= count; number++) {
      const address = addressOf(number - 1);
      const headers = { 'Content-Type': 'application/json', 'CF-Connecting-IP': address };
      const body = JSON.stringify(credentials(number));
      batch.push(['POST', `${SERVICE}/auth/login`, body, { headers, responseType: 'text' }]);
    }
    for (const answer of http.batch(batch)) {
      if (answer.status !== 200) throw new Error(`setup: a login answered ${answer.status}`);
      found.push(answer.json('access_token'));
    }
  }
  return found;
}

// The winner of a seat confirms the hold.
export function confirm(seat, held, address, token) {
  const key = { 'Idempotency-Key': `load-${seat}` };
  const what = ORDERS ? `/orders/${held.json('order_id')}` : `/holds/${held.json('hold_id')}`;
  ask('confirm', 'POST', `${what}/confirm`, address, null, token, key);
}

export const shared = {
  discardResponseBodies: true,
  // How many requests of one http.batch may be on their way together. Without these two lines k6
  // sends only 6 at once to one server, and the rush is no rush.
  batch: work.rush.buyers,
  batchPerHost: work.rush.buyers,
  setupTimeout: '120s',
  summaryTrendStats: ['min', 'med', 'p(95)', 'p(99)', 'max', 'count'],
};

// k6 gives everything it knows, also the tokens from setup(). Only these numbers go out.
export function handleSummary(data) {
  const value = (name, key) => (data.metrics[name] ? data.metrics[name].values[key] : 0);
  const kinds = {};
  for (const kind of Object.keys(RIGHT)) {
    if (!value(`time_${kind}`, 'count')) continue;
    kinds[kind] = {
      requests: value(`time_${kind}`, 'count'),
      middle_ms: value(`time_${kind}`, 'med'),
      slowest_5_percent_ms: value(`time_${kind}`, 'p(95)'),
      slowest_1_percent_ms: value(`time_${kind}`, 'p(99)'),
      slowest_ms: value(`time_${kind}`, 'max'),
      answers: {},
    };
    for (const status of RIGHT[kind]) {
      const count = value(`answers_${kind}_${status}`, 'count');
      if (count) kinds[kind].answers[status] = count;
    }
  }
  const numbers = {
    begin_ms: value('clock', 'min'),
    end_ms: value('clock', 'max'),
    wrong_answers: value('wrong_answers', 'count'),
    copies: value('copies', 'count'),
    together_percent: data.metrics.together ? value('together', 'med') : null,
    kinds,
  };
  return { stdout: `${JSON.stringify({ k6: numbers })}\n` };
}
