"""The comparison without AI: labels and text patterns in German and English. If the AI does not beat this, it is not worth its cost.

It gives the same kind of answer as the model, so that the same checks apply. It cannot read a scan."""
from __future__ import annotations

import re

from .checks import dates_in, numbers_in, plain

AMOUNT = r"-?\d{1,3}(?:[.,]\d{3})*[.,]\d{2}(?!\d)"
DAY = r"\d{1,2}[./]\d{1,2}[./]\d{4}|\d{1,2}\.?\s+[A-Za-zä]+\s+\d{4}|\d{4}-\d\d-\d\d"
CODE = r"(?:\d{3} \d{3}|(?=[\w/.-]*\d)[\w/.-]*\w)"
COMPANY = r"\b(?:GmbH|KG|AG|UG|OHG|Ltd|Limited|B\.V\.|ApS|A/S|SARL|SAS|S\.r\.l\.|S\.p\.A\.|Sp\. z o\.o\.|s\.r\.o\.|AB|S\.L\.|S\.A\.)(?!\w)"
LABELS = {
    "number": r"(?:Rechnungs?|Gutschrifts?|Beleg|Invoice|Credit note|Document)\s*-?\s*(?:nummer|number|Nr\.?|no\.?)",
    "date": r"(?:Rechnungs|Beleg|Ausstellungs)?datum|(?:Invoice |Issue )?date|Issued(?: on)?|Ausgestellt am",
    "order": r"(?:Ihre )?Bestell(?:ung|nummer|-Nr\.?)(?:snummer)?|(?:Your |Purchase )?order(?: number| no\.?)?|PO number",
    "net": r"Netto\w*|(?:Zwischen)?summe netto|Warenwert netto|Net(?: amount| total)?|Subtotal|Goods total|Total (?:excl\.|net)",
    "vat": r"Umsatzsteuer|MwSt\.?|USt\.?|VAT|Tax",
    "total": r"Gesamtbetrag|Rechnungsbetrag|Endbetrag|Gesamtsumme|Zu zahlen|Total amount|Total due|Grand total|Amount payable|Amount due|Balance due",
    "original": r"(?:zu |for )(?:unserer |our )?(?:Rechnung|invoice)",
}


def _found(value: object, quote: str) -> dict:
    return {"value": value, "quote": quote}


def _after_label(rows: list[str], name: str, value: str) -> tuple[str, str] | None:
    """The value to the right of its label, or in the row below when labels and values are in two rows."""
    label = rf"(?<!\w)(?<!Due )(?<!Delivery )(?:{LABELS[name]})(?!\w)"
    for number, row in enumerate(rows):
        match = re.search(rf"{label}\s*(?:\d+\s*%)?\s*:?\s*({value})(?!\w)", row, re.I)
        if match:
            return match[1], match[0]
        if name in ("number", "date", "order", "original") and number + 1 < len(rows) and re.search(label, row, re.I) and not re.search(r"\d", row):
            below = re.search(rf"(?<!\S)({value})(?!\S)", rows[number + 1])
            if below:
                return below[1], below[1]
    return None


def read(page: dict) -> dict | None:
    if page["scanned"]:
        return None
    rows = [plain(row) for row in page["rows"].splitlines()]
    text = "\n".join(rows)
    empty = _found(None, "")
    out = {name: empty for name in ("type", "supplier", "vat_id", "number", "date", "order", "currency", "iban", "net", "vat", "total", "original")}

    credit = re.search(r"gutschrift|credit note", text, re.I)
    plain_bill = re.search(r"rechnung|invoice", text, re.I)
    if credit or plain_bill:
        out["type"] = _found("credit_note" if credit else "invoice", (credit or plain_bill)[0])
    name = re.search(rf"^.*?{COMPANY}", text, re.M)
    if name:
        out["supplier"] = _found(name[0], name[0])
    vat = re.search(r"(?:USt|VAT|UID|Tax|Umsatzsteuer)[^\n:]*?[:\s]\s*((?:DE|NL|DK|IE|FR|PL|IT|CZ|SE|ES|AT|BE)[A-Z0-9]{8,12})\b", text)
    if vat:
        out["vat_id"] = _found(vat[1], vat[0])
    iban = re.search(r"\b[A-Z]{2}\d\d(?: ?\d{4}){4} ?\d{2}\b", text)
    if iban:
        out["iban"] = _found(iban[0].replace(" ", ""), iban[0])

    number = _after_label(rows, "number", rf"(?:[A-Z]{{2}} )?{CODE}") or _after_label(rows, "number", CODE)
    if number:
        out["number"] = _found(*number)
    order = re.search(r"\bPO-\d\d-\d{5}\b", text)
    if order:
        out["order"] = _found(order[0], order[0])
    letter = re.search(rf"^[^\d\n]+, ({DAY})$", text, re.M)  # letters only say "Erfurt, 21. Dezember 2026"
    day = (letter[1], letter[1]) if letter else _after_label(rows, "date", DAY)
    if day and dates_in(day[0]):
        out["date"] = _found(min(dates_in(day[0])), day[1])
    if credit:
        original = _after_label(rows, "original", rf"(?:[A-Z]{{2}} )?{CODE}")
        if original:
            out["original"] = _found(*original)
    for field in ("net", "vat", "total"):
        amount = _after_label(rows, field, AMOUNT)
        if amount:
            values = numbers_in(amount[0])
            out[field] = _found(max(values, key=abs) / 100 if len(values) == 1 else None, amount[1])
    currency = re.search(r"€|\b(?:EUR|USD|GBP|CHF)\b", text)
    if currency:
        out["currency"] = _found("EUR" if currency[0] == "€" else currency[0], currency[0])

    out["lines"] = []
    quantity_first = bool(re.search(r"^(?:Menge|Anzahl|Qty|Quantity|Units)\b", text, re.M))
    for row in rows:
        article = re.search(r"\b[A-Z]{2}-\d{4}\b", row)
        amounts = re.findall(AMOUNT, row)
        if not article or len(amounts) != 2:
            continue
        rest = row.replace(article[0], " ").rsplit(amounts[0], 1)[0].replace("€", " ")
        quantity = re.match(r"(-?\d+)\s", row) if quantity_first else re.search(r"(?<![\w-])(-?\d+)(?: ?(?:Stk\.?|pcs))?\s*$", rest)
        price, amount = (next(iter(numbers_in(value))) / 100 for value in amounts)
        out["lines"].append({"quote": row, "article": article[0], "description": None, "quantity": int(quantity[1]) if quantity else None, "price": price, "amount": amount})
    return out
