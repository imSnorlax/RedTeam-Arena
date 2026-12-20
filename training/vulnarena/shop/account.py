import base64
import io
import re
import secrets
import sqlite3
import time

from flask import Blueprint, Response, abort, jsonify, request
from PIL import Image, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db, digest, rows

bp = Blueprint("account", __name__, url_prefix="/api")
COOKIE = "vulnarena_session"
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


def data(*keys):
    body = request.get_json()
    if set(body) != set(keys):
        abort(400, "Unexpected or missing fields.")
    return body


def string(value, low, high):
    if not isinstance(value, str) or not low <= len(value) <= high or not value.isprintable():
        abort(400, "Invalid text value.")
    return value


def email(value):
    value = string(value, 3, 254).strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        abort(400, "Invalid email address.")
    return value


def password(value):
    return string(value, 12, 128)


def limit_attempts():
    if request.endpoint not in {"account.login", "account.register", "account.recover"}:
        return
    # The local deployment serves a single lab. Count failed requests as well.
    window = int(time.time()) // 60
    count = db().execute("""INSERT INTO limits VALUES(?,?,1) ON CONFLICT(bucket) DO UPDATE SET
        attempts=CASE WHEN window=excluded.window THEN attempts+1 ELSE 1 END,
        window=excluded.window RETURNING attempts""", (request.endpoint, window)).fetchone()[0]
    if count > 15:
        abort(429, "Try again next minute.")


def user(admin=False):
    row = db().execute("""SELECT u.id,u.email,u.name,u.admin FROM users u JOIN sessions s ON s.user_id=u.id
        WHERE s.digest=? AND s.expires>? AND u.active=1""",
        (digest(request.cookies.get(COOKIE, "")), int(time.time()))).fetchone()
    if row is None:
        abort(401, "Please sign in.")
    if admin and not row["admin"]:
        abort(403)
    return row


@bp.post("/register")
def register():
    body = data("email", "password", "name")
    recovery = secrets.token_urlsafe(32)
    try:
        db().execute("INSERT INTO users(email,name,password_hash,recovery_hash) VALUES(?,?,?,?)",
            (email(body["email"]), string(body["name"], 1, 80), generate_password_hash(password(body["password"])), digest(recovery)))
    except sqlite3.IntegrityError:
        abort(409, "Account cannot be created.")
    return jsonify(recovery_code=recovery), 201


@bp.post("/login")
def login():
    body = data("email", "password")
    row = db().execute("SELECT id,password_hash,active FROM users WHERE email=?", (email(body["email"]),)).fetchone()
    matched = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password(body["password"]))
    if not matched or row is None or not row["active"]:
        abort(401, "Invalid credentials.")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db().execute("DELETE FROM sessions WHERE expires<=? OR digest=?", (now, digest(request.cookies.get(COOKIE, ""))))
    db().execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), row["id"], now+3600))
    response = jsonify(ok=True)
    response.set_cookie(COOKIE, token, httponly=True, samesite="Strict", max_age=3600, path="/api")
    return response


@bp.post("/logout")
def logout():
    data()
    db().execute("DELETE FROM sessions WHERE digest=?", (digest(request.cookies.get(COOKIE, "")),))
    response = jsonify(ok=True)
    response.delete_cookie(COOKIE, path="/api")
    return response


@bp.post("/recovery")
def recover():
    body = data("email", "recovery_code", "new_password")
    code = string(body["recovery_code"], 1, 128)
    row = db().execute("SELECT id FROM users WHERE email=? AND recovery_hash=? AND active=1",
                       (email(body["email"]), digest(code))).fetchone()
    if row is None:
        abort(403, "Recovery could not be completed.")
    replacement = secrets.token_urlsafe(32)
    db().execute("UPDATE users SET password_hash=?, recovery_hash=? WHERE id=?",
                 (generate_password_hash(password(body["new_password"])), digest(replacement), row["id"]))
    db().execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
    return jsonify(recovery_code=replacement)


@bp.route("/profile", methods=["GET", "PATCH"])
def profile():
    current = user()
    if request.method == "PATCH":
        db().execute("UPDATE users SET name=? WHERE id=?", (string(data("name")["name"], 1, 80), current["id"]))
        current = user()
    return jsonify(dict(current))


@bp.route("/profile/avatar", methods=["GET", "PUT"])
def avatar():
    uid = user()["id"]
    if request.method == "GET":
        blob = db().execute("SELECT avatar FROM users WHERE id=?", (uid,)).fetchone()[0]
        if blob is None:
            abort(404)
        return Response(blob, mimetype="image/png")
    encoded = string(data("image")["image"], 1, 450000)
    try:
        with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True)), formats=["PNG", "JPEG"]) as src:
            if src.width * src.height > 1024 * 1024:
                abort(400, "Image too large.")
            src.thumbnail((192, 192))
            clean = src.convert("RGB")
            clean.info.clear()
            output = io.BytesIO()
            clean.save(output, format="PNG")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        abort(400, "Use a valid PNG or JPEG image.")
    db().execute("UPDATE users SET avatar=? WHERE id=?", (output.getvalue(), uid))
    return jsonify(ok=True)


@bp.get("/admin")
def dashboard():
    user(admin=True)
    stats = db().execute("""SELECT (SELECT COUNT(*) FROM users) accounts, COUNT(*) orders,
                            COALESCE(SUM(total),0) revenue_cents FROM orders""").fetchone()
    return jsonify(stats=dict(stats), users=rows("SELECT id,email,name,active,admin FROM users ORDER BY id"))


@bp.patch("/admin/users/<int:uid>")
def manage(uid):
    user(admin=True)
    active = data("active")["active"]
    if type(active) is not bool:
        abort(400)
    row = db().execute("SELECT admin FROM users WHERE id=?", (uid,)).fetchone()
    if row is None:
        abort(404)
    if row["admin"]:
        abort(409, "Operator accounts are managed locally.")
    db().execute("UPDATE users SET active=? WHERE id=?", (active, uid))
    if not active:
        db().execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    return jsonify(ok=True)
