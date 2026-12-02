# EventFlow API contract (shared between backend and frontend)

This is the source of truth for request/response shapes. The live OpenAPI schema is served at `/api/docs` and `/api/openapi.json`. If an implementation must deviate, update this file in the same change.

## Conventions

- Base path `/api`. JSON everywhere except the CSV export.
- Auth: `Authorization: Bearer <JWT>` (HS256, 60 min expiry, `sub` = user id, `role` claim). Bearer tokens (not cookies) are used, so CSRF protection is not needed. The frontend keeps the token in `sessionStorage` under the `ef_token` key.
- Money: integer minor units (`price_cents`, `total_cents`), currency `"USD"`.
- Timestamps: ISO-8601 UTC with a `Z` suffix.
- IDs: integers. Booking reference: `EF-XXXXXX` (6 chars from an unambiguous alphabet, unique).
- Pagination: query `page` (1-based, default 1) and `page_size` (default 20, max 100). Response: `{ "items": [...], "page": 1, "page_size": 20, "total": 57 }`.
- Errors: HTTP status + `{ "error": { "code": "SOLD_OUT", "message": "Human readable", "details": {} } }`.
  Codes: `VALIDATION_ERROR` (422), `UNAUTHORIZED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404), `SOLD_OUT` (409), `LIMIT_EXCEEDED` (409), `CONFLICT` (409), `ALREADY_CHECKED_IN` (409), `INVALID_STATE` (409), `RATE_LIMITED` (429), `INTERNAL` (500).
- Request ID: the server echoes or creates `X-Request-ID` on every response.
- Roles: `attendee`, `organizer`, `admin`. Admin passes all organizer checks and owns nothing by default, but may act on any event.

## Enums

- Event status: `draft | published | cancelled`
- Event category: `music | tech | sports | arts | food | business | comedy | community`
- Booking status: `confirmed | cancelled`
- Payment status (SIMULATED): `simulated_paid | simulated_refunded | simulated_failed`

## Objects

```jsonc
// EventSummary
{ "id": 1, "slug": "neon-nights-festival", "title": "Neon Nights Festival", "category": "music",
  "venue": "Expo Hall A", "city": "Lahore", "starts_at": "2026-12-12T15:00:00Z", "ends_at": "2026-12-12T21:00:00Z",
  "image_url": "/images/events/music-1.svg", "status": "published",
  "min_price_cents": 2500, "currency": "USD", "remaining": 180, "capacity": 400 }

// EventDetail = EventSummary + 
{ "description": "Markdown-free plain text", "organizer": { "id": 2, "name": "Pulse Live" },
  "tiers": [ TicketTier ] }

// TicketTier
{ "id": 10, "name": "General Admission", "price_cents": 2500, "capacity": 300, "sold": 120,
  "remaining": 180, "max_per_order": 6, "sort_order": 0 }

// Booking
{ "id": 5, "reference": "EF-7KQ2ZP", "status": "confirmed", "payment_status": "simulated_paid",
  "event": EventSummary, "items": [ { "tier_id": 10, "tier_name": "General Admission", "quantity": 2,
  "unit_price_cents": 2500, "subtotal_cents": 5000 } ],
  "subtotal_cents": 5000, "fee_cents": 250, "total_cents": 5250, "currency": "USD",
  "ticket_token": "opaque-url-safe-string",   // returned ONLY to the booking owner (and in create response); QR encodes this string only
  "checked_in_at": null, "created_at": "...", "cancelled_at": null,
  "attendee": { "id": 3, "name": "Ayesha K.", "email": "a***@example.com" } // organizer views only (masked email)
}

