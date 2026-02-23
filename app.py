from flask import Flask, request, jsonify, g
import sqlite3
import os
from typing import Optional, Dict, Any
DATABASE_NAME = "users.db"
DATABASE_PATH = os.path.join(os.path.dirname(__file__), DATABASE_NAME)

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False
def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT,
            address TEXT,
            city TEXT,
            country TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {k: row[k] for k in row.keys()}


def validate_user_payload(payload: Dict[str, Any], partial: bool = False) -> Optional[str]:
    if not isinstance(payload, dict):
        return "Invalid JSON body"
    required = ["name", "email"]
    if not partial:
        missing = [k for k in required if k not in payload]
        if missing:
            return f"Missing fields: {', '.join(missing)}"
    if "name" in payload and (not isinstance(payload["name"], str) or not payload["name"].strip()):
        return "Field 'name' must be a non-empty string"
    if "email" in payload and (not isinstance(payload["email"], str) or "@" not in payload["email"]):
        return "Field 'email' must be a valid email-like string"
    return None


@app.before_request
def ensure_db():
    init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/users", methods=["GET"])
def list_users():
    db = get_db()
    cur = db.execute("SELECT id, name, email, created_at FROM users ORDER BY id ASC")
    users = [row_to_dict(row) for row in cur.fetchall()]
    return jsonify(users), 200


@app.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id: int):
    db = get_db()
    cur = db.execute("SELECT id, name, email, created_at FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    if row is None:
        return jsonify({"error": "User not found"}), 404
    return jsonify(row_to_dict(row)), 200


@app.route("/users", methods=["POST"])
def create_user():
    payload = request.get_json(silent=True) or {}
    error = validate_user_payload(payload, partial=False)
    if error:
        return jsonify({"error": error}), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (name, email) VALUES (?, ?)",
            (payload["name"].strip(), payload["email"].strip()),
        )
        db.commit()
        new_id = cur.lastrowid
    except sqlite3.IntegrityError as e:
        return jsonify({"error": "Email already exists"}), 409
    return get_user(new_id)


@app.route("/users/<int:user_id>", methods=["PUT", "PATCH"])
def update_user(user_id: int):
    payload = request.get_json(silent=True) or {}
    error = validate_user_payload(payload, partial=True)
    if error:
        return jsonify({"error": error}), 400
    if not payload:
        return jsonify({"error": "No fields provided"}), 400
    db = get_db()
    cur = db.execute("SELECT id FROM users WHERE id = ?", (user_id,))
    if cur.fetchone() is None:
        return jsonify({"error": "User not found"}), 404

    fields = []
    params = []
    if "name" in payload:
        fields.append("name = ?")
        params.append(payload["name"].strip())
    if "email" in payload:
        fields.append("email = ?")
        params.append(payload["email"].strip())
    params.append(user_id)
    try:
        db.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", params)
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 409
    return get_user(user_id)


@app.route("/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id: int):
    db = get_db()
    cur = db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"error": "User not found"}), 404
    return jsonify({"status": "deleted", "id": user_id}), 200


def validate_customer_payload(payload: Dict[str, Any], partial: bool = False) -> Optional[str]:
    if not isinstance(payload, dict):
        return "Invalid JSON body"
    required = ["name", "email"]
    if not partial:
        missing = [k for k in required if k not in payload]
        if missing:
            return f"Missing fields: {', '.join(missing)}"
    if "name" in payload and (not isinstance(payload["name"], str) or not payload["name"].strip()):
        return "Field 'name' must be a non-empty string"
    if "email" in payload and (not isinstance(payload["email"], str) or "@" not in payload["email"]):
        return "Field 'email' must be a valid email-like string"
    if "phone" in payload and payload["phone"] is not None and not isinstance(payload["phone"], str):
        return "Field 'phone' must be a string"
    for field in ["address", "city", "country"]:
        if field in payload and payload[field] is not None and not isinstance(payload[field], str):
            return f"Field '{field}' must be a string"
    return None


@app.route("/customers", methods=["GET"])
def list_customers():
    db = get_db()
    cur = db.execute("SELECT id, name, email, phone, address, city, country, created_at FROM customers ORDER BY id ASC")
    customers = [row_to_dict(row) for row in cur.fetchall()]
    return jsonify(customers), 200


@app.route("/customers/<int:customer_id>", methods=["GET"])
def get_customer(customer_id: int):
    db = get_db()
    cur = db.execute(
        "SELECT id, name, email, phone, address, city, country, created_at FROM customers WHERE id = ?",
        (customer_id,),
    )
    row = cur.fetchone()
    if row is None:
        return jsonify({"error": "Customer not found"}), 404
    return jsonify(row_to_dict(row)), 200


@app.route("/customers", methods=["POST"])
def create_customer():
    payload = request.get_json(silent=True) or {}
    error = validate_customer_payload(payload, partial=False)
    if error:
        return jsonify({"error": error}), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO customers (name, email, phone, address, city, country) VALUES (?, ?, ?, ?, ?, ?)",
            (
                payload["name"].strip(),
                payload["email"].strip(),
                payload.get("phone"),
                payload.get("address"),
                payload.get("city"),
                payload.get("country"),
            ),
        )
        db.commit()
        new_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 409
    return get_customer(new_id)


@app.route("/customers/<int:customer_id>", methods=["PUT", "PATCH"])
def update_customer(customer_id: int):
    payload = request.get_json(silent=True) or {}
    error = validate_customer_payload(payload, partial=True)
    if error:
        return jsonify({"error": error}), 400
    if not payload:
        return jsonify({"error": "No fields provided"}), 400
    db = get_db()
    cur = db.execute("SELECT id FROM customers WHERE id = ?", (customer_id,))
    if cur.fetchone() is None:
        return jsonify({"error": "Customer not found"}), 404
    fields = []
    params = []
    if "name" in payload:
        fields.append("name = ?")
        params.append(payload["name"].strip())
    if "email" in payload:
        fields.append("email = ?")
        params.append(payload["email"].strip())
    for field in ["phone", "address", "city", "country"]:
        if field in payload:
            fields.append(f"{field} = ?")
            params.append(payload.get(field))
    params.append(customer_id)
    try:
        db.execute(f"UPDATE customers SET {', '.join(fields)} WHERE id = ?", params)
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 409
    return get_customer(customer_id)


@app.route("/customers/<int:customer_id>", methods=["DELETE"])
def delete_customer(customer_id: int):
    db = get_db()
    cur = db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"error": "Customer not found"}), 404
    return jsonify({"status": "deleted", "id": customer_id}), 200

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

