// The warm-up before every run: 5 seconds of loading the map. It only reads, and it does not count.
//
// Nobody may be refused here, and the service may have its real limits. So after 100 requests every
// visitor goes on with a new address.
import exec from 'k6/execution';
import { ask, shared, SHOW } from './common.js';
export { handleSummary } from './common.js';

export const options = {
  ...shared,
  scenarios: { warmup: { executor: 'constant-vus', vus: 50, duration: '5s' } },
};

export default function () {
  const hundred = Math.floor(exec.vu.iterationInScenario / 100);
  const address = `11.${hundred >> 8}.${hundred & 255}.${exec.vu.idInTest}`;
  ask('map', 'GET', `/shows/${SHOW}/seats`, address);
}
