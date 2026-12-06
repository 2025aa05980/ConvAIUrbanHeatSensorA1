"""Flask application factory, web chat and JSON API.

Start with:  python -m src.app
"""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import config, nlu
from .dialogue_manager import DialogueManager
from .repository import Repository


def create_app(data_dir: Path | str = config.DATA_DIR) -> Flask:
    app = Flask(__name__, template_folder=str(config.BASE_DIR / "templates"),
                static_folder=str(config.BASE_DIR / "static"))
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    repo = Repository(data_dir)
    manager = DialogueManager(repo)
    if config.USE_LLM and not nlu.warm_up():
        app.logger.warning("LLM warm-up failed; NLU will fall back to regex.")
    app.extensions["repo"], app.extensions["dialogue"] = repo, manager

    def chat_turn():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get("message"), str):
            return jsonify(error="Send a JSON object with a string field 'message'.",
                           status="FAILED"), 400
        session_id = payload.get("session_id")
        if session_id is not None and not isinstance(session_id, str):
            return jsonify(error="'session_id' must be a string.", status="FAILED"), 400
        return jsonify(manager.handle(payload["message"], session_id))

    @app.get("/")
    @app.get("/chat")
    def index():
        return render_template("chat.html")

    app.add_url_rule("/chat", "chat_post", chat_turn, methods=["POST"])
    app.add_url_rule("/api/chat", "api_chat", chat_turn, methods=["POST"])

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", synthetic_data=True, sensors=len(repo.sensors),
                       reference_time=repo.reference_time.isoformat())

    @app.get("/api/sensors")
    def sensors():
        zone = request.args.get("zone")
        if zone and zone not in repo.zones():
            return jsonify(error=f"Unknown zone {zone}", status="FAILED"), 404
        rows = [{k: v for k, v in s.items() if k != "baseline_profile_c"}
                for s in repo.list_sensors(zone)]
        return jsonify(status="SUCCEEDED", count=len(rows), sensors=rows)

    @app.errorhandler(Exception)
    def handle_error(exc):
        if isinstance(exc, HTTPException):
            return jsonify(error=exc.description, status="FAILED"), exc.code
        app.logger.exception("Unhandled error")
        return jsonify(error="Internal error; the operation did not complete.", status="FAILED"), 500

    return app


def main() -> None:
    app = create_app()
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")), debug=False)


if __name__ == "__main__":
    main()
