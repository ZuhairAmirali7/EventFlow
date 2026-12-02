# Security logging (SIEM telemetry)

EventFlow writes **structured security events** as single-line JSON to stdout through the
existing `eventflow` logger. Azure Container Apps ships stdout to the Log Analytics workspace
`log-eventflow`. The environment's log destination is `log-analytics`, so the events land in the
table **`ContainerAppConsoleLogs_CL`**, with the JSON in column **`Log_s`**. No agent, SDK or
extra ingestion path was added.

Implementation: `backend/app/security_events.py`, `backend/app/client_ip.py`.
Hooks are in `deps.py`, `routers/auth.py`, `routers/admin.py`, `routers/organizer.py` and `errors.py`.
Tests: `backend/tests/test_security_events.py` (17 tests).

## Before / after audit

| Security event | Before (v0.2.0) | After (v0.3.0) |
|---|---|---|
| Successful login | not logged (only the generic `request` line, status 200) | `auth.login.success` |
| Failed login | generic `request` line with status 401, no reason or identity | `auth.login.failure` (reason, account pseudonym, user id when the account exists) |
| Repeated failed logins | not detected | `auth.login.repeated_failure` (5 in 5 min per source IP, per replica) |
| Rate-limit violation (login limiter, already existed) | generic `request` line with status 429 | `auth.rate_limited` |
| Missing / invalid / expired token | generic 401 | `authz.unauthenticated`, `auth.token.invalid` with reason `expired` / `invalid_signature_or_format` / `unknown_subject` / `bad_subject` |
| Admin endpoint without admin role | generic 403 | `authz.admin_denied` (user id, role, required role) |
| Organizer endpoint without organizer role | generic 403 | `authz.organizer_denied` |
| Suspicious input validation failure | generic 422 | `input.suspicious_validation_failure` (indicator categories only) |
| Privileged actions | DB activity log only | `admin.operations.view`, `privileged.event.publish` / `unpublish`, `privileged.data_export` (bookings CSV) |
| New account | DB activity log only | `auth.register.success` |

