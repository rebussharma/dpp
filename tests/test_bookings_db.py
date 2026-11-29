"""Hold/confirm/release against a real Postgres, including races between threads.

Skipped unless TEST_DATABASE_URL points at a throwaway local database whose name contains
"test". The schema in that database is dropped and rebuilt from migrations/001_init.sql.
Never point it at Lakebase.
"""

import os
import random
import threading
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import pytest

from server import bookings
from server.errors import ApiError

URL = os.environ.get("TEST_DATABASE_URL")
MIGRATION = Path(__file__).resolve().parent.parent / "migrations" / "001_init.sql"
HOLD_MINUTES = 15

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def _check_safe(url: str) -> None:
    parsed = urlparse(url)
    if "databricks" in url or "test" not in parsed.path:
        raise RuntimeError("TEST_DATABASE_URL must be a local database with 'test' in its name")


@pytest.fixture(scope="module")
def schema():
    _check_safe(URL)
    migration = "\n".join(
        line for line in MIGRATION.read_text().splitlines() if not line.startswith("\\")
    )
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute(migration)


@pytest.fixture
def data(schema):
    """One screen with 10 seats, an upcoming showtime, a started one and a second upcoming one."""
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE showtime_seats, bookings, showtimes, seats, screens, theaters, movies "
            "RESTART IDENTITY CASCADE"
        )
        conn.execute("INSERT INTO movies (title) VALUES ('RRR')")
        conn.execute("INSERT INTO theaters (name, city) VALUES ('Riverside Cinema', 'San Antonio')")
        conn.execute("INSERT INTO screens (theater_id, name) VALUES (1, 'Screen 1')")
        conn.execute(
            "INSERT INTO seats (screen_id, seat_number) SELECT 1, n FROM generate_series(1, 10) n"
        )
        conn.execute(
            """
            INSERT INTO showtimes (movie_id, screen_id, starts_at) VALUES
                (1, 1, now() + interval '1 day'),
                (1, 1, now() - interval '1 hour'),
                (1, 1, now() + interval '2 days')
            """
        )
        conn.execute(
            "INSERT INTO showtime_seats (showtime_id, seat_id) "
            "SELECT st.showtime_id, se.seat_id FROM showtimes st CROSS JOIN seats se"
        )
    return {"upcoming": 1, "started": 2, "other": 3}


def connect():
    return psycopg.connect(URL)  # not autocommit, like the app's pool


def query(sql, params=None):
    with psycopg.connect(URL, autocommit=True) as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else None


def seat_states(showtime_id=1):
    rows = query(
        "SELECT seat_id, status, booking_id::text FROM showtime_seats "
        "WHERE showtime_id = %s ORDER BY seat_id",
        (showtime_id,),
    )
    return {seat: (status, booking) for seat, status, booking in rows}


def do_hold(seat_ids, showtime_id=1):
    with connect() as conn:
        return bookings.hold(conn, showtime_id, sorted(set(seat_ids)), HOLD_MINUTES)


def do_confirm(hold, key=None, name="Ada", email="ada@example.com"):
    with connect() as conn:
        return bookings.confirm(
            conn, hold["booking_id"], key or hold["reservation_key"], name, email
        )


def do_release(hold, key=None):
    with connect() as conn:
        bookings.release(conn, hold["booking_id"], key or hold["reservation_key"])


def expire(hold):
    """Move a hold's deadline into the past, on the booking and its seats."""
    query(
        "UPDATE bookings SET expires_at = now() - interval '1 second' WHERE booking_id = %s",
        (hold["booking_id"],),
    )
    query(
        "UPDATE showtime_seats SET held_until = now() - interval '1 second' "
        "WHERE booking_id = %s AND status = 'HELD'",
        (hold["booking_id"],),
    )


def raises(code, fn, *args, **kwargs):
    with pytest.raises(ApiError) as err:
        fn(*args, **kwargs)
    assert err.value.code == code, err.value.message
    return err.value


def booking_count():
    return query("SELECT count(*) FROM bookings")[0][0]


# --- Hold ------------------------------------------------------------------------------------


def test_hold_takes_all_seats(data):
    hold = do_hold([3, 1])
    assert hold["seat_ids"] == [1, 3]
    assert (hold["expires_at"] - hold["server_now"]).total_seconds() == HOLD_MINUTES * 60
    states = seat_states()
    assert states[1] == states[3] == ("HELD", hold["booking_id"])
    assert states[2] == ("AVAILABLE", None)
    assert query("SELECT status, seat_count FROM bookings") == [("HELD", 2)]


def test_hold_is_all_or_nothing(data):
    first = do_hold([2])
    raises("SEAT_UNAVAILABLE", do_hold, [1, 2, 3])
    states = seat_states()
    assert states[1] == ("AVAILABLE", None)
    assert states[3] == ("AVAILABLE", None)
    assert states[2] == ("HELD", first["booking_id"])
    assert booking_count() == 1  # the failed hold's booking was rolled back too


