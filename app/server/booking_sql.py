"""SQL for the hold, confirm and release transactions (CLAUDE.md, docs/api.md).

Every statement runs inside one transaction per request, at READ COMMITTED (the Postgres default).
now() is the transaction's start time, so all statements in one request agree on "now".

Concurrency rests on two Postgres behaviours:
- Row locks: an UPDATE or SELECT ... FOR UPDATE on a row another open transaction has updated
  or locked waits until that transaction commits or rolls back.
- Re-check after waiting: once the lock is free, Postgres re-evaluates the WHERE clause against
  the row's newest version and skips the row if it no longer matches. So a conditional UPDATE
  can never act on a seat state that changed while it waited.

Expiry boundary: a hold is confirmable while held_until > now() and takeable once
held_until <= now(). The two conditions are exact complements.
"""

# --- Hold ------------------------------------------------------------------------------------

# Creates the HELD booking, but only if the showtime hasn't started. The started check and the
# insert are one statement, so there is no gap between checking and inserting. If no row comes
# back, nothing was written; SHOWTIME_EXISTS then tells 404 (unknown) from 400 (started).
INSERT_HOLD_BOOKING = """
    INSERT INTO bookings (showtime_id, status, reservation_key, expires_at, seat_count)
    SELECT st.showtime_id, 'HELD', %(reservation_key)s,
           now() + make_interval(mins => %(hold_minutes)s), %(seat_count)s
    FROM showtimes st
    WHERE st.showtime_id = %(showtime_id)s
      AND st.starts_at > now()
    RETURNING booking_id, expires_at, now() AS server_now
"""

# Read-only lookup after INSERT_HOLD_BOOKING wrote nothing. Showtimes are never deleted, so
# there is nothing to race with.
SHOWTIME_EXISTS = "SELECT 1 FROM showtimes WHERE showtime_id = %(showtime_id)s"

# The one statement that takes seats. It claims a seat only if it is AVAILABLE or an expired
# hold. Two holds on the same seat queue on that seat's row lock; when the first commits, the
# second re-checks its WHERE against the now-HELD row, no longer matches, and skips it. The
# caller compares the returned rows with the number of seats requested and rolls back on any
# shortfall, so a hold is all-or-nothing. Seat IDs from another showtime never match either.
# Overlapping holds can lock rows in different orders and deadlock; Postgres aborts one of them,
# which the caller turns into the same 409.
CLAIM_SEATS = """
    UPDATE showtime_seats
    SET status = 'HELD',
        booking_id = %(booking_id)s,
        held_until = %(expires_at)s,
        updated_at = now()
    WHERE showtime_id = %(showtime_id)s
      AND seat_id = ANY(%(seat_ids)s::bigint[])
      AND (status = 'AVAILABLE' OR (status = 'HELD' AND held_until <= now()))
    RETURNING seat_id
"""

# --- Confirm and release ---------------------------------------------------------------------

# Locks the booking row before any state check. Confirm and release on the same booking queue
# here, so they can't interleave: whichever locks first finishes and commits, and the other then
# reads the new status (CONFIRMED or RELEASED) and acts on it. The reservation key is compared in
# Python afterwards, so an unknown booking (404) and a wrong key (403) stay distinguishable.
LOCK_BOOKING = """
    SELECT booking_id, status, reservation_key, seat_count, confirmation_code,
           expires_at <= now() AS expired
    FROM bookings
    WHERE booking_id = %(booking_id)s
    FOR UPDATE
"""

# Seats of an already-confirmed booking, to repeat the saved confirm response. The booking row
# is locked, and BOOKED seats never change again, so this read is stable.
BOOKED_SEAT_IDS = """
    SELECT seat_id
    FROM showtime_seats
    WHERE booking_id = %(booking_id)s AND status = 'BOOKED'
    ORDER BY seat_id
"""

# Turns this booking's live holds into bookings. It matches only rows still held by this booking
# and not expired. A concurrent hold can take a seat whose hold expires while this transaction
# runs (each transaction compares against its own start time); the seat's row lock orders the
# two. If the hold wins, the seat's booking_id changes, the re-check skips it, and the caller
# sees fewer rows than seat_count and rolls back. If confirm wins, the seat is BOOKED and the
# hold's re-check skips it. Either way a seat never ends up in two bookings.
BOOK_SEATS = """
    UPDATE showtime_seats
    SET status = 'BOOKED',
        held_until = NULL,
        updated_at = now()
    WHERE booking_id = %(booking_id)s
      AND status = 'HELD'
      AND held_until > now()
    RETURNING seat_id
"""

# Runs only after BOOK_SEATS booked every seat, while the booking row is still locked by
# LOCK_BOOKING. status = 'HELD' is a second guard; the lock already guarantees it.
MARK_CONFIRMED = """
    UPDATE bookings
    SET status = 'CONFIRMED',
        customer_name = %(customer_name)s,
        customer_email = %(customer_email)s,
        confirmation_code = %(confirmation_code)s,
        confirmed_at = now()
    WHERE booking_id = %(booking_id)s AND status = 'HELD'
"""

# Frees only seats this booking still holds. Seats from an expired hold that someone else has
# since taken have a different booking_id, so this can't touch them; that is why release does
# no count check. BOOKED seats are excluded by status. Concurrent holds on these seats wait on
# the row lock and, after the commit, see AVAILABLE rows they may claim.
FREE_SEATS = """
    UPDATE showtime_seats
    SET status = 'AVAILABLE',
        booking_id = NULL,
        held_until = NULL,
        updated_at = now()
    WHERE booking_id = %(booking_id)s AND status = 'HELD'
"""

# Runs while the booking row is still locked by LOCK_BOOKING, so nothing can confirm it in
# between. status = 'HELD' is a second guard.
MARK_RELEASED = """
    UPDATE bookings
    SET status = 'RELEASED'
    WHERE booking_id = %(booking_id)s AND status = 'HELD'
"""
