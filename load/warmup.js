// The warm-up before every run: 5 seconds of loading the map. It only reads, and it does not count.
import { ask, shared, SHOW } from './common.js';
export { handleSummary } from './common.js';

export const options = {
  ...shared,
  scenarios: { warmup: { executor: 'constant-vus', vus: 50, duration: '5s' } },
};

export default function () {
  ask('map', 'GET', `/shows/${SHOW}/seats`);
}
