"""A deadlock between overlapping holds must become 409, not 500. Real races rarely deadlock
(test_bookings_db.py didn't trigger one), so force it with a fake connection."""

from contextlib import contextmanager

import pytest
from psycopg import errors

from server import bookings
from server.errors import ApiError


class DeadlockingConnection:
    @contextmanager
    def transaction(self):
        yield

    def cursor(self, row_factory=None):
        conn = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                if "UPDATE showtime_seats" in sql:
                    raise errors.DeadlockDetected("deadlock detected")
                conn.inserted = True

            def fetchone(self):
                return {"booking_id": "b", "expires_at": None, "server_now": None}

        return Cursor()


def test_deadlock_on_claim_is_seat_unavailable():
    conn = DeadlockingConnection()
    with pytest.raises(ApiError) as err:
        bookings.hold(conn, 1, [1, 2], 15)
    assert (err.value.status, err.value.code) == (409, "SEAT_UNAVAILABLE")
    assert conn.inserted  # it got as far as the booking insert, then hit the seat UPDATE
