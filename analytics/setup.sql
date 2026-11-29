-- Analytics setup: catalog, schemas and Delta tables for the snapshot job.
-- Run ONCE in the Databricks SQL editor, as the user who deploys the bundle (the job runs as you).
-- Safe to re-run: everything is IF NOT EXISTS.
--
-- Source: the Lakebase database registered in Unity Catalog as movie_booking_lb (public.*).
-- Bronze never stores reservation_key, customer_name, customer_email or confirmation_code.
-- All timestamps are UTC instants (TIMESTAMP).

CREATE CATALOG IF NOT EXISTS cinema_analytics
  -- If the metastore has no default storage, uncomment and set a location:
  -- MANAGED LOCATION 's3://<bucket>/<path>'
  COMMENT 'Movie booking analytics: snapshots of Lakebase (bronze > silver > gold)';

CREATE SCHEMA IF NOT EXISTS cinema_analytics.bronze
  COMMENT 'Raw snapshots of the Lakebase tables, appended once per job run (no personal data)';
CREATE SCHEMA IF NOT EXISTS cinema_analytics.silver
  COMMENT 'Cleaned, typed copy of the latest snapshot (overwritten each run)';
CREATE SCHEMA IF NOT EXISTS cinema_analytics.gold
  COMMENT 'Reporting tables';

-- ---------------------------------------------------------------- bronze (append)

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.movies (
  movie_id    BIGINT,
  title       STRING,
  snapshot_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.theaters (
  theater_id  BIGINT,
  name        STRING,
  city        STRING,
  snapshot_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.screens (
  screen_id   BIGINT,
  theater_id  BIGINT,
  name        STRING,
  snapshot_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.seats (
  seat_id     BIGINT,
  screen_id   BIGINT,
  seat_number INT,
  snapshot_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.showtimes (
  showtime_id BIGINT,
  movie_id    BIGINT,
  screen_id   BIGINT,
  starts_at   TIMESTAMP,
  snapshot_at TIMESTAMP
);

-- No reservation_key, customer_name, customer_email or confirmation_code.
CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.bookings (
  booking_id   STRING,
  showtime_id  BIGINT,
  status       STRING,
  expires_at   TIMESTAMP,
  created_at   TIMESTAMP,
  confirmed_at TIMESTAMP,
  seat_count   INT,
  snapshot_at  TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cinema_analytics.bronze.showtime_seats (
  showtime_id BIGINT,
  seat_id     BIGINT,
  status      STRING,
  booking_id  STRING,
  held_until  TIMESTAMP,
  updated_at  TIMESTAMP,
  snapshot_at TIMESTAMP
);

-- ---------------------------------------------------------------- silver (overwrite)

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.movies (
  movie_id    BIGINT NOT NULL,
  title       STRING NOT NULL,
  snapshot_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.theaters (
  theater_id  BIGINT NOT NULL,
  name        STRING NOT NULL,
  city        STRING NOT NULL,
  snapshot_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.screens (
  screen_id   BIGINT NOT NULL,
  theater_id  BIGINT NOT NULL,
  name        STRING NOT NULL,
  snapshot_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.seats (
  seat_id     BIGINT NOT NULL,
  screen_id   BIGINT NOT NULL,
  seat_number INT NOT NULL,
  snapshot_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.showtimes (
  showtime_id BIGINT NOT NULL,
  movie_id    BIGINT NOT NULL,
  screen_id   BIGINT NOT NULL,
  starts_at   TIMESTAMP NOT NULL,
  snapshot_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.bookings (
  booking_id   STRING NOT NULL,
  showtime_id  BIGINT NOT NULL,
  status       STRING NOT NULL COMMENT 'HELD, CONFIRMED or RELEASED, as stored',
  is_expired   BOOLEAN NOT NULL COMMENT 'HELD and expires_at <= snapshot_at (derived, like the app)',
  expires_at   TIMESTAMP NOT NULL,
  created_at   TIMESTAMP NOT NULL,
  confirmed_at TIMESTAMP,
  seat_count   INT NOT NULL,
  snapshot_at  TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS cinema_analytics.silver.showtime_seats (
  showtime_id      BIGINT NOT NULL,
  seat_id          BIGINT NOT NULL,
  status           STRING NOT NULL COMMENT 'AVAILABLE, HELD or BOOKED, as stored',
  effective_status STRING NOT NULL COMMENT 'As the app shows it: an expired hold counts as AVAILABLE',
  booking_id       STRING,
  held_until       TIMESTAMP,
  updated_at       TIMESTAMP NOT NULL,
  snapshot_at      TIMESTAMP NOT NULL
);

-- ---------------------------------------------------------------- gold (append)

CREATE TABLE IF NOT EXISTS cinema_analytics.gold.showtime_occupancy (
  showtime_id  BIGINT NOT NULL,
  movie_title  STRING NOT NULL,
  theater_name STRING NOT NULL,
  city         STRING NOT NULL,
  starts_at    TIMESTAMP NOT NULL,
  seats_total  INT NOT NULL,
  seats_booked INT NOT NULL,
  seats_held   INT NOT NULL COMMENT 'Only unexpired holds: held_until > snapshot_at',
  fill_rate    DOUBLE COMMENT 'seats_booked / seats_total; NULL if the showtime has no seats',
  snapshot_at  TIMESTAMP NOT NULL
)
COMMENT 'One row per showtime per snapshot. For current state, use the latest snapshot_at.';
