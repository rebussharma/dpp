# Architecture

## Overview
A databricks app serves the UI and API for a movie ticker booking applicaiton.
Lakebase postgres is the transactional source of truth and a scheduled lakeflow job takes snapshot into
the delta lake for analytics.
Unity Catalog governs the Delta tables and the registered Lakebase catalog; the app's own database access uses Postgres roles.
Everything is deployed with Databricks Asset Bundles.

## Diagram
![alt text](architecture.png)

## Components

| Component | Databricks service | Why |
|---|---|---|
| UI + API | Databricks Apps | Hosted, serverless, built-in OAuth, service principal for DB access |
| Transactional store | Lakebase Postgres | Row-level locking + constraints for seat contention; low-latency reads |
| Governance | Unity Catalog | Lakebase DB registered as a catalog; Delta tables governed alongside |
| Analytics pipeline | Lakeflow Jobs | Scheduled snapshot -> medallion layers |
| Analytical store | Delta Lake | Cheap large scans/aggregations, isolated from the app's DB |
| Dashboard (stretch) | AI/BI dashboard | Occupancy by showtime/theater |
| Deployment | Databricks Asset Bundles | App, job, and config as code |

## Booking flow
1. User browses movies -> showtimes -> seat map (reads from Lakebase).
2. Selects seats -> `POST /api/holds` -> one transaction: create HELD booking + conditional UPDATE on showtime_seats. All seats or none.
3. Enters name/email -> `POST /api/bookings/{id}/confirm` -> booking CONFIRMED, seats BOOKED, confirmation code returned.
4. Unconfirmed holds expire after 15 min and become available again.

## Analytics snapshot
A Lakeflow job (`analytics_snapshot` in `databricks.yml`) copies Lakebase into Delta. It reads the
Lakebase database through its Unity Catalog registration, `movie_booking_lb.public.*`, and writes to
the `cinema_analytics` catalog.

- **Schedule:** daily at 06:00 UTC; also run by hand with `databricks bundle run analytics_snapshot -p lakebase`.
- **Compute:** three SQL tasks on a serverless SQL warehouse (`warehouse_id` variable). SQL tasks need a serverless or pro warehouse.
- **Identity:** runs as the deployer. The app's service principal gets no new grants and never touches Delta.
- **One timestamp per run:** the job parameter `snapshot_at` (the run's start time) is passed to every task, so bronze, silver and gold rows of a run share it.

| Task | File | Write | What |
|---|---|---|---|
| bronze | `analytics/bronze.sql` | append | All 7 tables plus `snapshot_at`. Explicit column lists; never `reservation_key`, `customer_name`, `customer_email` or `confirmation_code` |
| silver | `analytics/silver.sql` | overwrite | This run's bronze rows, cast, trimmed and status-checked. Adds `bookings.is_expired` and `showtime_seats.effective_status` (an expired hold counts as AVAILABLE, as in the app) |
| gold | `analytics/gold.sql` | append | `gold.showtime_occupancy`: one row per showtime per run. `seats_held` counts only `held_until > snapshot_at`; `fill_rate` = booked / total |

- **Re-runs:** bronze and gold write with `INSERT INTO … REPLACE WHERE snapshot_at = …`, so repeating a run's task replaces its rows instead of duplicating them. `max_concurrent_runs: 1` stops a manual run overlapping the scheduled one.
- **Consistency:** the 7 bronze reads are separate queries, a few seconds apart. Gold's counts all come from `showtime_seats`, so they agree with each other.
- **Setup:** `analytics/setup.sql` (catalog, schemas, tables) is run once by hand in the SQL editor.

## Why Postgres as source of truth 
Delta is optimized for analytics; its optimistic concurrency works at the file/table level, not per row,
so it's the wrong tool for many users contending for the same seat. Lakebase gives row locks,
constraints, and foreign keys. Delta gets the data downstream for analytics, where it shines.