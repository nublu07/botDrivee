import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "botdrivee.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the orders table and seed it from data.ORDERS if empty."""
    conn = get_connection()

    # Migrate legacy schema that stored a distance column.
    columns = [r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()]
    if columns and "distance" in columns:
        conn.execute("DROP TABLE orders")
        conn.commit()

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            pickup TEXT NOT NULL,
            dropoff TEXT NOT NULL,
            price REAL NOT NULL
        )
        """
    )
    conn.commit()

    count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    from data import ORDERS
    for o in ORDERS:
        conn.execute(
            """
            INSERT INTO orders (id, pickup, dropoff, price) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                pickup = excluded.pickup,
                dropoff = excluded.dropoff,
                price = excluded.price
            """,
            (o["id"], o["pickup"], o["dropoff"], o["price"]),
        )
    conn.commit()

    # Remove orders that no longer exist in data.py
    valid_ids = [o["id"] for o in ORDERS]
    if valid_ids:
        placeholders = ",".join("?" for _ in valid_ids)
        conn.execute(f"DELETE FROM orders WHERE id NOT IN ({placeholders})", valid_ids)
        conn.commit()

    conn.close()


def get_orders():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, pickup, dropoff, price FROM orders"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_order(order_id: int):
    conn = get_connection()
    row = conn.execute(
        "SELECT id, pickup, dropoff, price, distance FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None