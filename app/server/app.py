from pathlib import Path

from flask import Flask, abort, send_from_directory

from server import db
from server.api import api
from server.config import Config
from server.errors import register_error_handlers

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app(config: Config | None = None) -> Flask:
    config = config or Config.from_env()
    app = Flask(__name__, static_folder=None)
    app.config["APP_CONFIG"] = config

    db.init_pool(config)
    app.register_blueprint(api)
    register_error_handlers(app)

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            abort(404)  # unknown API path: JSON 404, never index.html
        # Serve built React assets; any other non-API path gets index.html (client routing).
        if path and (STATIC_DIR / path).is_file():
            return send_from_directory(STATIC_DIR, path)
        if (STATIC_DIR / "index.html").is_file():
            return send_from_directory(STATIC_DIR, "index.html")
        return "Frontend not built. Run: npm --prefix frontend run build", 503

    return app