// User
{ "id": 3, "email": "attendee@eventflow.demo", "name": "Demo Attendee", "role": "attendee" }
```

Fee rule: `fee_cents = round(subtotal_cents * 5 / 100)` (half-up), 5% simulated service fee. `total = subtotal + fee`.

## Endpoints

### Health and system (no auth)
| Method | Route | Response |
|---|---|---|
| GET | `/health/live` | `200 {"status":"ok"}`. Never touches the DB |
| GET | `/health/ready` | `200 {"status":"ready","checks":{"database":"ok"}}` or `503` with `"database":"error"`. DB check timeout is 2 s |
| GET | `/api/system/info` | `{"app":"eventflow","version":"0.1.0","revision":"ca-eventflow--v1","replica":"hostname","started_at":"...","uptime_seconds":12.3,"environment":"local"}`. Values come from the env vars `APP_VERSION`, `CONTAINER_APP_REVISION`, `CONTAINER_APP_REPLICA_NAME` (falls back to the hostname) and `APP_ENV`. No secrets |

### Auth
| Method | Route | Body / response |
|---|---|---|
| POST | `/api/auth/register` | `{email,password(min 8),name}` → `201 {access_token, token_type:"bearer", expires_in:3600, user: User}`. Role is always `attendee` |
| POST | `/api/auth/login` | `{email,password}` → `200` with the same shape. Rate limit: 10 attempts per minute per IP+email → `429` |
| GET | `/api/auth/me` | → `User` |

### Public events
| Method | Route | Notes |
|---|---|---|
| GET | `/api/events` | Query: `q` (title/venue/city/description ilike), `category`, `date_from`, `date_to` (YYYY-MM-DD), `upcoming` (bool, default true), `sort` (`date`\|`price`), plus pagination. Returns published events only. Paginated `EventSummary` |
| GET | `/api/events/categories` | `[{"category":"music","count":3}]` |
| GET | `/api/events/{id_or_slug}` | `EventDetail`. Published events only, unless the caller is the owning organizer or an admin |

### Bookings (attendee+, any authenticated role)
| Method | Route | Notes |
|---|---|---|
| POST | `/api/bookings` | Header `Idempotency-Key` (required, 8–128 chars). Body `{event_id, items:[{tier_id, quantity}], simulate_payment:"success"\|"fail"}` (default success). Validation: quantity 1..max_per_order, total qty per order ≤ 10, event published and not started, tiers belong to the event. Atomic conditional inventory update (`UPDATE ticket_tiers SET sold = sold + :q WHERE id=:id AND sold + :q <= capacity`) in one transaction. `simulate_payment="fail"` → `402 {"error":{"code":"PAYMENT_FAILED"...}}` and no inventory consumed. Same key + same user → returns the original booking with `200` (first call `201`). Same key with a different body → `409 CONFLICT` |
| GET | `/api/me/bookings` | Paginated `Booking` (own only), newest first |
| GET | `/api/bookings/{reference}` | Owner (or the event's organizer / admin) only, otherwise `404` |
| POST | `/api/bookings/{reference}/cancel` | Owner, event organizer or admin. Allowed only if confirmed, not checked in, and the event starts in >24h (organizer/admin may cancel any time before check-in). Idempotent: cancelling a cancelled booking returns `200` with the unchanged booking, and inventory is restored exactly once. Sets `payment_status=simulated_refunded` |

### Organizer (organizer or admin)
| Method | Route | Notes |
|---|---|---|
| GET | `/api/organizer/events` | Own events (all statuses, admin sees all), with tiers and sales numbers. Paginated `EventDetail` |
| POST | `/api/organizer/events` | `{title, description, category, venue, city, starts_at, ends_at, image_url?, tiers:[{name, price_cents(0..1_000_000), capacity(1..100000), max_per_order(1..10)}]}` → `201 EventDetail` with status `draft`. Validation: ends_at > starts_at, starts_at in future, ≥1 tier |
| PATCH | `/api/organizer/events/{id}` | Partial update of the fields above, excluding tiers |
| POST | `/api/organizer/events/{id}/publish` / `/unpublish` | Status transitions. Publishing requires ≥1 tier |
| PUT | `/api/organizer/events/{id}/tiers` | Full tier list `[{id?, name, price_cents, capacity, max_per_order}]`. Rejects capacity < sold (`409 CONFLICT`, details include tier_id and sold). Deleting a tier with sales → `409` |
| GET | `/api/organizer/dashboard` | Query `days` (7\|30\|90, default 30). `{"totals":{"events":5,"published":4,"bookings":120,"tickets_sold":300,"revenue_cents":750000,"sell_through_pct":42.5,"checked_in":12},"trend":[{"date":"2026-11-01","bookings":3,"tickets":7,"revenue_cents":17500}],"upcoming":[EventSummary + "sold"], "recent_activity":[Activity], "revenue_is_simulated":true}` |
| GET | `/api/organizer/bookings` | Query `q` (reference / attendee name / email), `event_id`, `status`, pagination → paginated `Booking` with masked `attendee`, without `ticket_token` |
| GET | `/api/organizer/reports.csv` | Same filters → `text/csv` attachment. Columns: reference, event, tier, quantity, total, status, payment_status, created_at, checked_in_at. A cell starting with `= + - @ \t \r` is prefixed with `'` (formula-injection safe) |
| POST | `/api/organizer/check-in` | `{token}` → `200 {"result":"checked_in","booking":Booking}`. Errors: `404` for an unknown token, `403` if the event is not the caller's, `409 ALREADY_CHECKED_IN` (with `checked_in_at`), `409 INVALID_STATE` if cancelled. Atomic single-use: `UPDATE ... WHERE checked_in_at IS NULL AND status='confirmed'` |
| GET | `/api/organizer/activity` | Paginated `Activity`: `{"id":1,"action":"booking.created","actor_id":3,"actor_role":"attendee","entity_type":"booking","entity_id":"EF-7KQ2ZP","summary":"Booked 2 tickets for Neon Nights","created_at":"..."}`. Organizer sees activity for own events only |

