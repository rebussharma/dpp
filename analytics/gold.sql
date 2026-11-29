-- Task 3 of analytics_snapshot: append one row per showtime for this run to gold.showtime_occupancy.
-- Built from silver, filtered to this run's snapshot_at, so it never mixes two runs.
--
-- All three counts come from one table (showtime_seats), so they are consistent with each other.
--   seats_total  = the showtime's seat rows
--   seats_booked = BOOKED
--   seats_held   = HELD with held_until > snapshot_at (expired holds are not counted)
--   fill_rate    = seats_booked / seats_total (booked only; NULL if the showtime has no seats)
-- REPLACE WHERE makes a re-run of this task replace its own rows instead of duplicating them.

SET TIME ZONE 'UTC';

INSERT INTO cinema_analytics.gold.showtime_occupancy
REPLACE WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
SELECT
  st.showtime_id,
  m.title AS movie_title,
  t.name AS theater_name,
  t.city,
  st.starts_at,
  CAST(coalesce(c.seats_total, 0) AS INT) AS seats_total,
  CAST(coalesce(c.seats_booked, 0) AS INT) AS seats_booked,
  CAST(coalesce(c.seats_held, 0) AS INT) AS seats_held,
  try_divide(CAST(c.seats_booked AS DOUBLE), c.seats_total) AS fill_rate,
  st.snapshot_at
FROM cinema_analytics.silver.showtimes AS st
JOIN cinema_analytics.silver.movies AS m
  ON m.movie_id = st.movie_id AND m.snapshot_at = st.snapshot_at
JOIN cinema_analytics.silver.screens AS sc
  ON sc.screen_id = st.screen_id AND sc.snapshot_at = st.snapshot_at
JOIN cinema_analytics.silver.theaters AS t
  ON t.theater_id = sc.theater_id AND t.snapshot_at = st.snapshot_at
LEFT JOIN (
  SELECT
    showtime_id,
    count(*) AS seats_total,
    count_if(status = 'BOOKED') AS seats_booked,
    count_if(status = 'HELD' AND held_until > snapshot_at) AS seats_held
  FROM cinema_analytics.silver.showtime_seats
  WHERE snapshot_at = CAST(:snapshot_at AS TIMESTAMP)
  GROUP BY showtime_id
) AS c
  ON c.showtime_id = st.showtime_id
WHERE st.snapshot_at = CAST(:snapshot_at AS TIMESTAMP);
