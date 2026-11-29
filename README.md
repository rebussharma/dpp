# Movie Seat Booking (Databricks prototype)

A guest-checkout movie seat booking app that runs as a Databricks App. You pick a movie, a
showtime and seats, hold them for 15 minutes, and confirm with a name and email. Two people can
never book the same seat. A daily job copies the data into Delta for occupancy analytics.

| Part | What | Where |
|---|---|---|
| App | React (Vite) frontend, built into `app/static/` and served by a Flask API under `/api` | [app/](app/), [frontend/](frontend/) |
| Database | Lakebase Postgres holds all 7 tables and is the source of truth | [migrations/](migrations/) |
| Analytics | A Lakeflow job snapshots Lakebase into Delta: bronze > silver > `gold.showtime_occupancy` | [analytics/](analytics/) |
| Deploy | Databricks Asset Bundles: the app, its Lakebase resource and the job | [databricks.yml](databricks.yml) |

The design docs are the source of truth:
- [assumptions](docs/assumptions.md): scope and booking rules
- [data model](docs/data-model.md): tables, constraints and the Delta layers
- [API](docs/api.md): endpoints, responses and error codes
- [architecture](docs/architecture.md): components, booking flow and the analytics job

## Contents
- [How booking works](#how-booking-works)
- [Repository layout](#repository-layout)
- [Local development](#local-development)
- [Deploy](#deploy)
- [Analytics](#analytics)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Progress](#progress)

## How booking works

1. **Browse.** The frontend loads `GET /api/catalog` once: movies, theaters, screens and upcoming
   showtimes. Choosing a movie or showtime happens in the browser with no further requests. Each
   step opens below the last on one page.
2. **Seat map.** `GET /api/showtimes/{id}/seats` is fetched fresh for every showtime and again
   after any 409. Each screen has 10 seats, shown as 2 rows of 5 under a curved screen.
3. **Hold** with `POST /api/holds`, for 1 to 10 seats. One transaction inserts a HELD booking and
   runs a single conditional `UPDATE` on `showtime_seats`. A seat can be taken if it is AVAILABLE,
   or HELD with `held_until <= now()`.
   - If the update claims fewer seats than requested, the whole transaction rolls back and the
     API returns 409 `SEAT_UNAVAILABLE`. Holds are all-or-nothing.
   - The response includes a `reservation_key`. Confirm and release need it in the
     `X-Reservation-Key` header.
4. **Confirm** with `POST /api/bookings/{id}/confirm`, sending a name and email.
   - It locks the booking (`FOR UPDATE`) and checks the key.
   - It books the seats only while the hold is still valid (`held_until > now()`). The number of
     updated rows must equal `seat_count`, otherwise the transaction rolls back and returns 409.
   - It returns a confirmation code. Confirming again returns the same response.
5. **Release** with `DELETE /api/holds/{id}`. It frees only the seats the hold still owns.
   Releasing an already released booking returns 204; releasing a confirmed one returns 409.
6. **Expiry is lazy.** An expired hold isn't stored or cleaned up by a job. It is treated as
   AVAILABLE whenever it is read or written.
7. **My bookings.** `GET /api/bookings?email=` lists confirmed bookings for an email.

**UI behavior:**
- Hold, Confirm and Release are disabled while their request runs.
- A spinner appears only if a request takes longer than about 300 ms.
- The hold countdown uses the server's clock.
- Leaving a seat map you hold seats on releases the hold.

Guest checkout only: no user accounts, payments, pricing or seat types. All times are UTC.

## Repository layout

| Path | What |
|---|---|
| `app/app.yaml` | How Databricks Apps starts the app: gunicorn with 2 workers × 4 threads; env vars `ENDPOINT_NAME` and `HOLD_MINUTES` |
| `app/server/` | The Flask code. See the table below |
| `app/static/` | The built frontend (gitignored, but still deployed) |
| `frontend/` | React source. `npm run build` writes to `app/static/`. Movie posters live in `frontend/assets/images/`, named after the movie title (e.g. `rrr.jpeg`) |
| `migrations/` | Numbered schema files. `001_init.sql` is applied; never edit an applied one, add `002_*.sql` instead |
| `scripts/seed.sql` | Seed data: 2 theaters, 2 screens each, 10 seats per screen, 3 movies, showtimes Dec 26–31, 2026 |
| `scripts/grants.sql` | Table grants for the app's service principal |
| `scripts/race_deployed.py` | Concurrent-hold race test against the deployed app |
| `analytics/` | SQL for the snapshot job: `setup.sql` (run once), then `bronze.sql`, `silver.sql`, `gold.sql` |
| `tests/` | pytest |
| `databricks.yml` | The bundle: app `movie_booking`, job `analytics_snapshot`, target `dev` (profile `lakebase`) |

The Flask modules in `app/server/`:

| Module | What |
|---|---|
| `app.py`, `config.py` | App factory and env config (`ENDPOINT_NAME`, `HOLD_MINUTES`, `DB_POOL_MAX_SIZE`) |
| `db.py` | psycopg connection pool. It gets a fresh Lakebase OAuth token for each new connection, because tokens expire after about an hour |
| `api.py` | Routes and input validation |
| `queries.py` | Read queries: catalog, seat map, bookings by email |
| `bookings.py`, `booking_sql.py` | The hold, confirm and release transactions. Each SQL statement has a comment explaining why it is race-safe |
| `seats.py`, `errors.py` | Seat status as the app shows it, and the JSON error format |

The code is raw parameterized SQL through psycopg, with no ORM.

## Local development

Requirements: Python 3.11+, Node.js and the Databricks CLI.

```
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
npm --prefix frontend install

.venv/bin/ruff check app tests && .venv/bin/pytest
```

### Run locally against Lakebase (as your own user)

The app connects as you, using your `lakebase` CLI login.

1. **Log in once** with `databricks auth login -p lakebase`. To check it worked, run
   `databricks current-user me -p lakebase`.
2. **Find the Lakebase host:**
   ```
   databricks postgres get-endpoint projects/movie-booking-dpp/branches/production/endpoints/primary -p lakebase -o json | grep '"host"'
   ```
3. **Fill in `.env`** at the repo root. It is gitignored, and `flask run` loads it. See
   `.env.example`.
   ```
   PGHOST=<host from step 2>
   PGPORT=5432
   PGDATABASE=databricks_postgres
   PGUSER=<your Databricks login email>
   PGSSLMODE=require
   DATABRICKS_CONFIG_PROFILE=lakebase
   ENDPOINT_NAME=projects/movie-booking-dpp/branches/production/endpoints/primary
   ```
   Leave out `PGPASSWORD`: when `ENDPOINT_NAME` is set, the app gets its own tokens.
4. **Terminal 1, the API:**
   ```
   cd app && ../.venv/bin/flask --app "server.app:create_app()" run --port 8000
   ```
   To check it: `curl localhost:8000/api/health` should return `{"status":"ok"}`.
5. **Terminal 2, the frontend:**
   ```
   npm --prefix frontend run dev
   ```
   Open http://localhost:5173. Vite forwards `/api` to port 8000.

Locally you connect as the project owner, so you can read and write every table, which the app's
service principal can't. Holds and bookings you make locally go into the same Lakebase database
the deployed app uses.

## Deploy

All commands use CLI profile `lakebase`, Lakebase project `movie-booking-dpp` and database
`databricks_postgres`.

1. **Schema (once).** Run it as the table owner:
   ```
   databricks psql -p lakebase --project movie-booking-dpp -- -d databricks_postgres -f migrations/001_init.sql
   ```
2. **Build the frontend.** Do this before every deploy:
   ```
   npm --prefix frontend run build
   ```
3. **Deploy and start the app.** The deploy also deploys the analytics job:
   ```
   databricks bundle deploy -p lakebase
   databricks bundle run movie_booking -p lakebase
   ```
4. **Grants (after the first deploy).** The first deploy creates the app's service principal and
   its Postgres role. Look up its client ID and grant it table access:
   ```
   databricks apps get movie-booking-dpp -p lakebase -o json | grep service_principal_client_id
   databricks psql -p lakebase --project movie-booking-dpp -- -d databricks_postgres -v app_role=<client-id> -f scripts/grants.sql
   ```
   The grants are: `USAGE` on the schema, `SELECT` on the reference tables, and `SELECT`,
   `INSERT` and `UPDATE` on `bookings` and `showtime_seats`.
5. **Check it.** `curl <app-url>/api/health` should return `{"status":"ok"}`, and the movie list
   should load.
6. **Seed data (once).** Showtimes are fixed on Dec 26–31, 2026 (UTC). Running it again by
   accident changes nothing.
   ```
   databricks psql -p lakebase --project movie-booking-dpp -- -d databricks_postgres -f scripts/seed.sql
   ```

**Notes:**
- Until step 4 runs, the app starts but `/api/health` returns 503 `DB_UNAVAILABLE`.
- `app/static/` is gitignored but still deployed, through `sync.include` in `databricks.yml`.
- To change the hold length, edit `HOLD_MINUTES` in `app/app.yaml` (e.g. `1` for a demo) and
  redeploy.

## Analytics

The `analytics_snapshot` job copies Lakebase into Delta in the `cinema_analytics` catalog. It
reads Lakebase through its Unity Catalog registration, `movie_booking_lb.public.*`.

| Layer | Write | What |
|---|---|---|
| `bronze.*` | append | All 7 tables, plus `snapshot_at`. Columns are listed explicitly. `reservation_key`, `customer_name`, `customer_email` and `confirmation_code` are never copied |
| `silver.*` | overwrite | The latest snapshot, cast, trimmed and status-checked. Adds `bookings.is_expired` and `showtime_seats.effective_status`, where an expired hold counts as AVAILABLE, as in the app |
| `gold.showtime_occupancy` | append | One row per showtime per run: `showtime_id`, `movie_title`, `theater_name`, `city`, `starts_at`, `seats_total`, `seats_booked`, `seats_held` (only holds with `held_until > snapshot_at`), `fill_rate` (booked / total), `snapshot_at` |

How the job runs:
- **Schedule:** daily at 06:00 UTC. It runs three SQL tasks in order on the Serverless Starter
  Warehouse (variable `warehouse_id`).
- **Identity:** it runs as the deployer, so the app gets no new grants.
- **One timestamp per run:** every task gets the same `snapshot_at`, the run's start time.
- **Re-runs:** bronze and gold write with `REPLACE WHERE snapshot_at = …`, so re-running a task
  doesn't duplicate rows.

Setup and first run:
1. **Check warehouse access (once).** In the SQL editor, on the Serverless Starter Warehouse:
   ```sql
   SELECT count(*) FROM movie_booking_lb.public.showtime_seats;
   ```
2. **Create the catalog, schemas and tables (once).** Run all of
   [analytics/setup.sql](analytics/setup.sql) in the SQL editor. If `CREATE CATALOG` fails because
   the metastore has no default storage, uncomment the `MANAGED LOCATION` line and set a path.
3. **Deploy** with `databricks bundle deploy -p lakebase`.
4. **Run it now** instead of waiting for the schedule:
   ```
   databricks bundle run analytics_snapshot -p lakebase
   ```
5. **Query the current occupancy** (the latest snapshot):
   ```sql
   SELECT * FROM cinema_analytics.gold.showtime_occupancy
   WHERE snapshot_at = (SELECT max(snapshot_at) FROM cinema_analytics.gold.showtime_occupancy)
   ORDER BY starts_at;
   ```

## Testing

| Test | Needs | Covers |
|---|---|---|
| `test_app.py`, `test_read_api.py`, `test_booking_api.py` | nothing | Routes, validation, response shapes (fake DB) |
| `test_seat_status.py` | nothing | Hold expiry boundary (`held_until <= now` is AVAILABLE) |
| `test_bookings_deadlock.py` | nothing | A Postgres deadlock becomes 409 `SEAT_UNAVAILABLE` |
| `test_bookings_db.py` | local Postgres | Every hold/confirm/release branch, concurrent hold races, bookings by email |

```
.venv/bin/ruff check app tests && .venv/bin/pytest
```

### Booking tests against a local Postgres

`test_bookings_db.py` is skipped unless `TEST_DATABASE_URL` is set. It drops and rebuilds the
`public` schema, so it refuses any URL that doesn't contain `test` or that contains
`databricks`. Use a throwaway local database, never Lakebase:
```
createdb booking_test
TEST_DATABASE_URL=postgresql://localhost/booking_test .venv/bin/pytest
```

### Race test against the deployed app

This fires concurrent holds through the public API (over the real network, through the gunicorn
workers, against Lakebase) and checks that no seat is ever held twice.
- It only holds and releases, never confirms, and releases everything it won.
- It authenticates with your `lakebase` CLI login (an OAuth bearer token). You need CAN USE on
  the app.
- It uses only the Python standard library, so it runs without the venv.

```
python3 scripts/race_deployed.py
python3 scripts/race_deployed.py --showtime 3 --threads 30 --rounds 3
```
Exit code 0 means passed, 1 means a check failed, and 2 means a setup problem (auth, or no free
seats).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/api/health` returns 503 `DB_UNAVAILABLE` after the first deploy | Run the grants (deploy step 4) |
| The app crashes or won't start | `databricks apps logs movie-booking-dpp -p lakebase` |
| The deployed UI is stale or blank | Rebuild the frontend (`npm --prefix frontend run build`), then deploy again |
| The race test exits with 2 and "redirected to login" | Your token was rejected. Run `databricks auth login -p lakebase` |
| `CREATE CATALOG` fails | Set `MANAGED LOCATION` in `analytics/setup.sql` |

## Progress

| Step | Status |
|---|---|
| Design docs and review | Done |
| Schema (`001_init.sql`) applied to Lakebase | Done |
| Skeleton: bundle, Flask app, React shell, token-refreshing DB pool | Done |
| Seed data | Done |
| `/api/catalog`, client-side browsing, seat map | Done |
| Hold / confirm / release API, concurrency tests, `GET /api/bookings?email=` | Done |
| Booking UI: countdown, guest form, confirmation, My bookings, single page, posters | Done |
| Race test against the deployed app | Done |
| Lakeflow snapshot job and `gold.showtime_occupancy` | Done |
| AI/BI dashboard on `gold.showtime_occupancy` | Stretch |

AI usage and the places I overrode the AI are logged in [AI_LOGS.md](AI_LOGS.md).
