import os
from pathlib import Path

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

from .db import close_db, db, initialise
from . import account, store, training


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(DATABASE=os.environ.get("VULNARENA_DB", "/data/shop.sqlite"),
                      MAX_CONTENT_LENGTH=512 * 1024, TRUSTED_HOSTS=["vulnarena.localhost", "localhost", "127.0.0.1"],
                      RESET_TOKEN=os.environ.get("VULNARENA_RESET_TOKEN", ""))
    app.config.update(config or {})
    app.teardown_appcontext(close_db)
    with app.app_context():
        Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
        initialise()

    @app.before_request
    def begin():
        if request.routing_exception is not None:
            return
        # Flask validates the Host during routing. Reject foreign browser origins
        # and require a non-simple request for every action, including login.
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("Origin", request.host_url.rstrip("/")) != request.host_url.rstrip("/"):
                abort(403)
            if request.headers.get("X-VulnArena-Request") != "shop" or not request.is_json:
                abort(415, "Use the storefront JSON request format.")
            if not isinstance(request.get_json(), dict):
                abort(400, "Expected a JSON object.")
            account.limit_attempts()
            db().execute("BEGIN IMMEDIATE")
        else:
            db().execute("BEGIN")

    @app.after_request
    def finish(response):
        if "db" in g:
            if response.status_code < 400:
                g.db.commit()
            else:
                g.db.rollback()
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Referrer-Policy": "no-referrer",
                                 "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        if g.get("omit_specimen_referrer") and response.status_code == 200:
            del response.headers["Referrer-Policy"]
        return response

    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(error=exc.description), exc.code

    for blueprint in (account.bp, store.bp, training.bp):
        app.register_blueprint(blueprint)
    return app
