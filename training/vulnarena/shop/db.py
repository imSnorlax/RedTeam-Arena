import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app, g

from .registry import REGISTRY

INVENTORY = [
    ("Ridge notebook", "Field notes", "Dot-grid pages, thread-sewn binding and a moss cover.", 1800, 30, "moss"),
    ("Signal index cards", "Desk tools", "A set of 60 ruled cards for observations and quick sketches.", 950, 45, "clay"),
    ("Tide weekly planner", "Planners", "An undated, lay-flat planner with a full week on each spread.", 2400, 18, "blue"),
    ("Ochre pocket journal", "Field notes", "A pocket-sized plain-paper journal with a linen spine.", 1200, 26, "sand"),
]


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def db():
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        g.db = conn
    return g.db


def reset(conn):
    # Caller owns BEGIN IMMEDIATE. All shop rows, stock and scenario settings
    # change together. The read-only integration credential survives the reset.
    for table in ("lines", "orders", "cart", "sessions", "users", "products", "limits", "scenarios"):
        conn.execute(f"DELETE FROM {table}")
    conn.executemany("INSERT INTO products(name,category,description,cents,stock,colour) VALUES(?,?,?,?,?,?)", INVENTORY)
    conn.executemany("INSERT INTO scenarios VALUES(?, 'baseline')", [(key,) for key in REGISTRY])
    conn.execute("""INSERT INTO state(id,generation,reset_at) VALUES(1,1,?)
                    ON CONFLICT(id) DO UPDATE SET generation=generation+1,reset_at=excluded.reset_at""", (utcnow(),))


def initialise():
    conn = db()
    conn.executescript(Path(__file__).with_name("schema.sql").read_text())
    conn.execute("BEGIN IMMEDIATE")
    if not conn.execute("SELECT 1 FROM state").fetchone():
        reset(conn)
    conn.commit()


def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def rows(sql, params=()):
    return [dict(row) for row in db().execute(sql, params)]
