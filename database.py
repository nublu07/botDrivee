import os
import sqlite3
from data import ORDERS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "botdrivee.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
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
    for o in ORDERS:
        conn.execute(
            "INSERT INTO orders (id, pickup, dropoff, price) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET pickup=excluded.pickup, dropoff=excluded.dropoff, price=excluded.price",
            (o["id"], o["pickup"], o["dropoff"], o["price"]),
        )
    conn.commit()
    conn.close()


def get_orders():
    conn = get_connection()
    rows = conn.execute("SELECT id, pickup, dropoff, price FROM orders").fetchall()
    conn.close()
    return [dict(row) for row in rows]
