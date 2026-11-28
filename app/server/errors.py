from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    """An error with a docs/api.md error code."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def error_response(status: int, code: str, message: str):
    return jsonify(error=code, message=message), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError):
        return error_response(err.status, err.code, err.message)

    @app.errorhandler(HTTPException)
    def handle_http_error(err: HTTPException):
        # Unknown /api paths return JSON; the SPA fallback handles everything else.
        if request.path.startswith("/api/"):
            codes = {400: "VALIDATION", 404: "NOT_FOUND"}
            code = codes.get(err.code, err.name.upper().replace(" ", "_"))
            return error_response(err.code or 500, code, err.description or err.name)
        return err

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        app.logger.exception("Unhandled error")
        return error_response(500, "INTERNAL", "Unexpected server error")
