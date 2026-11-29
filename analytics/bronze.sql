-- Task 1 of analytics_snapshot: append a raw snapshot of all 7 Lakebase tables to bronze.
-- :snapshot_at is the job parameter (the run's start time), shared by all three tasks.
--
-- Columns are always listed explicitly, never SELECT *, so a column added in Lakebase later
-- (personal data included) cannot leak into Delta by accident.
-- Never copied: bookings.reservation_key, customer_name, customer_email, confirmation_code.
--
-- REPLACE WHERE instead of a plain INSERT: re-running this task for the same run replaces
-- that run's rows instead of adding duplicates.
-- The 7 reads are separate queries, so they can be a few seconds apart (not one instant).

SET TIME ZONE 'UTC';

INSERT INTO cinema_analytics.bronze.movies
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT movie_id, title, CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.movies;

INSERT INTO cinema_analytics.bronze.theaters
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT theater_id, name, city, CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.theaters;

INSERT INTO cinema_analytics.bronze.screens
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT screen_id, theater_id, name, CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.screens;

INSERT INTO cinema_analytics.bronze.seats
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT seat_id, screen_id, seat_number, CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.seats;

INSERT INTO cinema_analytics.bronze.showtimes
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT showtime_id, movie_id, screen_id, starts_at, CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.showtimes;

INSERT INTO cinema_analytics.bronze.bookings
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT
  CAST(booking_id AS STRING),
  showtime_id,
  status,
  expires_at,
  created_at,
  confirmed_at,
  seat_count,
  CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.bookings;

INSERT INTO cinema_analytics.bronze.showtime_seats
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT
  showtime_id,
  seat_id,
  status,
  CAST(booking_id AS STRING),
  held_until,
  updated_at,
  CAST(:snapshot_at AS TIMESTAMP)
FROM movie_booking_lb.public.showtime_seats;
