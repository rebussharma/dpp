# Movie Seat Booking (Databricks prototype)

A guest-checkout movie seat booking app that runs as a Databricks App. Users browse movies and
showtimes, pick seats on a seat map, hold them for 15 minutes, and confirm with a name and email.

- **App:** React frontend, built and served by a Flask API (`/api`)
- **Database:** Lakebase Postgres holds all 7 tables; holds and confirms are transactional, so two
  people can't book the same seat
- **Analytics:** a Lakeflow job snapshots Lakebase into Delta (bronze > silver > `gold.showtime_occupancy`)
- **Deploy:** Databricks Asset Bundles ([databricks.yml](databricks.yml))

Design docs: [assumptions](docs/assumptions.md), [data model](docs/data-model.md), [API](docs/api.md),
[architecture](docs/architecture.md).

## Layout

| Path | What |
|---|---|
| `app/` | What gets deployed: `app.yaml`, `requirements.txt`, Flask code in `server/`, built frontend in `static/` |
| `frontend/` | React source (Vite); `npm run build` writes to `app/static/` |
| `migrations/` | Numbered schema files; never edit one that has been applied |
| `scripts/grants.sql` | Grants for the app's service principal |
| `tests/` | pytest |

## Local development

```
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
npm --prefix frontend install

.venv/bin/ruff check app tests && .venv/bin/pytest
```

Run the API against a database by setting the `PG*` variables in `.env`, then
`cd app && ../.venv/bin/flask --app "server.app:create_app()" run --port 8000`.
Run `npm --prefix frontend run dev` for the frontend; it forwards `/api` to port 8000.

## Deploy

CLI profile `lakebase`, Lakebase project `movie-booking-dpp`, database `databricks_postgres`.

1. **Schema (once):** run as the table owner.
   ```
   databricks psql -p lakebase --project movie-booking-dpp -- -d databricks_postgres -f migrations/001_init.sql
   ```
2. **Build the frontend:**
   ```
   npm --prefix frontend run build
   ```
3. **Deploy and start the app:**
   ```
   databricks bundle deploy -p lakebase
   databricks bundle run movie_booking -p lakebase
   ```
4. **Grants (after the first deploy):** the first deploy creates the app's service principal and its
   Postgres role. Look up its client ID and grant it table access:
   ```
   databricks apps get movie-booking-dpp -p lakebase -o json | grep service_principal_client_id
   databricks psql -p lakebase --project movie-booking-dpp -- -d databricks_postgres -v app_role=<client-id> -f scripts/grants.sql
   ```
5. **Check:** open the app URL. The page should show "Database: ok".

> **Note:**
> - Until step 4 runs, the app starts but `/api/health` returns 503 `DB_UNAVAILABLE`.
> - `app/static/` is gitignored but still deployed, through `sync.include` in `databricks.yml`. Rebuild the frontend before each deploy.
> - If the app crashes, run `databricks apps logs movie-booking-dpp -p lakebase`.

## Progress

| Step | Status |
|---|---|
| Design docs and review | Done |
| Schema (`001_init.sql`) applied to Lakebase | Done |
| Skeleton: bundle, Flask app with `/api/health`, React shell, token-refreshing DB pool | Done |
| First deploy | Fixed startup crash (`app.yaml` pointed gunicorn at a missing `app` module); redeploy pending |
| Seed data | Next |
| Read APIs + seat map UI | |
| Hold / confirm / release + concurrency tests | |
| Lakeflow snapshot job + `gold.showtime_occupancy` | |
| Dashboard (stretch) | |
