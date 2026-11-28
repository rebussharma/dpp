from flask import Blueprint, jsonify

from server import db
from server.errors import error_response

api = Blueprint("api", __name__, url_prefix="/api")


@api.get("/health")
def health():
    try:
        with db.connection() as conn:
            conn.execute("SELECT 1")
    except Exception:
        return error_response(503, "DB_UNAVAILABLE", "Database is not reachable")
    return jsonify(status="ok")
