from datetime import UTC, datetime, timedelta, timezone

import pytest

from server.seats import AVAILABLE, BOOKED, HELD, effective_status

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("status", "held_until", "expected"),
    [
        (AVAILABLE, None, AVAILABLE),
        (BOOKED, None, BOOKED),
        (HELD, NOW + timedelta(minutes=10), HELD),
        (HELD, NOW - timedelta(seconds=1), AVAILABLE),
        # Same boundary as the hold UPDATE (held_until < now()): not yet takeable, so still HELD.
        (HELD, NOW, HELD),
    ],
    ids=["available", "booked", "active-hold", "expired-hold", "expires-exactly-now"],
)
def test_effective_status(status, held_until, expected):
    assert effective_status(status, held_until, NOW) == expected


def test_booked_is_never_reopened_by_a_stale_held_until():
    # The schema forbids this row, but the display rule must not depend on that.
    assert effective_status(BOOKED, NOW - timedelta(hours=1), NOW) == BOOKED


def test_expiry_compares_instants_not_wall_clock():
    # 08:30 at UTC-6 is 14:30 UTC: later than 12:00 UTC even though the wall clock reads earlier.
    held_until = datetime(2026, 12, 26, 8, 30, tzinfo=timezone(timedelta(hours=-6)))
    assert effective_status(HELD, held_until, NOW) == HELD
