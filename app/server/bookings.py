"""Hold, confirm and release. Each function is one transaction; raising ApiError rolls it back.

The SQL and why each statement is race-safe: server/booking_sql.py.
"""

import hmac
import secrets
from uuid import UUID

from psycopg import Connection, errors
from psycopg.rows import dict_row

from server import booking_sql as sql
from server.errors import ApiError

# No 0/O or 1/I, so codes are easy to read back.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 10


def hold(conn: Connection, showtime_id: int, seat_ids: list[int], hold_minutes: int) -> dict:
    """Hold all of `seat_ids` (already validated: 1-10 distinct) or none of them."""
    seat_ids = sorted(seat_ids)
    reservation_key = secrets.token_urlsafe(32)
    try:
        with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                sql.INSERT_HOLD_BOOKING,
                {
                    "showtime_id": showtime_id,
                    "reservation_key": reservation_key,
                    "hold_minutes": hold_minutes,
                    "seat_count": len(seat_ids),
                },
            )
            booking = cur.fetchone()
            if booking is None:
                cur.execute(sql.SHOWTIME_EXISTS, {"showtime_id": showtime_id})
                if cur.fetchone() is None:
                    raise ApiError(404, "NOT_FOUND", f"Showtime {showtime_id} not found")
                raise ApiError(400, "VALIDATION", "Showtime has already started")

            cur.execute(
                sql.CLAIM_SEATS,
                {
                    "booking_id": booking["booking_id"],
                    "expires_at": booking["expires_at"],
                    "showtime_id": showtime_id,
                    "seat_ids": seat_ids,
                },
            )
            claimed = sorted(row["seat_id"] for row in cur.fetchall())
            if claimed != seat_ids:
                raise _seat_unavailable()
    except errors.DeadlockDetected:
        # Another hold on overlapping seats; Postgres rolled this one back.
        raise _seat_unavailable() from None

    return {
        "booking_id": str(booking["booking_id"]),
        "reservation_key": reservation_key,
        "seat_ids": claimed,
        "expires_at": booking["expires_at"],
        "server_now": booking["server_now"],
    }


def confirm(
    conn: Connection,
    booking_id: UUID,
    reservation_key: str | None,
    customer_name: str,
    customer_email: str,
) -> dict:
    """Book a held booking's seats. Repeating a successful confirm returns the same response."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        booking = _lock_booking(cur, booking_id, reservation_key)

        if booking["status"] == "CONFIRMED":
            cur.execute(sql.BOOKED_SEAT_IDS, {"booking_id": booking_id})
            seat_ids = [row["seat_id"] for row in cur.fetchall()]
            return _confirmed(booking_id, booking["confirmation_code"], seat_ids)
        if booking["status"] == "RELEASED":
            raise ApiError(409, "INVALID_STATE", "Booking was released")
        if booking["expired"]:
            raise _hold_expired()

        cur.execute(sql.BOOK_SEATS, {"booking_id": booking_id})
        seat_ids = sorted(row["seat_id"] for row in cur.fetchall())
        if len(seat_ids) != booking["seat_count"]:
            raise _hold_expired()

        confirmation_code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
        cur.execute(
            sql.MARK_CONFIRMED,
            {
                "booking_id": booking_id,
                "customer_name": customer_name,
                "customer_email": customer_email,
                "confirmation_code": confirmation_code,
            },
        )
    return _confirmed(booking_id, confirmation_code, seat_ids)


def release(conn: Connection, booking_id: UUID, reservation_key: str | None) -> None:
    """Free a hold's seats, even if it has expired. Releasing twice is fine."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        booking = _lock_booking(cur, booking_id, reservation_key)
        if booking["status"] == "RELEASED":
            return
        if booking["status"] == "CONFIRMED":
            raise ApiError(409, "INVALID_STATE", "A confirmed booking can't be released")
        cur.execute(sql.FREE_SEATS, {"booking_id": booking_id})
        cur.execute(sql.MARK_RELEASED, {"booking_id": booking_id})


def _lock_booking(cur, booking_id: UUID, reservation_key: str | None) -> dict:
    cur.execute(sql.LOCK_BOOKING, {"booking_id": booking_id})
    booking = cur.fetchone()
    if booking is None:
        raise ApiError(404, "NOT_FOUND", f"Booking {booking_id} not found")
    # Constant-time comparison, so response timing doesn't leak how much of a key matched.
    given = (reservation_key or "").encode()
    if not hmac.compare_digest(given, booking["reservation_key"].encode()):
        raise ApiError(403, "INVALID_KEY", "Missing or wrong reservation key")
    return booking


def _confirmed(booking_id: UUID, confirmation_code: str, seat_ids: list[int]) -> dict:
    return {
        "booking_id": str(booking_id),
        "confirmation_code": confirmation_code,
        "status": "CONFIRMED",
        "seat_ids": seat_ids,
    }


def _seat_unavailable() -> ApiError:
    return ApiError(409, "SEAT_UNAVAILABLE", "One or more seats are no longer available")


def _hold_expired() -> ApiError:
    return ApiError(409, "HOLD_EXPIRED", "The hold expired before it was confirmed")