Ordinary 403/404 business-rule responses (for example another user's booking) are **not**
security events. Ordinary validation typos are **not** logged either, which keeps ingestion low.

## Event envelope (`schema = eventflow.security/1`)

```json
{"ts":"2026-12-02T15:04:05.123Z","level":"INFO","msg":"security_event",
 "log_type":"security","schema":"eventflow.security/1",
 "event_type":"auth.login.failure","outcome":"failure","severity":"low",
 "request_id":"5f0c…","source_ip":"203.0.113.9","endpoint":"/api/auth/login","method":"POST",
 "status":401,"revision":"…","replica":"…","environment":"demo",
 "user_id":42,"user_role":"attendee",
 "ctx":{"reason":"invalid_credentials","account_exists":true,"target_account":"9f2c4e1a7b3d5e60"}}
```

| Field | Meaning |
|---|---|
| `ts` | UTC timestamp (ISO 8601, ms, `Z`) |
| `event_type` | one of the event types in the table above |
| `outcome` | `success`, `failure`, `denied`, `blocked`, `detected` |
| `severity` | `info`, `low`, `medium`, `high` (medium/high are written at WARNING level) |
| `request_id` | same value as the `X-Request-ID` response header and the access log line (correlation) |
| `source_ip` | trusted client IP (see below), or `null` when it cannot be determined reliably |
| `endpoint` | FastAPI **route template** (for example `/api/organizer/events/{event_id}/publish`), never the raw path or query string |
| `method`, `status` | HTTP method and the status code returned for this decision |
| `revision`, `replica` | container revision / replica from settings. In KQL, prefer the platform columns `RevisionName_s` / `ContainerGroupId_g`, which Container Apps sets authoritatively. |
| `environment` | `APP_ENV` (`demo` in Azure) |
| `user_id`, `user_role` | internal numeric id and role when known; never the email or name |
| `ctx` | small, sanitised context (≤10 keys; strings truncated to 120 chars) |

### Event-specific context

| Event | `ctx` keys |
|---|---|
| `auth.login.failure` | `reason`, `account_exists`, `target_account` |
| `auth.login.repeated_failure` | `failure_count`, `window_seconds`, `target_account`, `scope=single_replica` |
| `auth.rate_limited` | `target_account`, `retry_after_seconds`, `limiter` |
| `auth.token.invalid`, `authz.unauthenticated` | `reason` |
| `authz.admin_denied`, `authz.organizer_denied` | `required_role` |
| `input.suspicious_validation_failure` | `indicators` (`xss`, `sqli`, `path_traversal`, `template_injection`, `null_byte`), `fields`, `error_types` |
| `privileged.event.*` | `event_id`, `on_behalf_of_other_organizer` |
| `privileged.data_export` | `export`, `row_count`, `event_id` |

`target_account` is a **keyed pseudonym**: HMAC-SHA256 of the lower-cased email, keyed with a key
derived from `JWT_SECRET`, truncated to 16 hex characters. It lets detections group attempts
against one account without storing the email. It cannot be reversed or dictionary-matched
without the server secret.

## Source IP: not trusting client-supplied headers

The container runs `uvicorn --proxy-headers --forwarded-allow-ips '*'` (unchanged), so that the
HTTPS scheme from ingress is honoured. With `*`, uvicorn sets `request.client.host` to the
**leftmost** `X-Forwarded-For` entry, and the client controls that entry. This was verified
against uvicorn 0.55 in the audit. As a result, the original login rate limiter could be bypassed
by rotating a forged `X-Forwarded-For` value.

`app/client_ip.py` now resolves the IP as follows:

* `TRUSTED_PROXY_HOPS=1` (set in `infra/main.bicep` and the release workflow): take the entry
  **appended by Container Apps ingress**, which is the rightmost one. Anything to its left is
  ignored. If the header is missing, the IP is `null` (no guessing).
* `TRUSTED_PROXY_HOPS=0` (local and tests): forwarding headers are ignored completely.
* Values are parsed with `ipaddress`, so ports and brackets are stripped and garbage becomes `null`.

The login rate limiter now keys on this trusted IP. This is a security fix that does not change
the limit itself (10 attempts per 60 s per IP and account). The test
`test_spoofed_forwarded_for_cannot_change_logged_ip_or_bypass_limit` covers it.

## Never logged

Passwords, JWTs or any part of a token, `Authorization` / `Cookie` headers, database URLs,
payment data, request bodies, email addresses and names. These are enforced in three places:

1. Call sites pass only explicit, non-sensitive fields.
2. `_clean_ctx` drops keys such as `password`, `token`, `authorization`, `cookie`, `secret`,
   `email` and `body`, whatever the caller passes, and truncates values.
3. Suspicious-input logging records only the **category** of the indicator, never the value.

Tests assert that the password, the email, the raw XSS payload, `Bearer`, expired/forged tokens
and `eyJ` (JWT prefix) never appear in the emitted lines.

## Volume and cost

About one line per authentication decision or denial. Health probes and normal browsing produce
no security events. At demo traffic this is a few KB per day. The workspace has a **0.1 GB/day
cap** and 30-day retention (see `SECURITY_COST_REPORT.md`).

## Querying

```kusto
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == "ca-eventflow" and Log_s has "security_event"
| extend e = parse_json(Log_s)
| where tostring(e.log_type) == "security"
| project TimeGenerated, EventType = tostring(e.event_type), Severity = tostring(e.severity),
          Outcome = tostring(e.outcome), SourceIp = tostring(e.source_ip), UserId = tostring(e.user_id),
          Endpoint = tostring(e.endpoint), Status = toint(e.status), RequestId = tostring(e.request_id),
          RevisionName_s
| order by TimeGenerated desc
```
