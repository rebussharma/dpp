"""Read queries. Raw parameterized SQL; rows come back as dicts."""

from psycopg import Connection
from psycopg.rows import dict_row


def get_showtime_header(conn: Connection, showtime_id: int) -> dict | None:
    """Showtime details plus the database clock, used to judge hold expiry."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT st.showtime_id, m.title AS movie, t.name AS theater, sc.name AS screen,
                   st.starts_at, now() AS db_now
            FROM showtimes st
            JOIN movies m ON m.movie_id = st.movie_id
            JOIN screens sc ON sc.screen_id = st.screen_id
            JOIN theaters t ON t.theater_id = sc.theater_id
            WHERE st.showtime_id = %(showtime_id)s
            """,
            {"showtime_id": showtime_id},
        )
        return cur.fetchone()


def list_showtime_seats(conn: Connection, showtime_id: int) -> list[dict]:
    """Raw seat rows. booking_id and reservation keys are deliberately not selected."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT se.seat_id, se.seat_number, ss.status, ss.held_until
            FROM showtime_seats ss
            JOIN seats se ON se.seat_id = ss.seat_id
            WHERE ss.showtime_id = %(showtime_id)s
            ORDER BY se.seat_number
            """,
            {"showtime_id": showtime_id},
        )
        return cur.fetchall()


def get_catalog(conn: Connection) -> dict[str, list[dict]]:
    """Everything the browse screens need, in one transaction (so one now()).

    Only upcoming showtimes: started ones can't be held or booked (docs/assumptions.md).
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT movie_id, title FROM movies ORDER BY title")
        movies = cur.fetchall()
        cur.execute("SELECT theater_id, name, city FROM theaters ORDER BY name, city")
        theaters = cur.fetchall()
        cur.execute("SELECT screen_id, theater_id, name FROM screens ORDER BY theater_id, name")
        screens = cur.fetchall()
        cur.execute(
            """
            SELECT showtime_id, movie_id, screen_id, starts_at
            FROM showtimes
            WHERE starts_at > now()
            ORDER BY starts_at, showtime_id
            """
        )
        showtimes = cur.fetchall()
    return {"movies": movies, "theaters": theaters, "screens": screens, "showtimes": showtimes}


def list_bookings_by_email(conn: Connection, email: str) -> list[dict]:
    """Confirmed bookings for an email (case-insensitive), with seat numbers, oldest show first.

    Held and released bookings are left out: only a confirmed booking has an email.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT b.confirmation_code, m.title AS movie, t.name AS theater, st.starts_at,
                   array_agg(se.seat_number ORDER BY se.seat_number) AS seats
            FROM bookings b
            JOIN showtimes st ON st.showtime_id = b.showtime_id
            JOIN movies m ON m.movie_id = st.movie_id
            JOIN screens sc ON sc.screen_id = st.screen_id
            JOIN theaters t ON t.theater_id = sc.theater_id
            JOIN showtime_seats ss ON ss.booking_id = b.booking_id AND ss.status = 'BOOKED'
            JOIN seats se ON se.seat_id = ss.seat_id
            WHERE b.status = 'CONFIRMED'
              AND lower(b.customer_email) = lower(%(email)s)
            GROUP BY b.booking_id, m.title, t.name, st.starts_at
            ORDER BY st.starts_at, b.confirmation_code
            """,
            {"email": email},
        )
        return cur.fetchall()
