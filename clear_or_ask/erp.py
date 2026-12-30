"""The pretend ERP: suppliers, orders, deliveries and booked invoices, in SQLite. Money is kept in cents."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SCHEMA = """
CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name TEXT, vat_id TEXT, iban TEXT, country TEXT, phone TEXT, email TEXT);
CREATE TABLE orders (number TEXT PRIMARY KEY, supplier INTEGER, currency TEXT, ordered_on TEXT);
CREATE TABLE order_lines (order_number TEXT, article TEXT, description TEXT, quantity INTEGER, price INTEGER);
CREATE TABLE deliveries (order_number TEXT, article TEXT, quantity INTEGER, delivered_on TEXT);
CREATE TABLE booked (id INTEGER PRIMARY KEY, supplier INTEGER, number TEXT, booked_date TEXT, order_number TEXT, currency TEXT, total INTEGER, original TEXT);
CREATE TABLE booked_lines (booked INTEGER, article TEXT, quantity INTEGER);
"""


def squeeze(text: object) -> str:
    """Letters and digits only, so that RE-2026 11 and re202611 are the same number."""
    return re.sub(r"[\W_]+", "", str(text or "")).upper()


def dump(tables: dict[str, list[tuple]]) -> str:
    def cell(value: object) -> str:
        return "NULL" if value is None else str(value) if isinstance(value, int) else "'" + str(value).replace("'", "''") + "'"
    lines = [SCHEMA.strip()]
    for table, rows in tables.items():
        lines += [f"INSERT INTO {table} VALUES ({', '.join(map(cell, row))});" for row in rows]
    return "\n".join(lines) + "\n"


class Erp:
    """Read only. Nothing in this project writes to the ERP."""

    def __init__(self, sql: str | None = None):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(sql if sql is not None else (DATA / "erp.sql").read_text(encoding="utf-8"))
        self.db.execute("PRAGMA query_only = ON")

    def close(self) -> None:
        self.db.close()

    def everything(self) -> dict:
        """The whole ERP for the demo page, which has no server to ask."""
        return {"suppliers": self.suppliers(), "orders": [self.order(o["number"]) for o in self.rows("SELECT number FROM orders ORDER BY number")],
                "booked": self.rows("SELECT * FROM booked ORDER BY supplier, booked_date")}

    def rows(self, sql: str, *values: object) -> list[dict]:
        return [dict(row) for row in self.db.execute(sql, values)]

    def suppliers(self) -> list[dict]:
        return self.rows("SELECT * FROM suppliers")

    def order(self, number: str | None) -> dict | None:
        found = [o for o in self.rows("SELECT * FROM orders") if squeeze(o["number"]) == squeeze(number)] if number else []
        if not found:
            return None
        order = found[0]
        order["lines"] = self.rows("SELECT article, description, quantity, price FROM order_lines WHERE order_number = ?", order["number"])
        for line in order["lines"]:
            line["delivered"] = self.rows("SELECT COALESCE(SUM(quantity), 0) n FROM deliveries WHERE order_number = ? AND article = ?",
                                          order["number"], line["article"])[0]["n"]
            line["billed"] = self.rows("SELECT COALESCE(SUM(l.quantity), 0) n FROM booked_lines l JOIN booked b ON b.id = l.booked "
                                       "WHERE b.order_number = ? AND l.article = ?", order["number"], line["article"])[0]["n"]
        return order

    def booked(self, supplier: int) -> list[dict]:
        return self.rows("SELECT * FROM booked WHERE supplier = ? ORDER BY booked_date", supplier)

    def search(self, text: str) -> dict:
        """What the manual mode offers: the same ERP, looked up by hand."""
        key = squeeze(text)
        if len(key) < 3:
            return {"suppliers": [], "orders": [], "booked": []}
        suppliers = [s for s in self.suppliers() if key in squeeze(s["name"]) or key in squeeze(s["vat_id"]) or key in squeeze(s["iban"])]
        ids = {s["id"] for s in suppliers}
        orders = [self.order(o["number"]) for o in self.rows("SELECT * FROM orders ORDER BY number") if key in squeeze(o["number"])]
        booked = [b for b in self.rows("SELECT * FROM booked ORDER BY booked_date DESC")
                  if key in squeeze(b["number"]) or key in squeeze(b["order_number"]) or b["supplier"] in ids]
        return {"suppliers": suppliers[:5], "orders": orders[:5], "booked": booked[:12]}
