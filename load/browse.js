// Browsing: visitors load the seat map of the big hall, again and again.
import { ask, shared, SHOW, work } from './common.js';
export { handleSummary } from './common.js';

const { visitors, seconds } = work.browse;

export const options = {
  ...shared,
  scenarios: { browse: { executor: 'constant-vus', vus: visitors, duration: `${seconds}s` } },
};

export default function () {
  ask('map', 'GET', `/shows/${SHOW}/seats`);
}
