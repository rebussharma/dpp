# Movie Seat Booking - Databricks prototype

## ALWAYS Read first
docs/assumptions.md, docs/data-model.md, docs/api.md, docs/architecture.md are the source of truth.
If code and docs disagree, stop and ask - don't silently change either.

## Locked decisions
- Databricks App: React frontend built and served by a Flask backend.
- Lakebase Postgres holds ALL 7 tables (source of truth). App connects via its service principal;
- Databricks CLI profile: lakebase
  - lakebase project: movie-booking-dpp
    - database: databricks_postgres
  OAuth tokens expire (usaully in 1 hour), so the connection must refresh them.
- Never run sql against lakebase, give me the command instead.
- Delta is for analytics only: a Lakeflow job snapshots Lakebase -> bronze -> silver -> gold.showtime_occupancy.
- Deployed with Databricks Asset Bundles (databricks.yml).
- Guest checkout. No users table, no auth, no payments, no pricing, no seat types. All times UTC.
- Holds: one transaction = insert HELD booking + single conditional UPDATE on showtime_seats
  (AVAILABLE, or HELD with held_until <= now()). All-or-nothing; return 409 if any seat fails.
- Disable action buttons (Hold, Confirm, Release) while their request is in progress.
- Confirm is an action endpoint: POST /api/bookings/{id}/confirm.

## Code rules
- Raw parameterized SQL via psycopg. No ORM.
- Schema changes go in numbered files: migrations/001_init.sql, 002_..., never edit applied ones.
- Small diffs, one feature slice at a time. Explain schema or API changes before making them.
- Only use Databricks SDK/CLI/API calls you can verify in docs or the AI Dev Kit. If unsure, say so.
- Tests: pytest for booking logic; ruff for lint/format.
- Don't add features outside docs/assumptions.md scope.
- Confirm: lock booking (FOR UPDATE), check key; if already CONFIRMED, return the saved response.
  Otherwise require status HELD and not expired, update seats
  WHERE booking_id = X AND status = 'HELD' AND held_until > now(); rowcount must equal
  seat_count, else rollback + 409.
- Release: lock booking, check key; RELEASED -> 204, CONFIRMED -> 409 INVALID_STATE. Otherwise (HELD, even if expired)
  mark RELEASED and only free seats WHERE booking_id = X AND status = 'HELD'.

# build updates
- migration already applied, schema changes go in 002_*.sql