# API

Base path: `/api`. JSON in/out. All times UTC (ISO 8601).
Hold ownership: `POST /api/holds` returns a `reservation_key`. Confirm and release require it in the `X-Reservation-Key` header.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | /api/health | DB connectivity check |
| GET | /api/catalog | Movies, theaters, screens and upcoming showtimes in one response |
| GET | /api/showtimes/{showtime_id}/seats | Seat map with status per seat |
| POST | /api/holds | Hold 1–10 seats |
| DELETE | /api/holds/{booking_id} | Release a hold |
| POST | /api/bookings/{booking_id}/confirm | Confirm a hold |
| GET | /api/bookings?email= | Confirmed bookings for an email |

## Requests and responses

**GET /api/health** -> 200 `{ status: "ok" }`, or 503 `DB_UNAVAILABLE`

**GET /api/catalog** -> `{ movies: [{ movie_id, title }], theaters: [{ theater_id, name, city }], screens: [{ screen_id, theater_id, name }], showtimes: [{ showtime_id, movie_id, screen_id, starts_at }] }`
- Upcoming showtimes only (started showtimes can't be held or booked)
- The frontend loads it once at startup and browses movies and showtimes without further requests; only the seat map is fetched per showtime (fresh on every visit, and again after a 409)

**GET /api/showtimes/{id}/seats** -> `{ showtime_id, movie, theater, screen, starts_at, seats: [{ seat_id, seat_number, status }] }`
- status: AVAILABLE, HELD, BOOKED (expired holds shown as AVAILABLE)
- Never returns booking_id or reservation_key

**POST /api/holds**
- Body: `{ showtime_id, seat_ids }`
- 201 -> `{ booking_id, reservation_key, seat_ids, expires_at, server_now }`
- Duplicate seat IDs are ignored; 1–10 distinct seats
- 400 if the showtime has started, 404 if it doesn't exist
- 409 SEAT_UNAVAILABLE if any seat is taken or isn't part of the showtime; nothing is held

**DELETE /api/holds/{booking_id}**
- Header: `X-Reservation-Key`
- 204 -> seats released (also 204 if already released)
- Works on an expired hold too; only seats the hold still owns are freed
- 409 INVALID_STATE if the booking is confirmed

**POST /api/bookings/{booking_id}/confirm**
- Header: `X-Reservation-Key`
- Body: `{ customer_name, customer_email }`
- 200 -> `{ booking_id, confirmation_code, status, seat_ids }` (same response if already confirmed)
- 409 HOLD_EXPIRED if the hold expired; 409 INVALID_STATE if it was released
- Confirm and release: 404 for an unknown booking, then 403 for a missing or wrong key

**GET /api/bookings?email=** -> `[{ confirmation_code, movie, theater, starts_at, seats }]`
- Confirmed bookings only; email match is case-insensitive; `seats` are seat numbers; sorted by `starts_at`
- 400 VALIDATION if `email` is missing or malformed

## Errors
Format: `{ "error": "CODE", "message": "..." }`

| Status | Code | When |
|---|---|---|
| 400 | VALIDATION | Bad input, >10 seats, showtime already started |
| 403 | INVALID_KEY | Missing or wrong reservation key |
| 404 | NOT_FOUND | Unknown showtime or booking |
| 409 | SEAT_UNAVAILABLE | Any requested seat is taken (nothing held) |
| 409 | HOLD_EXPIRED | Hold expired before confirm |
| 409 | INVALID_STATE | e.g., release on a confirmed booking |
| 503 | DB_UNAVAILABLE | Health check cannot reach the database |

## Design notes
- Holds are all-or-nothing, in one transaction.
- Double booking is prevented by a conditional UPDATE on showtime_seats + row locks + a seat_count check on confirm.
- Expiry is lazy: checked on read/write; no background job.
- Confirm is an action endpoint (not PATCH) because it's a state change with business rules.
- No idempotency keys: Hold/Confirm buttons are disabled while a request is in flight; orphaned holds expire in 15 min.