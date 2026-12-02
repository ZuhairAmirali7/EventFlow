// k6 read-only scaling test for Azure Container Apps HTTP-concurrency autoscaling.
// Run ONLY against the authorised EventFlow URL. Stop at any time with Ctrl-C.
//
//   k6 run -e BASE_URL=https://<fqdn> load-tests/scale-read.js
//   k6 run -e BASE_URL=... -e PEAK_VUS=40 -e DURATION_SCALE=0.5 load-tests/scale-read.js
//   k6 run --out json=load-tests/results/scale-raw.json -e BASE_URL=... load-tests/scale-read.js   (then load-tests/replica-spread.py)
//
// Env: BASE_URL (required), PEAK_VUS (default 80), DURATION_SCALE (default 1; 0.5 halves every stage),
//      RESULTS_DIR (default load-tests/results), RUN_NAME (default scale-read)
// Stages at defaults: 1m ramp to 25% of peak, hold ~50% for 3m, hold 100% for 3m, 1m ramp down.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

const BASE_URL = (__ENV.BASE_URL || '').replace(/\/$/, '');
if (!BASE_URL) {
  throw new Error('BASE_URL is required, e.g. k6 run -e BASE_URL=https://<fqdn> load-tests/scale-read.js');
}
const PEAK = parseInt(__ENV.PEAK_VUS || '80', 10);
const SCALE = parseFloat(__ENV.DURATION_SCALE || '1');
const RESULTS_DIR = __ENV.RESULTS_DIR || 'load-tests/results';
const RUN_NAME = __ENV.RUN_NAME || 'scale-read';
if (!(PEAK > 0) || !(SCALE > 0)) {
  throw new Error('PEAK_VUS and DURATION_SCALE must be positive numbers');
}

const dur = (seconds) => `${Math.max(1, Math.round(seconds * SCALE))}s`;
const vus = (fraction) => Math.max(1, Math.round(PEAK * fraction));

export const options = {
  scenarios: {
    read_ramp: {
      executor: 'ramping-vus',
      startVUs: 0,
      gracefulRampDown: '15s',
      gracefulStop: '30s',
      stages: [
        { duration: dur(60), target: vus(0.25) },
        { duration: dur(30), target: vus(0.5) },
        { duration: dur(150), target: vus(0.5) },
        { duration: dur(30), target: PEAK },
        { duration: dur(150), target: PEAK },
        { duration: dur(60), target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<1500'],
    http_req_failed: [
      'rate<0.02',
      // Automatic stop condition: abort the whole run if more than 10% of requests fail.
      { threshold: 'rate<0.10', abortOnFail: true, delayAbortEval: '30s' },
    ],
    checks: ['rate>0.98'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

// Tagged by replica and revision (taken from /api/system/info, sampled ~5% of iterations).
// Use --out json=... and load-tests/replica-spread.py to see the distribution per replica.
const replicaRequests = new Counter('replica_requests');

const QUERIES = ['', 'music', 'tech', 'festival', 'conference', 'lahore', 'art', 'food'];
const CATEGORIES = ['', 'music', 'tech', 'sports', 'arts', 'food', 'business', 'comedy', 'community'];

export function setup() {
  // Warm-up and event id discovery (may include a cold start).
  const res = http.get(`${BASE_URL}/api/events?page_size=50`, { timeout: '90s' });
  if (res.status !== 200) {
    throw new Error(`Target not healthy: GET /api/events returned ${res.status}`);
  }
  const ids = (res.json('items') || []).map((e) => e.id);
  if (ids.length === 0) {
    throw new Error('No events returned; seed the database first (python -m app.seed).');
  }
  return { ids };
}

export default function (data) {
  const r = Math.random();
  if (r < 0.45) {
    const q = QUERIES[Math.floor(Math.random() * QUERIES.length)];
    const cat = CATEGORIES[Math.floor(Math.random() * CATEGORIES.length)];
    const params = [];
    if (q) params.push(`q=${encodeURIComponent(q)}`);
    if (cat) params.push(`category=${cat}`);
    const url = `${BASE_URL}/api/events${params.length ? `?${params.join('&')}` : ''}`;
    const res = http.get(url, { tags: { name: 'events_list' } });
    check(res, { 'list 200': (x) => x.status === 200 });
  } else if (r < 0.95) {
    const id = data.ids[Math.floor(Math.random() * data.ids.length)];
    const res = http.get(`${BASE_URL}/api/events/${id}`, { tags: { name: 'event_detail' } });
    check(res, { 'detail 200': (x) => x.status === 200 });
  } else {
    const res = http.get(`${BASE_URL}/api/system/info`, { tags: { name: 'system_info' } });
    const ok = check(res, { 'info 200': (x) => x.status === 200 });
    if (ok) {
      const body = res.json();
      replicaRequests.add(1, { replica: String(body.replica), revision: String(body.revision) });
    }
  }
  sleep(Math.random() * 0.5 + 0.1);
}

function pct(m, key) {
  return m && m.values && m.values[key] !== undefined ? m.values[key].toFixed(1) : 'n/a';
}

export function handleSummary(data) {
  const ts = new Date().toISOString().replace(/[:.]/g, '-');
  const m = data.metrics;
  const failed = m.http_req_failed ? (m.http_req_failed.values.rate * 100).toFixed(2) : 'n/a';
  const text = [
    `scale-read summary (${ts})`,
    `  target: ${BASE_URL}`,
    `  peak VUs: ${PEAK}, duration scale: ${SCALE}`,
    `  requests: ${m.http_reqs ? m.http_reqs.values.count : 'n/a'} (${m.http_reqs ? m.http_reqs.values.rate.toFixed(1) : 'n/a'} req/s)`,
    `  latency ms: med=${pct(m.http_req_duration, 'med')} p95=${pct(m.http_req_duration, 'p(95)')} p99=${pct(m.http_req_duration, 'p(99)')} max=${pct(m.http_req_duration, 'max')}`,
    `  failed requests: ${failed}%`,
    '  replica spread: run with --out json=... and load-tests/replica-spread.py',
    '',
  ].join('\n');
  return {
    stdout: text,
    [`${RESULTS_DIR}/${RUN_NAME}-${ts}.json`]: JSON.stringify(data, null, 2),
  };
}
