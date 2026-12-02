// k6 controlled booking burst against DEMO data only (simulated payments).
//   k6 run -e BASE_URL=https://<fqdn> -e EVENT_ID=3 -e TIER_ID=7 -e EF_USERS='a@x.test:pw1,b@x.test:pw2' load-tests/booking-burst.js
// Credentials come only from EF_USERS ("email:password,email:password"); nothing is hardcoded.
// Env: BASE_URL, EVENT_ID, TIER_ID, EF_USERS (all required), ITERATIONS (200), VUS (20), RESULTS_DIR, RUN_NAME
// Expected outcomes per attempt: 201 booked, or 409 SOLD_OUT (also expected). Anything else counts as unexpected.
// After the run, teardown reads the tier back and fails if sold > capacity.
import http from 'k6/http';
import { check, fail } from 'k6';
import { Counter } from 'k6/metrics';

const BASE_URL = (__ENV.BASE_URL || '').replace(/\/$/, '');
const EVENT_ID = __ENV.EVENT_ID;
const TIER_ID = __ENV.TIER_ID;
const RAW_USERS = __ENV.EF_USERS || '';
if (!BASE_URL || !EVENT_ID || !TIER_ID || !RAW_USERS) {
  throw new Error('BASE_URL, EVENT_ID, TIER_ID and EF_USERS ("email:password,...") are required');
}
const ITERATIONS = parseInt(__ENV.ITERATIONS || '200', 10);
const VUS = parseInt(__ENV.VUS || '20', 10);
const RESULTS_DIR = __ENV.RESULTS_DIR || 'load-tests/results';
const RUN_NAME = __ENV.RUN_NAME || 'booking-burst';

const USERS = RAW_USERS.split(',')
  .map((s) => s.trim())
  .filter(Boolean)
  .map((s) => {
    const i = s.indexOf(':');
    return { email: s.slice(0, i), password: s.slice(i + 1) };
  })
  .filter((u) => u.email && u.password);
if (USERS.length === 0) {
  throw new Error('EF_USERS contained no valid "email:password" entries');
}

const booked = new Counter('bookings_booked');
const soldOut = new Counter('bookings_sold_out');
const unexpected = new Counter('bookings_unexpected');

export const options = {
  scenarios: {
    burst: {
      executor: 'shared-iterations',
      vus: VUS,
      iterations: ITERATIONS,
      maxDuration: '3m',
    },
  },
  thresholds: {
    bookings_unexpected: ['count==0'],
    http_req_duration: ['p(95)<3000'],
    http_req_failed: [{ threshold: 'rate<0.20', abortOnFail: true, delayAbortEval: '20s' }],
  },
};

function tierState() {
  const res = http.get(`${BASE_URL}/api/events/${EVENT_ID}`, { timeout: '90s' });
  if (res.status !== 200) fail(`cannot read event ${EVENT_ID}: ${res.status}`);
  const tier = (res.json('tiers') || []).find((t) => String(t.id) === String(TIER_ID));
  if (!tier) fail(`tier ${TIER_ID} not found on event ${EVENT_ID}`);
  return tier;
}

export function setup() {
  const before = tierState();
  const tokens = USERS.map((u) => {
    const res = http.post(
      `${BASE_URL}/api/auth/login`,
      JSON.stringify({ email: u.email, password: u.password }),
      { headers: { 'Content-Type': 'application/json' }, timeout: '90s' },
    );
    if (res.status !== 200) fail(`login failed for a configured user (status ${res.status})`);
    return res.json('access_token');
  });
  console.log(`tier before: sold=${before.sold} capacity=${before.capacity} remaining=${before.remaining}`);
  return { tokens, soldBefore: before.sold, runId: `${Date.now()}` };
}

export default function (data) {
  const token = data.tokens[(__VU - 1) % data.tokens.length];
  const key = `k6-${data.runId}-${__VU}-${__ITER}-${Math.random().toString(36).slice(2, 10)}`;
  const body = JSON.stringify({
    event_id: parseInt(EVENT_ID, 10),
    items: [{ tier_id: parseInt(TIER_ID, 10), quantity: 1 }],
    simulate_payment: 'success',
  });
  const res = http.post(`${BASE_URL}/api/bookings`, body, {
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      'Idempotency-Key': key,
    },
    tags: { name: 'book' },
    responseCallback: http.expectedStatuses(201, 409),
  });

  if (res.status === 201) {
    booked.add(1);
  } else if (res.status === 409 && res.json('error.code') === 'SOLD_OUT') {
    soldOut.add(1);
  } else {
    unexpected.add(1);
    console.error(`unexpected booking response: status=${res.status} code=${res.json('error.code')}`);
  }
  check(res, { 'booking outcome expected': (r) => r.status === 201 || r.status === 409 });
}

export function teardown(data) {
  const after = tierState();
  console.log(
    `tier after: sold=${after.sold} capacity=${after.capacity} remaining=${after.remaining}; ` +
      `sold delta=${after.sold - data.soldBefore} (must equal the bookings_booked counter)`,
  );
  if (after.sold > after.capacity || after.remaining < 0) {
    fail(`OVERSOLD: sold=${after.sold} capacity=${after.capacity}`);
  }
}

export function handleSummary(data) {
  const ts = new Date().toISOString().replace(/[:.]/g, '-');
  const v = (name) => (data.metrics[name] ? data.metrics[name].values.count : 0);
  const text =
    `booking-burst: booked=${v('bookings_booked')} sold_out=${v('bookings_sold_out')} unexpected=${v('bookings_unexpected')}\n` +
    `p95 latency ms: ${data.metrics.http_req_duration ? data.metrics.http_req_duration.values['p(95)'].toFixed(1) : 'n/a'}\n`;
  return {
    stdout: text,
    [`${RESULTS_DIR}/${RUN_NAME}-${ts}.json`]: JSON.stringify(data, null, 2),
  };
}
