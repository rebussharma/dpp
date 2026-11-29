-- Seed data for the prototype (docs/assumptions.md): 2 theaters, 2 screens each, 10 seats per
-- screen, 3 movies, 2 fixed showtimes per screen (Dec 26-31, 2026 UTC), and a showtime_seats row
-- for every showtime x seat. Run once, as the table owner. Every insert uses ON CONFLICT DO NOTHING,
-- so an accidental re-run changes nothing.
\set ON_ERROR_STOP on

BEGIN;

SET LOCAL search_path = public;

INSERT INTO movies (title) VALUES
    ('RRR'),
    ('Baahubali'),
    ('Eega')
ON CONFLICT (title) DO NOTHING;

INSERT INTO theaters (name, city) VALUES
    ('Riverside Cinema', 'San Antonio'),
    ('Grand Avenue Theater', 'Austin')
ON CONFLICT (name, city) DO NOTHING;

INSERT INTO screens (theater_id, name)
SELECT t.theater_id, s.name
FROM theaters t
CROSS JOIN (VALUES ('Screen 1'), ('Screen 2')) AS s (name)
WHERE (t.name, t.city) IN (('Riverside Cinema', 'San Antonio'), ('Grand Avenue Theater', 'Austin'))
ON CONFLICT (theater_id, name) DO NOTHING;

INSERT INTO seats (screen_id, seat_number)
SELECT sc.screen_id, n
FROM screens sc
CROSS JOIN generate_series(1, 10) AS n
ON CONFLICT (screen_id, seat_number) DO NOTHING;

INSERT INTO showtimes (movie_id, screen_id, starts_at)
SELECT m.movie_id, sc.screen_id, v.starts_at
FROM (VALUES
    ('Riverside Cinema',     'Screen 1', 'RRR', TIMESTAMPTZ '2026-12-26 17:00+00'),
    ('Riverside Cinema',     'Screen 1', 'Baahubali',         TIMESTAMPTZ '2026-12-26 21:00+00'),
    ('Riverside Cinema',     'Screen 2', 'Eega',  TIMESTAMPTZ '2026-12-27 18:00+00'),
    ('Riverside Cinema',     'Screen 2', 'RRR', TIMESTAMPTZ '2026-12-28 19:00+00'),
    ('Grand Avenue Theater', 'Screen 1', 'Baahubali',         TIMESTAMPTZ '2026-12-29 16:00+00'),
    ('Grand Avenue Theater', 'Screen 1', 'Eega',  TIMESTAMPTZ '2026-12-29 20:00+00'),
    ('Grand Avenue Theater', 'Screen 2', 'RRR', TIMESTAMPTZ '2026-12-30 18:00+00'),
    ('Grand Avenue Theater', 'Screen 2', 'Baahubali',         TIMESTAMPTZ '2026-12-31 20:00+00')
) AS v (theater, screen, title, starts_at)
JOIN theaters t ON t.name = v.theater
JOIN screens sc ON sc.theater_id = t.theater_id AND sc.name = v.screen
JOIN movies m ON m.title = v.title
ON CONFLICT (screen_id, starts_at) DO NOTHING;

-- Every seat on the showtime's screen, AVAILABLE by default.
INSERT INTO showtime_seats (showtime_id, seat_id)
SELECT st.showtime_id, se.seat_id
FROM showtimes st
JOIN seats se ON se.screen_id = st.screen_id
ON CONFLICT (showtime_id, seat_id) DO NOTHING;

COMMIT;

-- Expected: 3 | 2 | 4 | 40 | 8 | 80
SELECT
    (SELECT count(*) FROM movies) AS movies,
    (SELECT count(*) FROM theaters) AS theaters,
    (SELECT count(*) FROM screens) AS screens,
    (SELECT count(*) FROM seats) AS seats,
    (SELECT count(*) FROM showtimes) AS showtimes,
    (SELECT count(*) FROM showtime_seats) AS showtime_seats;
