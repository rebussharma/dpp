import re
from datetime import UTC, datetime
from uuid import UUID

from flask import Blueprint, current_app, jsonify, request

from server import bookings, db, queries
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


@api.post("/holds")
def create_hold():
    body = _json_object()
    showtime_id = body.get("showtime_id")
    if not _is_positive_int(showtime_id):
        raise ApiError(400, "VALIDATION", "showtime_id must be a positive integer")
    seat_ids = body.get("seat_ids")
    if not isinstance(seat_ids, list) or not all(_is_positive_int(s) for s in seat_ids):
        raise ApiError(400, "VALIDATION", "seat_ids must be a list of positive integers")
    distinct = sorted(set(seat_ids))
    if not 1 <= len(distinct) <= MAX_SEATS:
        raise ApiError(400, "VALIDATION", f"Hold 1 to {MAX_SEATS} seats")

    hold_minutes = current_app.config["APP_CONFIG"].hold_minutes
    with db.connection() as conn:
        result = bookings.hold(conn, showtime_id, distinct, hold_minutes)
    result["expires_at"] = iso_utc(result["expires_at"])
    result["server_now"] = iso_utc(result["server_now"])
    return jsonify(result), 201


@api.delete("/holds/<booking_id>")
def release_hold(booking_id: str):
    with db.connection() as conn:
        bookings.release(conn, _booking_uuid(booking_id), request.headers.get("X-Reservation-Key"))
    return "", 204


@api.post("/bookings/<booking_id>/confirm")
def confirm_booking(booking_id: str):
    booking_uuid = _booking_uuid(booking_id)
    body = _json_object()
    name = body.get("customer_name")
    email = body.get("customer_email")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= MAX_NAME_LENGTH:
        raise ApiError(
            400, "VALIDATION", f"customer_name must be 1 to {MAX_NAME_LENGTH} characters"
        )
    if not isinstance(email, str) or len(email) > MAX_EMAIL_LENGTH or not EMAIL_RE.match(email):
        raise ApiError(400, "VALIDATION", "customer_email must be a valid email address")

    with db.connection() as conn:
        result = bookings.confirm(
            conn,
            booking_uuid,
            request.headers.get("X-Reservation-Key"),
            name.strip(),
            email.strip(),
        )
    return jsonify(result)


@api.get("/bookings")
def bookings_by_email():
    email = (request.args.get("email") or "").strip()
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_RE.match(email):
        raise ApiError(400, "VALIDATION", "email must be a valid email address")
    with db.connection() as conn:
        rows = queries.list_bookings_by_email(conn, email)
    return jsonify([{**row, "starts_at": iso_utc(row["starts_at"])} for row in rows])


MAX_SEATS = 10
MAX_NAME_LENGTH = 200
MAX_EMAIL_LENGTH = 254
# A sanity check, not RFC 5322: one @, no spaces, a dot in the domain.
EMAIL_RE = re.compile(r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")


def _json_object() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "VALIDATION", "Request body must be a JSON object")
    return body


def _booking_uuid(raw: str) -> UUID:
    # Parsed here, not with Flask's <uuid:> converter: a non-matching path would fall through to
    # the GET-only SPA route and come back as 405 instead of 404.
    try:
        return UUID(raw)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", f"Booking {raw} not found") from None


def _is_positive_int(value) -> bool:
    # bool is a subclass of int in Python; true/false are not IDs.
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1
