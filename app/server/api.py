from datetime import UTC, datetime

from flask import Blueprint, jsonify

from server import db, queries
from server.errors import ApiError, error_response
from server.seats import effective_status

api = Blueprint("api", __name__, url_prefix="/api")


def iso_utc(value: datetime) -> str:
    """ISO 8601 in UTC with a Z suffix (Flask's default JSON date format is RFC 822)."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


@api.get("/health")
def health():
    try:
        with db.connection() as conn:
            conn.execute("SELECT 1")
    except Exception:
        return error_response(503, "DB_UNAVAILABLE", "Database is not reachable")
    return jsonify(status="ok")


@api.get("/catalog")
def catalog():
    with db.connection() as conn:
        data = queries.get_catalog(conn)
    data["showtimes"] = [
        {**row, "starts_at": iso_utc(row["starts_at"])} for row in data["showtimes"]
    ]
    return jsonify(data)


@api.get("/showtimes/<int:showtime_id>/seats")
def seat_map(showtime_id: int):
    # All seats are compared against one db_now.
    with db.connection() as conn:
        header = queries.get_showtime_header(conn, showtime_id)
        if header is None:
            raise ApiError(404, "NOT_FOUND", f"Showtime {showtime_id} not found")
        seat_rows = queries.list_showtime_seats(conn, showtime_id)

    now = header.pop("db_now")
    seats = [
        {
            "seat_id": row["seat_id"],
            "seat_number": row["seat_number"],
            "status": effective_status(row["status"], row["held_until"], now),
        }
        for row in seat_rows
    ]
    return jsonify({**header, "starts_at": iso_utc(header["starts_at"]), "seats": seats})