def test_hold_rejects_seat_from_another_showtime(data):
    # Seat 11 has no row in this showtime, so the conditional UPDATE matches only seat 1.
    raises("SEAT_UNAVAILABLE", do_hold, [1, 11])
    assert booking_count() == 0


def test_hold_unknown_showtime_is_404(data):
    raises("NOT_FOUND", do_hold, [1], showtime_id=999)


def test_hold_started_showtime_is_400(data):
    raises("VALIDATION", do_hold, [1], showtime_id=data["started"])
    assert booking_count() == 0


def test_same_seat_in_different_showtimes_is_independent(data):
    do_hold([1])
    do_hold([1], showtime_id=data["other"])


def test_expired_hold_can_be_taken(data):
    old = do_hold([1, 2])
    expire(old)
    new = do_hold([2, 3])
    states = seat_states()
    assert states[2] == ("HELD", new["booking_id"])
    assert states[1] == ("HELD", old["booking_id"])  # expired, but nobody took it


def test_hold_at_exact_expiry_instant_can_be_taken(data):
    old = do_hold([1])
    with connect() as conn:
        # Inside one transaction now() is fixed, so held_until = now() is exactly the boundary.
        conn.execute(
            "UPDATE showtime_seats SET held_until = now() WHERE booking_id = %s",
            (old["booking_id"],),
        )
        conn.execute(
            "UPDATE bookings SET expires_at = now() + interval '1 hour' WHERE booking_id = %s",
            (old["booking_id"],),
        )
        new = bookings.hold(conn, 1, [1], HOLD_MINUTES)
    assert seat_states()[1] == ("HELD", new["booking_id"])


def test_booked_seat_is_never_taken(data):
    do_confirm(do_hold([1]))
    raises("SEAT_UNAVAILABLE", do_hold, [1])


# --- Confirm ---------------------------------------------------------------------------------


def test_confirm_books_seats(data):
    hold = do_hold([1, 2])
    result = do_confirm(hold, name="Ada", email="ada@example.com")
    assert result["status"] == "CONFIRMED"
    assert result["seat_ids"] == [1, 2]
    assert len(result["confirmation_code"]) == 10
    rows = query(
        "SELECT status, held_until FROM showtime_seats WHERE booking_id = %s", (hold["booking_id"],)
    )
    assert rows == [("BOOKED", None), ("BOOKED", None)]
    booking = query(
        "SELECT status, customer_name, customer_email, confirmation_code, "
        "confirmed_at IS NOT NULL FROM bookings"
    )
    assert booking == [("CONFIRMED", "Ada", "ada@example.com", result["confirmation_code"], True)]


def test_confirm_twice_returns_the_saved_response(data):
    hold = do_hold([4, 2])
    first = do_confirm(hold)
    assert do_confirm(hold, name="Someone else", email="x@y.zz") == first
    assert query("SELECT customer_name FROM bookings") == [("Ada",)]


def test_confirm_wrong_or_missing_key_is_403(data):
    hold = do_hold([1])
    raises("INVALID_KEY", do_confirm, hold, key="wrong")
    with connect() as conn:
        raises("INVALID_KEY", bookings.confirm, conn, hold["booking_id"], None, "Ada", "a@b.co")
    assert seat_states()[1][0] == "HELD"


def test_confirm_unknown_booking_is_404(data):
    hold = do_hold([1])
    raises("NOT_FOUND", do_confirm, {**hold, "booking_id": "00000000-0000-0000-0000-000000000000"})


def test_confirm_expired_hold_is_409(data):
    hold = do_hold([1])
    expire(hold)
    raises("HOLD_EXPIRED", do_confirm, hold)
    assert query("SELECT status FROM bookings") == [("HELD",)]


def test_confirm_after_expired_seat_was_taken_is_409(data):
    old = do_hold([1, 2])
    expire(old)
    new = do_hold([2])
    raises("HOLD_EXPIRED", do_confirm, old)
    assert seat_states()[2] == ("HELD", new["booking_id"])


def test_confirm_rolls_back_if_any_seat_is_no_longer_held(data):
    # Booking not expired, but one seat's hold is: BOOK_SEATS returns fewer rows than seat_count.
    hold = do_hold([1, 2])
    query(
        "UPDATE showtime_seats SET held_until = now() - interval '1 second' "
        "WHERE booking_id = %s AND seat_id = 2",
        (hold["booking_id"],),
    )
    raises("HOLD_EXPIRED", do_confirm, hold)
    states = seat_states()
    assert states[1] == ("HELD", hold["booking_id"])  # seat 1 was rolled back, not booked
    assert query("SELECT status FROM bookings") == [("HELD",)]


def test_confirm_released_booking_is_409(data):
    hold = do_hold([1])
    do_release(hold)
    raises("INVALID_STATE", do_confirm, hold)


# --- Release ---------------------------------------------------------------------------------


