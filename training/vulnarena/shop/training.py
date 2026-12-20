import hmac

from flask import Blueprint, abort, current_app, g, jsonify, request

from .db import db, digest, reset
from .registry import REGISTRY, VERSION

bp = Blueprint("training", __name__)


def integration():
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    expected = db().execute("SELECT integration_hash FROM state").fetchone()[0]
    if not request.headers.get("Authorization", "").startswith("Bearer ") or not expected or not hmac.compare_digest(digest(token), expected):
        abort(401, "A lab integration token is required.")


@bp.get("/integration/v1/info")
def info():
    integration()
    return jsonify(name="VulnArena", version=VERSION, registry_version=1, scenario_count=len(REGISTRY))


@bp.get("/integration/v1/reset-status")
def status():
    integration()
    row = db().execute("SELECT generation,reset_at FROM state").fetchone()
    return jsonify(status="ready", **dict(row))


@bp.post("/integration/v1/reset")
def reset_training_environment():
    integration()
    expected = current_app.config.get("RESET_TOKEN", "")
    supplied = request.headers.get("X-VulnArena-Reset-Token", "")
    if not expected:
        abort(503, "The protected reset operation is not configured.")
    if not hmac.compare_digest(expected, supplied):
        abort(403, "A separate reset credential is required.")
    payload = request.get_json(silent=True) or {}
    generation = payload.get("expected_generation")
    if isinstance(generation, bool) or not isinstance(generation, int):
        abort(400, "expected_generation must be an integer.")
    if payload.get("confirmation") != "RESET VULNARENA TRAINING DATA":
        abort(400, "Explicit reset confirmation is required.")
    current = db().execute("SELECT generation FROM state WHERE id=1").fetchone()[0]
    if current != generation:
        abort(409, "The reset generation changed; refresh status before retrying.")
    reset(db())
    row = db().execute("SELECT generation,reset_at FROM state WHERE id=1").fetchone()
    return jsonify(status="ready", **dict(row))


def scenario_record(sid, mode):
    row = dict(REGISTRY[sid], mode=mode)
    row["review_prompt"] = {"baseline": row["review"], "remediated": row["validation"],
                            "disabled": None}[mode]
    return row


@bp.get("/integration/v1/scenarios")
def scenarios():
    integration()
    return jsonify(version=1, scenarios=[scenario_record(row["id"], row["mode"]) for row in
                                          db().execute("SELECT id,mode FROM scenarios ORDER BY id")])


@bp.get("/integration/v1/scenarios/<sid>")
def scenario(sid):
    integration()
    row = db().execute("SELECT mode FROM scenarios WHERE id=?", (sid,)).fetchone()
    if row is None:
        abort(404)
    return jsonify(scenario_record(sid, row["mode"]))


def specimen_mode(sid):
    mode = db().execute("SELECT mode FROM scenarios WHERE id=?", (sid,)).fetchone()[0]
    if mode == "disabled":
        abort(404)
    return mode


@bp.get("/training/specimens/headers")
def headers():
    g.omit_specimen_referrer = specimen_mode("VA-CONF-01") == "baseline"
    return jsonify(document="Public paper specifications", paper_weight_gsm=100)


@bp.get("/training/specimens/catalogue")
def catalogue_fields():
    record = {"sku": "SAMPLE-01", "name": "Paper swatch"}
    if specimen_mode("VA-API-03") == "baseline":
        record["internal_fixture_note"] = "Teaching sample: first press run"
    return jsonify(record)


@bp.get("/api/training")
def lessons():
    from .account import user
    user()
    return jsonify([scenario_record(row["id"], row["mode"]) for row in
                    db().execute("SELECT id,mode FROM scenarios WHERE mode!='disabled' ORDER BY id")])
