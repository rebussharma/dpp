from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from server import app as app_module
from server import db, queries
from server.app import create_app
from server.config import Config

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
STARTS = datetime(2026, 12, 26, 17, 0, tzinfo=UTC)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "_pool", None)
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)

    @contextmanager
    def fake_connection():
        yield object()

    monkeypatch.setattr(db, "connection", fake_connection)
    app = create_app(Config(endpoint_name=None, hold_minutes=15, pool_max_size=1))
    return app.test_client()


def seat_map_fakes(monkeypatch, seat_rows, header=True):
    monkeypatch.setattr(
        queries,
        "get_showtime_header",
        lambda conn, sid: (
            {
                "showtime_id": sid,
                "movie": "RRR",
                "theater": "Grand Avenue Theater",
                "screen": "Screen 1",
                "starts_at": STARTS,
                "db_now": NOW,
            }
            if header
            else None
        ),
    )
    monkeypatch.setattr(queries, "list_showtime_seats", lambda conn, sid: seat_rows)


def test_seat_map_statuses_use_database_clock(client, monkeypatch):
    seat_map_fakes(
        monkeypatch,
        [
            {"seat_id": 11, "seat_number": 1, "status": "AVAILABLE", "held_until": None},
            {"seat_id": 12, "seat_number": 2, "status": "BOOKED", "held_until": None},
            {
                "seat_id": 13,
                "seat_number": 3,
                "status": "HELD",
                "held_until": NOW + timedelta(minutes=5),
            },
            {
                "seat_id": 14,
                "seat_number": 4,
                "status": "HELD",
                "held_until": NOW - timedelta(minutes=5),
            },
        ],
    )
    res = client.get("/api/showtimes/7/seats")
    assert res.status_code == 200
    body = res.get_json()
    assert body["showtime_id"] == 7
    assert body["starts_at"] == "2026-12-26T17:00:00Z"
    assert [s["status"] for s in body["seats"]] == ["AVAILABLE", "BOOKED", "HELD", "AVAILABLE"]


def test_seat_map_exposes_only_documented_fields(client, monkeypatch):
    row = {"seat_id": 11, "seat_number": 1, "status": "HELD", "held_until": NOW}
    # Even if a query ever returned these, the response must not.
    row |= {"booking_id": "secret-booking", "reservation_key": "secret-key"}
    seat_map_fakes(monkeypatch, [row])
    body = client.get("/api/showtimes/7/seats").get_json()
    assert set(body) == {"showtime_id", "movie", "theater", "screen", "starts_at", "seats"}
    assert set(body["seats"][0]) == {"seat_id", "seat_number", "status"}
    assert "secret" not in client.get("/api/showtimes/7/seats").get_data(as_text=True)
    assert "db_now" not in body


def test_seat_map_unknown_showtime_is_404(client, monkeypatch):
    seat_map_fakes(monkeypatch, [], header=False)
    res = client.get("/api/showtimes/999/seats")
    assert res.status_code == 404
    assert res.get_json()["error"] == "NOT_FOUND"


def test_seat_map_non_numeric_id_is_json_404(client):
    res = client.get("/api/showtimes/abc/seats")
    assert res.status_code == 404
    assert res.get_json()["error"] == "NOT_FOUND"


def test_catalog_returns_all_lists_and_formats_utc(client, monkeypatch):
    monkeypatch.setattr(
        queries,
        "get_catalog",
        lambda conn: {
            "movies": [{"movie_id": 1, "title": "RRR"}],
            "theaters": [{"theater_id": 1, "name": "Grand Avenue Theater", "city": "Austin"}],
            "screens": [{"screen_id": 3, "theater_id": 1, "name": "Screen 1"}],
            "showtimes": [{"showtime_id": 5, "movie_id": 1, "screen_id": 3, "starts_at": STARTS}],
        },
    )
    res = client.get("/api/catalog")
    assert res.status_code == 200
    body = res.get_json()
    assert set(body) == {"movies", "theaters", "screens", "showtimes"}
    assert body["showtimes"] == [
        {"showtime_id": 5, "movie_id": 1, "screen_id": 3, "starts_at": "2026-12-26T17:00:00Z"}
    ]
