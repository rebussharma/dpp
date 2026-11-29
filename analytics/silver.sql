-- Task 2 of analytics_snapshot: overwrite silver with this run's bronze snapshot, cleaned and typed.
-- Reads only rows WHERE snapshot_at = :snapshot_at, so silver always matches exactly one run.
--
-- Cleaning: explicit casts, trimmed text, upper-cased status values, rows missing a key dropped.
-- Expiry is derived, like the app does it: a HELD booking/seat is expired once its deadline is
-- <= snapshot_at. silver.showtime_seats.effective_status shows an expired hold as AVAILABLE.

SET TIME ZONE 'UTC';

INSERT OVERWRITE cinema_analytics.silver.movies
SELECT CAST(movie_id AS BIGINT), trim(title), snapshot_at
FROM cinema_analytics.bronze.movies
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND movie_id IS NOT NULL AND title IS NOT NULL;

INSERT OVERWRITE cinema_analytics.silver.theaters
SELECT CAST(theater_id AS BIGINT), trim(name), trim(city), snapshot_at
FROM cinema_analytics.bronze.theaters
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND theater_id IS NOT NULL AND name IS NOT NULL AND city IS NOT NULL;

INSERT OVERWRITE cinema_analytics.silver.screens
SELECT CAST(screen_id AS BIGINT), CAST(theater_id AS BIGINT), trim(name), snapshot_at
FROM cinema_analytics.bronze.screens
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND screen_id IS NOT NULL AND theater_id IS NOT NULL AND name IS NOT NULL;

INSERT OVERWRITE cinema_analytics.silver.seats
SELECT CAST(seat_id AS BIGINT), CAST(screen_id AS BIGINT), CAST(seat_number AS INT), snapshot_at
FROM cinema_analytics.bronze.seats
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND seat_id IS NOT NULL AND screen_id IS NOT NULL AND seat_number IS NOT NULL;

INSERT OVERWRITE cinema_analytics.silver.showtimes
SELECT
  CAST(showtime_id AS BIGINT),
  CAST(movie_id AS BIGINT),
  CAST(screen_id AS BIGINT),
  CAST(starts_at AS TIMESTAMP),
  snapshot_at
FROM cinema_analytics.bronze.showtimes
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND showtime_id IS NOT NULL AND movie_id IS NOT NULL
  AND screen_id IS NOT NULL AND starts_at IS NOT NULL;

INSERT OVERWRITE cinema_analytics.silver.bookings
SELECT
  lower(trim(booking_id)),
  CAST(showtime_id AS BIGINT),
  upper(trim(status)),
  upper(trim(status)) = 'HELD' AND expires_at <= snapshot_at,
  CAST(expires_at AS TIMESTAMP),
  CAST(created_at AS TIMESTAMP),
  CAST(confirmed_at AS TIMESTAMP),
  CAST(seat_count AS INT),
  snapshot_at
FROM cinema_analytics.bronze.bookings
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND booking_id IS NOT NULL AND showtime_id IS NOT NULL
  AND upper(trim(status)) IN ('HELD', 'CONFIRMED', 'RELEASED');

INSERT OVERWRITE cinema_analytics.silver.showtime_seats
SELECT
  CAST(showtime_id AS BIGINT),
  CAST(seat_id AS BIGINT),
  upper(trim(status)),
  CASE
    WHEN upper(trim(status)) = 'HELD' AND held_until <= snapshot_at THEN 'AVAILABLE'
    ELSE upper(trim(status))
  END,
  lower(trim(booking_id)),
  CAST(held_until AS TIMESTAMP),
  CAST(updated_at AS TIMESTAMP),
  snapshot_at
FROM cinema_analytics.bronze.showtime_seats
WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  AND showtime_id IS NOT NULL AND seat_id IS NOT NULL
  AND upper(trim(status)) IN ('AVAILABLE', 'HELD', 'BOOKED');
