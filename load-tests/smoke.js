// k6 smoke test: 1 VU, 30 s, read-only. Run only against an EventFlow URL you are authorised to test.
//   k6 run -e BASE_URL=https://<fqdn> load-tests/smoke.js
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = (__ENV.BASE_URL || '').replace(/\/$/, '');
if (!BASE_URL) {
  throw new Error('BASE_URL is required, e.g. k6 run -e BASE_URL=https://<fqdn> load-tests/smoke.js');
}

export const options = {
  vus: 1,
  duration: '30s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<2000'],
    checks: ['rate>0.99'],
  },
};

export function setup() {
  // The first request may include a scale-from-zero cold start, so allow a generous timeout.
  const res = http.get(`${BASE_URL}/api/events?page_size=1`, { timeout: '90s' });
  check(res, { 'setup: /api/events 200': (r) => r.status === 200 });
  const items = res.status === 200 ? res.json('items') : [];
  return { eventId: items && items.length ? items[0].id : null };
}

export default function (data) {
  const ready = http.get(`${BASE_URL}/health/ready`, { tags: { name: 'ready' } });
  check(ready, { 'ready 200': (r) => r.status === 200 });

  const list = http.get(`${BASE_URL}/api/events`, { tags: { name: 'events_list' } });
  check(list, {
    'events 200': (r) => r.status === 200,
    'events has items': (r) => Array.isArray(r.json('items')),
  });

  if (data.eventId !== null) {
    const detail = http.get(`${BASE_URL}/api/events/${data.eventId}`, { tags: { name: 'event_detail' } });
    check(detail, { 'detail 200': (r) => r.status === 200 });
  }
  sleep(1);
}
