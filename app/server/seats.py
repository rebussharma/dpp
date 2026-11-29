"""Seat status as shown to users.

An expired hold is never stored (docs/data-model.md): it is a HELD row whose held_until has passed.
The rule matches the hold UPDATE (booking_sql.CLAIM_SEATS), which can take a HELD seat once
held_until <= now(), so a seat shown as AVAILABLE is one a hold could actually take. It is the
exact complement of confirm's held_until > now(): every hold is either confirmable or takeable.
"""

from datetime import datetime

AVAILABLE = "AVAILABLE"
HELD = "HELD"
BOOKED = "BOOKED"


def effective_status(status: str, held_until: datetime | None, now: datetime) -> str:
    if status == HELD and held_until is not None and held_until <= now:
        return AVAILABLE
    return status