def test_release_frees_seats(data):
    hold = do_hold([1, 2])
    do_release(hold)
    states = seat_states()
    assert states[1] == states[2] == ("AVAILABLE", None)
    assert query("SELECT status FROM bookings") == [("RELEASED",)]
    do_hold([1, 2])  # takeable again


def test_release_twice_is_fine(data):
    hold = do_hold([1])
    do_release(hold)
    do_release(hold)


def test_release_confirmed_booking_is_409(data):
    hold = do_hold([1])
    do_confirm(hold)
    raises("INVALID_STATE", do_release, hold)
    assert seat_states()[1][0] == "BOOKED"


def test_release_wrong_key_is_403(data):
    hold = do_hold([1])
    raises("INVALID_KEY", do_release, hold, key="wrong")
    assert seat_states()[1][0] == "HELD"


def test_release_expired_hold_leaves_retaken_seats_alone(data):
    old = do_hold([1, 2])
    expire(old)
    new = do_hold([2])
    do_release(old)
    states = seat_states()
    assert states[1] == ("AVAILABLE", None)
    assert states[2] == ("HELD", new["booking_id"])


# --- Races -----------------------------------------------------------------------------------


def run_together(fns):
    """Start every fn at the same moment on its own thread; return results or ApiErrors."""
    barrier = threading.Barrier(len(fns))
    results = [None] * len(fns)

    def worker(i, fn):
        barrier.wait()
        try:
            results[i] = fn()
        except ApiError as err:
            results[i] = err
        except Exception as err:  # anything else is a bug (a 500 in the app)
            results[i] = err

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_race_many_holds_on_one_seat_one_wins(data):
    results = run_together([lambda: do_hold([5])] * 20)
    wins = [r for r in results if isinstance(r, dict)]
    assert len(wins) == 1
    assert all(
        isinstance(r, ApiError) and r.code == "SEAT_UNAVAILABLE" for r in results if r not in wins
    )
    assert seat_states()[5] == ("HELD", wins[0]["booking_id"])
    assert booking_count() == 1


def test_race_overlapping_holds_never_share_a_seat(data):
    rng = random.Random(7)
    requests = [rng.sample(range(1, 11), rng.randint(1, 4)) for _ in range(30)]
    results = run_together([lambda s=s: do_hold(s) for s in requests])

    unexpected = [r for r in results if not isinstance(r, (dict, ApiError))]
    assert unexpected == []
    assert all(r.code == "SEAT_UNAVAILABLE" for r in results if isinstance(r, ApiError))

    wins = [r for r in results if isinstance(r, dict)]
    claimed = [seat for w in wins for seat in w["seat_ids"]]
    assert len(claimed) == len(set(claimed))  # no seat in two winning holds
    states = seat_states()
    for w in wins:
        assert all(states[s] == ("HELD", w["booking_id"]) for s in w["seat_ids"])
    assert booking_count() == len(wins)  # losers left no booking rows behind


def test_race_confirm_vs_release_one_wins(data):
    for seat in range(1, 11):
        hold = do_hold([seat])
        confirmed, released = run_together(
            [lambda h=hold: do_confirm(h), lambda h=hold: do_release(h)]
        )
        if isinstance(confirmed, dict):
            assert isinstance(released, ApiError) and released.code == "INVALID_STATE"
            assert seat_states()[seat][0] == "BOOKED"
        else:
            assert released is None
            assert isinstance(confirmed, ApiError) and confirmed.code == "INVALID_STATE"
            assert seat_states()[seat] == ("AVAILABLE", None)


def test_race_double_confirm_gives_one_code(data):
    hold = do_hold([1, 2])
    results = run_together([lambda: do_confirm(hold)] * 5)
    assert all(isinstance(r, dict) for r in results)
    assert len({r["confirmation_code"] for r in results}) == 1


# --- Lookup by email -------------------------------------------------------------------------


def lookup(email):
    from server import queries

    with connect() as conn:
        return queries.list_bookings_by_email(conn, email)


def test_lookup_returns_confirmed_bookings_only(data):
    do_confirm(do_hold([3, 1]), email="Ada@Example.com")
    do_confirm(do_hold([2], showtime_id=data["other"]), email="ada@example.com")
    do_hold([4])  # held, not confirmed
    released = do_hold([5])
    do_release(released)
    do_confirm(do_hold([6]), email="someone@else.com")

    rows = lookup("ADA@example.com")  # case-insensitive
    assert [(r["movie"], r["theater"], r["seats"]) for r in rows] == [
        ("RRR", "Riverside Cinema", [1, 3]),  # showtime 1 (tomorrow) before showtime 3
        ("RRR", "Riverside Cinema", [2]),
    ]
    assert all(len(r["confirmation_code"]) == 10 for r in rows)
    assert rows[0]["starts_at"] < rows[1]["starts_at"]
    assert lookup("nobody@example.com") == []
