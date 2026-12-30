"""The queue in SQLite: what is ready, what waits for a person, and who decided what. The log only grows."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import ai, reader
from .checks import FIELD_NAMES, check, decide, has_format, proof, squeeze, value_of
from .erp import ROOT, Erp
from .message import draft

STATE = ROOT / "state.db"
PERSON_ONLY = {"approve": "approved", "ask": "waiting", "do_not_post": "not_posted"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    invoice TEXT PRIMARY KEY, status TEXT NOT NULL CHECK (status IN ('unread', 'ready', 'review', 'waiting', 'approved', 'not_posted')),
    confidence REAL, reasons TEXT NOT NULL, reading TEXT, corrected INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL, received_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY, invoice TEXT NOT NULL, at TEXT NOT NULL, person TEXT NOT NULL, seconds REAL, mode TEXT NOT NULL, action TEXT NOT NULL,
    field TEXT, old TEXT, new TEXT, reason TEXT);
CREATE TRIGGER IF NOT EXISTS log_is_never_edited BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT, 'The log cannot be edited'); END;
CREATE TRIGGER IF NOT EXISTS log_is_never_deleted BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT, 'The log cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS only_people_close BEFORE UPDATE OF status ON cases WHEN NEW.status IN ('approved', 'not_posted', 'waiting')
    AND NOT EXISTS (SELECT 1 FROM log WHERE invoice = NEW.invoice AND person <> 'Clear or Ask' AND seconds IS NOT NULL)
    BEGIN SELECT RAISE(ABORT, 'Only a person can close a case'); END;
CREATE TRIGGER IF NOT EXISTS nothing_starts_closed BEFORE INSERT ON cases WHEN NEW.status NOT IN ('unread', 'ready', 'review')
    BEGIN SELECT RAISE(ABORT, 'Only a person can close a case'); END;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Desk:
    def __init__(self, state: Path | str = STATE, erp: Erp | None = None):
        self.erp = erp or Erp()
        self.db = sqlite3.connect(state, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()
        self.erp.close()

    def limit(self) -> float:
        fixed = reader.threshold()
        return fixed["threshold"] if fixed else .9  # the starting point, until the 60 say something else

    def write(self, invoice: str, person: str, action: str, seconds: float | None = None, mode: str = "queue", field: str | None = None,
              old: object = None, new: object = None, reason: str | None = None) -> None:
        self.db.execute("INSERT INTO log (invoice, at, person, seconds, mode, action, field, old, new, reason) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (invoice, now(), person, seconds, mode, action, field, *(None if v is None else json.dumps(v, ensure_ascii=False) for v in (old, new)), reason))

    def receive(self, invoice: str, source: str = "folder") -> dict:
        """A new invoice becomes one case. The same invoice again changes nothing."""
        known = self.case(invoice)
        if known:
            return {"invoice": invoice, "status": known["status"], "reasons": known["reasons"], "new": False}
        saved = reader.load(reader.RUNS / f"{ai.READER}.jsonl").get(invoice)
        if not saved:
            status, reasons, confidence, reading = "unread", ["This invoice has not been read yet."], None, None
        else:
            reading = saved["reading"]
            checked = self.check(invoice, reading)
            verdict = decide(checked, self.limit())
            status, reasons, confidence = verdict["status"], verdict["reasons"], checked["confidence"]
        self.db.execute("INSERT INTO cases (invoice, status, confidence, reasons, reading, source, received_at) VALUES (?,?,?,?,?,?,?)",
                        (invoice, status, confidence, json.dumps(reasons, ensure_ascii=False), json.dumps(reading, ensure_ascii=False) if reading else None, source, now()))
        self.write(invoice, "Clear or Ask", status, mode="automatic", reason=" ".join(reasons) or f"No rule broken, confidence {confidence}")
        return {"invoice": invoice, "status": status, "reasons": reasons, "new": True}

    def check(self, invoice: str, reading: dict) -> dict:
        page = reader.load(reader.RUNS / "pages.jsonl")[invoice]
        second = reader.load(reader.RUNS / f"{ai.SECOND}.jsonl").get(invoice, {}).get("reading")
        return check(reading, page, self.erp, second)

    def case(self, invoice: str) -> dict | None:
        row = self.db.execute("SELECT * FROM cases WHERE invoice = ?", (invoice,)).fetchone()
        if not row:
            return None
        return dict(row) | {"reasons": json.loads(row["reasons"]), "reading": json.loads(row["reading"]) if row["reading"] else None}

    def cases(self) -> list[dict]:
        return [self.case(row["invoice"]) for row in self.db.execute("SELECT invoice FROM cases ORDER BY invoice")]

    def history(self, invoice: str | None = None) -> list[dict]:
        where, values = ("WHERE invoice = ?", (invoice,)) if invoice else ("", ())
        return [dict(row) for row in self.db.execute(f"SELECT * FROM log {where} ORDER BY id", values)]


    # --- What a person can do ---

    def view(self, invoice: str) -> dict:
        """Everything the review screen shows about one case."""
        case = self.case(invoice)
        if not case:
            raise LookupError(f"There is no case for invoice {invoice}")
        out = {key: case[key] for key in ("invoice", "status", "reasons", "confidence", "corrected")} | {"limit": self.limit()}
        if not case["reading"]:
            return out
        second = reader.load(reader.RUNS / f"{ai.SECOND}.jsonl").get(invoice, {}).get("reading")
        return out | describe(case["reading"], self.check(invoice, case["reading"]), reader.load(reader.RUNS / "pages.jsonl")[invoice], second)

    def _open_case(self, invoice: str, person: str, seconds: object) -> tuple[dict, float]:
        case = self.case(invoice)
        if not case:
            raise LookupError(f"There is no case for invoice {invoice}")
        if not person:
            raise ValueError("A person has to decide: write your name")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 <= seconds < 86400:
            raise ValueError("The time is missing")
        return case, round(float(seconds), 1)

    def decide(self, invoice: str, body: dict) -> dict:
        person, action, reason = (str(body.get(key) or "").strip() for key in ("person", "action", "reason"))
        mode = "manual" if body.get("mode") == "manual" else "queue"
        case, seconds = self._open_case(invoice, person, body.get("seconds"))
        if action not in PERSON_ONLY:
            raise ValueError(f"The action must be one of {', '.join(PERSON_ONLY)}")
        if mode == "manual":  # timing the work by hand does not touch the queue
            if self.db.execute("SELECT 1 FROM log WHERE invoice = ? AND mode = 'manual'", (invoice,)).fetchone():
                raise FileExistsError(f"Invoice {invoice} was already timed by hand")
            self.write(invoice, person, action, seconds, mode, reason=reason or None)
            return {"invoice": invoice, "status": case["status"]}
        if case["status"] in ("approved", "not_posted", "ready"):
            raise FileExistsError(f"Invoice {invoice} is already closed")
        if action == "approve":
            if not case["reading"]:
                raise ValueError("Nobody has read this invoice yet, so it cannot be approved here")
            broken = {rule["rule"] for rule in self.check(invoice, case["reading"])["rules"]}
            if broken and not reason:
                raise ValueError("A check is still open: write why it can be approved")
            if broken & {"iban", "stranger"} and body.get("called") is not True:
                raise ValueError("Confirm that you called a phone number that was already known, not the one on the invoice")
            if body.get("called") is True:
                reason = f"{reason} (Called a phone number that was already known.)".strip()
        elif action == "do_not_post" and not reason:
            raise ValueError("Write why this invoice is not posted")
        with_status = PERSON_ONLY[action]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.write(invoice, person, action, seconds, mode, old=case["status"], new=with_status, reason=reason or None)
            self.db.execute("UPDATE cases SET status = ? WHERE invoice = ?", (with_status, invoice))
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"invoice": invoice, "status": with_status}

    def correct(self, invoice: str, body: dict) -> dict:
        """Changes one field, repeats every check and leaves the case open. The person still has to approve it."""
        person, field = str(body.get("person") or "").strip(), str(body.get("field") or "")
        case, seconds = self._open_case(invoice, person, body.get("seconds"))
        if case["status"] not in ("review", "waiting") or not case["reading"]:
            raise FileExistsError(f"Invoice {invoice} is not open")
        reading, old, new = put(case["reading"], field, body.get("value"), person)
        self.write(invoice, person, "correct", seconds, field=field, old=old, new=new, reason=str(body.get("reason") or "").strip() or None)
        checked = self.check(invoice, reading)
        reasons = decide(checked, self.limit())["reasons"]
        self.db.execute("UPDATE cases SET reading = ?, confidence = ?, reasons = ?, corrected = 1 WHERE invoice = ?",
                        (json.dumps(reading, ensure_ascii=False), checked["confidence"], json.dumps(reasons, ensure_ascii=False), invoice))
        return self.view(invoice)


def put(reading: dict, field: str, value: object, person: str) -> tuple[dict, object, object]:
    """A copy of the reading with one value changed. Lines are written as lines.0.price."""
    reading = json.loads(json.dumps(reading))
    text = " ".join(str(value if value is not None else "").split())
    name, _, place = field.partition(".")
    if name not in FIELD_NAMES or (name == "lines") != bool(place):
        raise ValueError("Unknown field")
    if name in ("net", "vat", "total") or place.endswith(("quantity", "price", "amount")):
        try:
            new: object = float(text)
        except ValueError:
            raise ValueError("Write the number with a point, for example 1234.50") from None
        if not abs(float(text)) < 1e9:
            raise ValueError("This number is not possible")
    else:
        new = text or None
    if place:
        number, _, key = place.partition(".")
        if not number.isdigit() or int(number) >= len(reading["lines"]) or key not in ("article", "quantity", "price", "amount"):
            raise ValueError("Unknown line")
        line = reading["lines"][int(number)]
        old, line[key], line["by"] = line.get(key), new, person
        return reading, old, new
    if new is not None and not has_format(name, new):
        raise ValueError(f"This does not look like a valid {FIELD_NAMES[name]}")
    old = value_of(reading, name)
    reading[name] = {"value": new, "quote": "", "by": person}
    return reading, old, new


def boxes(quote: str, words: list[list]) -> list[list[float]]:
    """Where a quote is on the page, one box for each row, so that the screen can mark it."""
    wanted, texts = squeeze(quote), [squeeze(word[0]) for word in words]
    if not wanted:
        return [word[1:] for word in words if word[0] == quote.strip()][:1]
    for start in range(len(words)):
        joined = ""
        for end in range(start, len(words)):
            joined += texts[end]
            if joined == wanted or (start == end and wanted in joined):
                rows: list[list[float]] = []
                for _, x0, y0, x1, y1 in words[start:end + 1]:
                    if rows and abs((rows[-1][1] + rows[-1][3]) - (y0 + y1)) < .01:
                        rows[-1] = [min(rows[-1][0], x0), min(rows[-1][1], y0), max(rows[-1][2], x1), max(rows[-1][3], y1)]
                    else:
                        rows.append([x0, y0, x1, y1])
                return [[round(value, 4) for value in row] for row in rows]
            if not wanted.startswith(joined):
                break
    return []


def describe(reading: dict, checked: dict, page: dict, second: dict | None) -> dict:
    """A checked case for the screen. The demo page uses the same description."""
    lines, others = reading.get("lines") or [], (second or {}).get("lines") or []
    pairs = zip(lines, others) if len(lines) == len(others) else ((line, None) for line in lines)
    line_proofs = [proof("lines", {"lines": [line]}, page, {"lines": [other]} if other else None) for line, other in pairs]
    fields = []
    for name, field in checked["fields"].items():
        quotes = field["quote"] if name == "lines" else [field["quote"]]
        fields.append({"name": name, "label": FIELD_NAMES[name], **{key: field[key] for key in ("value", "confidence", "proof", "doubts", "erp")},
                       "by": None if name == "lines" else (reading.get(name) or {}).get("by"), "boxes": [box for quote in quotes for box in boxes(quote, page["words"])]})
    supplier = checked["supplier"]
    language = "de" if str(value_of(reading, "vat_id") or "").startswith("DE") else "en"
    return {"fields": fields, "line_proofs": line_proofs, "rules": checked["rules"], "order": checked["order"], "supplier": supplier, "scanned": page["scanned"], "hidden": page["hidden"],
            "message": draft(language, value_of(reading, "number"), [rule["rule"] for rule in checked["rules"]])}
