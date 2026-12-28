// Logging in: buyers log in, again and again. Each one has an account of its own.
import exec from 'k6/execution';
import { ask, credentials, shared, work } from './common.js';
export { handleSummary } from './common.js';

const { buyers, seconds } = work.login;

export const options = {
  ...shared,
  scenarios: { login: { executor: 'constant-vus', vus: buyers, duration: `${seconds}s` } },
};

export default function () {
  ask('login', 'POST', '/auth/login', credentials(exec.vu.idInTest));
}