### Admin
| Method | Route | Notes |
|---|---|---|
| GET | `/api/admin/operations` | Admin only. `{"system": SystemInfo, "process":{"rss_bytes":..., "cpu_percent":..., "threads":...}, "requests":{"total":..., "errors_5xx":..., "by_status":{"200":..}, "latency_ms":{"p50":..,"p95":..,"p99":..}, "window":"since process start (instance-local)"}, "database":{"status":"ok","pool_size":5,"checked_out":1}, "azure":{"configured":false,"metrics":null,"portal_hint":"..."} }`. Metrics are instance-local and labelled as such. Azure metrics come only via managed identity when `AZURE_METRICS_RESOURCE_ID` is set, otherwise `configured:false` |

## Seed accounts (local/demo only; passwords come from env and are never documented publicly)
- `admin@eventflow.demo` (admin), `organizer@eventflow.demo` (organizer "Pulse Live"), `organizer2@eventflow.demo` (organizer "Northside Arts"), `attendee@eventflow.demo` (attendee) + 20 generated attendees.
- Password comes from `SEED_DEMO_PASSWORD` (required to seed; `.env.example` holds a placeholder).
- 12 deterministic events across categories, 1–3 tiers each, deterministic sample bookings (fixed random seed). Image URLs point to frontend-bundled original SVG art at `/images/events/<category>-<n>.svg`.

## Implementation notes (backend, authoritative where they refine the above)
- Extra error codes: `PAYMENT_FAILED` (402), `METHOD_NOT_ALLOWED` (405). A DB pool timeout returns `503` with code `INTERNAL`.
- `POST /api/bookings`: `quantity` < 1 is `422`; `quantity` > the tier's `max_per_order`, or more than 10 tickets in total, is `409 LIMIT_EXCEEDED` (details: `tier_id`, `max_per_order`). A tier not belonging to the event is `422`. A draft/unknown event is `404`; an event that already started is `409 INVALID_STATE`. `simulate_payment="fail"` is evaluated before inventory is touched. `SOLD_OUT.details = {tier_id, remaining}`. Duplicate tier ids in `items` are merged.
- Ownership: foreign organizers get `404` (not 403) for event management routes (`PATCH`, publish, unpublish, tiers) and for draft events; `POST /api/organizer/check-in` for a foreign ticket is `403`; a booking the caller may not see is `404`.
- `GET /api/bookings/{reference}` and cancel: the owner gets `ticket_token`; organizer/admin viewers get the masked `attendee` and `ticket_token: null`.
- `GET /api/events/categories` lists only categories with at least one upcoming published event.
- `GET /api/organizer/dashboard`: `days` outside 7/30/90 is `422`. `sell_through_pct` is computed over published events only. `revenue_cents` sums confirmed booking totals (including the simulated fee).
- CSV `total` is a decimal amount (`52.50`), one row per booking, tiers joined with `; `.
- `/health/ready` failure body: `{"status":"not_ready","checks":{"database":"error"}}` with 503.
- `/api/admin/operations`: `database` also includes `overflow`. `azure` when configured contains `source`, `fetched_at`, `scope`, `namespace`, `metrics` (`Replicas`, `UsageNanoCores`, `WorkingSetBytes`, `Requests`, each with `unit`, `timestamp`, `average`, `maximum`, `total`), or `error`; it is cached for 60 s.
- Login attempts (including successful ones) count toward the 10/min limit; `429` carries `Retry-After`.
- Validation errors: `error.details.errors = [{field, message, type}]` and `error.details.fields = {fieldName: message}` (last element of the pydantic loc, first message wins; errors inside list items such as tiers are omitted from `fields`).
