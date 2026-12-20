from uuid import UUID

from flask import Blueprint, abort, jsonify, render_template, request

from .account import data, user
from .db import db, rows, utcnow

bp = Blueprint("store", __name__)


def catalogue(query):
    if len(query) > 100:
        abort(400, "Search is limited to 100 characters.")
    if set(request.args) - {"q"} or len(request.args.getlist("q")) > 1:
        abort(400, "Supply one search string.")
    return rows("""SELECT id,name,category,description,cents,stock,colour FROM products
                   WHERE instr(lower(name || ' ' || category || ' ' || description),lower(?))>0 ORDER BY id""", (query,))


@bp.get("/")
def home():
    query = request.args.get("q", "")
    return render_template("store.html", products=catalogue(query), query=query)


@bp.get("/api/products")
def products():
    return jsonify(catalogue(request.args.get("q", "")))


def cart_lines(uid):
    return rows("""SELECT p.id,p.name,p.cents,c.quantity FROM cart c JOIN products p ON c.product_id=p.id
                   WHERE c.user_id=? ORDER BY p.id""", (uid,))


@bp.get("/api/cart")
def cart():
    items = cart_lines(user()["id"])
    return jsonify(items=items, total=sum(i["quantity"] * i["cents"] for i in items))


@bp.put("/api/cart/<int:pid>")
def set_quantity(pid):
    uid = user()["id"]
    quantity = data("quantity")["quantity"]
    if type(quantity) is not int or not 0 <= quantity <= 99:
        abort(400, "Quantity must be between 0 and 99.")
    row = db().execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()
    if row is None:
        abort(404)
    if quantity > row["stock"]:
        abort(409, "Insufficient stock.")
    if quantity == 0:
        db().execute("DELETE FROM cart WHERE user_id=? AND product_id=?", (uid, pid))
    else:
        db().execute("""INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id,product_id)
                        DO UPDATE SET quantity=excluded.quantity""", (uid, pid, quantity))
    return cart()


def order_record(uid, oid):
    record = db().execute("SELECT id,placed_at,total FROM orders WHERE user_id=? AND id=?", (uid, oid)).fetchone()
    if record is None:
        abort(404)
    return dict(record, items=rows("SELECT name,quantity,cents FROM lines WHERE order_id=? ORDER BY product_id", (oid,)))


@bp.get("/api/orders/<int:oid>")
def order(oid):
    return jsonify(order_record(user()["id"], oid))


@bp.route("/api/orders", methods=["GET", "POST"])
def orders():
    uid = user()["id"]
    if request.method == "GET":
        return jsonify(rows("SELECT id,placed_at,total FROM orders WHERE user_id=? ORDER BY id DESC", (uid,)))
    try:
        key = str(UUID(data("request_key")["request_key"]))
    except (AttributeError, TypeError, ValueError):
        abort(400, "Supply a UUID checkout key.")
    previous = db().execute("SELECT id FROM orders WHERE user_id=? AND request_key=?", (uid, key)).fetchone()
    if previous:
        return jsonify(order_record(uid, previous["id"]))
    items = cart_lines(uid)
    if not items:
        abort(409, "Cart is empty.")
    total = sum(i["cents"] * i["quantity"] for i in items)
    oid = db().execute("INSERT INTO orders(user_id,placed_at,total,request_key) VALUES(?,?,?,?)",
                       (uid, utcnow(), total, key)).lastrowid
    for item in items:
        result = db().execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?",
                              (item["quantity"], item["id"], item["quantity"]))
        if not result.rowcount:
            abort(409, "Stock changed. Update your cart.")
        db().execute("INSERT INTO lines VALUES(?,?,?,?,?)",
                     (oid, item["id"], item["name"], item["quantity"], item["cents"]))
    db().execute("DELETE FROM cart WHERE user_id=?", (uid,))
    return jsonify(order_record(uid, oid)), 201
