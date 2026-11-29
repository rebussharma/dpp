"""Request validation and response shape for hold/confirm/release. The database is faked;
the transactions themselves are tested against Postgres in test_bookings_db.py."""

from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

import pytest

from server import app as app_module
from server import bookings, db, queries
from server.app import create_app
from server.config import Config
from server.errors import ApiError

BOOKING = "0b7c6f3e-6a1f-4c55-9a43-6c2f5b8d9e10"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "_pool", None)
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)

    @contextmanager
    def fake_connection():
        yield object()

    monkeypatch.setattr(db, "connection", fake_connection)
    app = create_app(Config(endpoint_name=None, hold_minutes=7, pool_max_size=1))
    return app.test_client()


@pytest.fixture
def calls(monkeypatch):
    """Record what the routes pass to bookings.*, and return canned results."""
    seen = []

    def hold(conn, showtime_id, seat_ids, hold_minutes):
        seen.append(("hold", showtime_id, seat_ids, hold_minutes))
        return {
            "booking_id": BOOKING,
            "reservation_key": "k",
            "seat_ids": seat_ids,
            "expires_at": datetime(2026, 12, 26, 12, 7, tzinfo=UTC),
            "server_now": datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
        }

    def confirm(conn, booking_id, key, name, email):
        seen.append(("confirm", booking_id, key, name, email))
        return {"booking_id": str(booking_id), "confirmation_code": "C", "status": "CONFIRMED"}

    def release(conn, booking_id, key):
        seen.append(("release", booking_id, key))

    monkeypatch.setattr(bookings, "hold", hold)
    monkeypatch.setattr(bookings, "confirm", confirm)
    monkeypatch.setattr(bookings, "release", release)
    return seen


def test_hold_dedupes_seats_uses_configured_minutes_and_formats_utc(client, calls):
    res = client.post("/api/holds", json={"showtime_id": 3, "seat_ids": [5, 2, 5]})
    assert res.status_code == 201
    assert calls == [("hold", 3, [2, 5], 7)]
    body = res.get_json()
    assert body["expires_at"] == "2026-12-26T12:07:00Z"
    assert body["server_now"] == "2026-12-26T12:00:00Z"


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {"seat_ids": [1]},
        {"showtime_id": 0, "seat_ids": [1]},
        {"showtime_id": "3", "seat_ids": [1]},
        {"showtime_id": True, "seat_ids": [1]},
        {"showtime_id": 3},
        {"showtime_id": 3, "seat_ids": []},
        {"showtime_id": 3, "seat_ids": "1,2"},
        {"showtime_id": 3, "seat_ids": [1, -2]},
        {"showtime_id": 3, "seat_ids": [1.5]},
        {"showtime_id": 3, "seat_ids": list(range(1, 12))},
    ],
    ids=[
        "no-body",
        "not-object",
        "no-showtime",
        "zero-showtime",
        "string-showtime",
        "bool-showtime",
        "no-seats",
        "empty-seats",
        "string-seats",
        "negative-seat",
        "float-seat",
        "eleven-seats",
    ],
)
def test_hold_validation(client, calls, body):
    res = client.post("/api/holds", json=body)
    assert res.status_code == 400
    assert res.get_json()["error"] == "VALIDATION"
    assert calls == []


def test_hold_allows_ten_seats_even_with_duplicates(client, calls):
    seats = list(range(1, 11)) + [1, 2]
    assert client.post("/api/holds", json={"showtime_id": 3, "seat_ids": seats}).status_code == 201


def test_hold_conflict_is_json_409(client, monkeypatch):
    def taken(*args):
        raise ApiError(409, "SEAT_UNAVAILABLE", "taken")

    monkeypatch.setattr(bookings, "hold", taken)
    res = client.post("/api/holds", json={"showtime_id": 3, "seat_ids": [1]})
    assert res.status_code == 409
    assert res.get_json()["error"] == "SEAT_UNAVAILABLE"


def test_confirm_passes_key_and_trimmed_fields(client, calls):
    res = client.post(
        f"/api/bookings/{BOOKING}/confirm",
        json={"customer_name": "  Ada  ", "customer_email": " ada@example.com "},
        headers={"X-Reservation-Key": "secret"},
    )
    assert res.status_code == 200
    assert calls == [("confirm", UUID(BOOKING), "secret", "Ada", "ada@example.com")]


@pytest.mark.parametrize(
    "body",
    [
        None,
        {"customer_email": "a@b.co"},
        {"customer_name": "   ", "customer_email": "a@b.co"},
        {"customer_name": "x" * 201, "customer_email": "a@b.co"},
        {"customer_name": "Ada"},
        {"customer_name": "Ada", "customer_email": "not-an-email"},
        {"customer_name": "Ada", "customer_email": "a b@c.co"},
        {"customer_name": "Ada", "customer_email": 5},
    ],
    ids=["no-body", "no-name", "blank-name", "long-name", "no-email", "bad-email", "space", "num"],
)
def test_confirm_validation(client, calls, body):
    res = client.post(f"/api/bookings/{BOOKING}/confirm", json=body)
    assert res.status_code == 400
    assert calls == []


def test_release_passes_key_and_returns_204(client, calls):
    res = client.delete(f"/api/holds/{BOOKING}", headers={"X-Reservation-Key": "secret"})
    assert res.status_code == 204
    assert res.data == b""
    assert calls == [("release", UUID(BOOKING), "secret")]


def test_missing_key_reaches_the_transaction_as_none(client, calls):
    # The transaction decides 404 (unknown booking) before 403 (bad key).
    client.delete(f"/api/holds/{BOOKING}")
    assert calls == [("release", UUID(BOOKING), None)]


@pytest.mark.parametrize(
    ("method", "path"),
    [("delete", "/api/holds/not-a-uuid"), ("post", "/api/bookings/123/confirm")],
)
def test_malformed_booking_id_is_json_404(client, calls, method, path):
    res = getattr(client, method)(path, json={})
    assert res.status_code == 404
    assert res.get_json()["error"] == "NOT_FOUND"
    assert calls == []


def test_bookings_by_email_trims_and_formats_utc(client, monkeypatch):
    seen = []

    def fake(conn, email):
        seen.append(email)
        starts = datetime(2026, 12, 26, 17, 0, tzinfo=UTC)
        return [
            {
                "confirmation_code": "C",
                "movie": "RRR",
                "theater": "T",
                "starts_at": starts,
                "seats": [1, 2],
            }
        ]

    monkeypatch.setattr(queries, "list_bookings_by_email", fake)
    res = client.get("/api/bookings?email=%20ada@example.com%20")
    assert res.status_code == 200
    assert seen == ["ada@example.com"]
    assert res.get_json() == [
        {
            "confirmation_code": "C",
            "movie": "RRR",
            "theater": "T",
            "starts_at": "2026-12-26T17:00:00Z",
            "seats": [1, 2],
        }
    ]


@pytest.mark.parametrize("query", ["", "?email=", "?email=nope", f"?email={'a' * 250}@b.co"])
def test_bookings_by_email_validation(client, monkeypatch, query):
    monkeypatch.setattr(queries, "list_bookings_by_email", lambda *a: pytest.fail("queried"))
    res = client.get(f"/api/bookings{query}")
    assert res.status_code == 400
    assert res.get_json()["error"] == "VALIDATION"
