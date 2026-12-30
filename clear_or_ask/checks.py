"""Two gates. The rules compare the invoice with the ERP; the confidence says how sure we are that we read it well.

A broken rule goes to a person with any confidence. The points below were fixed before the first reading."""
from __future__ import annotations

import re
from datetime import date

from .erp import Erp, squeeze

NOT_PROVED, LOOSELY_PROVED, BAD_FORMAT, DOES_NOT_FIT, CANNOT_CHECK = .40, .05, .30, .20, .08
HIGH_AMOUNT = 5000  # the company's own limit, an assumption
CURRENCIES = {"EUR", "USD", "GBP", "CHF", "PLN", "SEK", "DKK", "CZK", "NOK", "HUF"}
VAT_SHAPES = {"DE": r"\d{9}", "NL": r"\d{9}B\d\d", "DK": r"\d{8}", "IE": r"\d{7}[A-Z]{1,2}", "FR": r"\w\w\d{9}", "PL": r"\d{10}", "IT": r"\d{11}",
              "CZ": r"\d{8,10}", "SE": r"\d{12}", "ES": r"\w\d{7}\w", "AT": r"U\d{8}", "BE": r"\d{10}"}
MONTHS = {name[:3]: n for n, names in enumerate(("januar january", "februar february", "märz march mrz", "april", "mai may", "juni june", "juli july", "august",
                                                 "september", "oktober october", "november", "dezember december"), 1) for name in names.split()}
TYPE_WORDS = {"invoice": ("rechnung", "invoice"), "credit_note": ("gutschrift", "credit note", "rechnungskorrektur")}
FIELD_NAMES = {"type": "document type", "supplier": "supplier", "vat_id": "VAT ID", "number": "invoice number", "date": "date", "order": "order number", "currency": "currency",
               "iban": "IBAN", "lines": "invoice lines", "net": "net amount", "vat": "VAT amount", "total": "total", "original": "original invoice"}


def cents(value: object) -> int | None:
    try:
        return round(float(value) * 100)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def money(value: int, currency: str = "EUR") -> str:
    return f"{value / 100:,.2f} {currency}"


# --- Is the value printed on the page? -------------------------------------------------------------------------------

def plain(text: object) -> str:
    """One space where there were many."""
    return " ".join(str(text or "").split())


def numbers_in(text: str) -> set[int]:
    """Every amount a text can mean, in cents. 1.234,50 and 1,234.50 are the same; 1.234 can be two things."""
    found = set()
    for sign, digits in re.findall(r"([-−–]\s?)?(\d[\d.,']*)", text):
        digits = digits.rstrip(".,'")
        readings = {re.sub(r"[.,']", "", digits)} if re.fullmatch(r"\d{1,3}([.,']\d{3})*|\d+", digits) else set()
        cut = re.fullmatch(r"(.*)[.,](\d{1,3})", digits)
        if cut:
            readings.add(re.sub(r"[.,']", "", cut[1]) + "." + cut[2])
        found |= {(-1 if sign else 1) * round(float(reading) * 100) for reading in readings}
    return found


def dates_in(text: str) -> set[str]:
    found = [(y, m, d) for y, m, d in re.findall(r"\b(\d{4})-(\d\d)-(\d\d)\b", text)]
    found += [(y, m, d) for d, m, y in re.findall(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", text)]
    found += [(y, MONTHS.get(m[:3].lower(), 0), d) for d, m, y in re.findall(r"\b(\d{1,2})\.?\s+([A-Za-zä]{3,})\.?\s+(\d{4})\b", text)]
    return {f"{int(y):04}-{int(m):02}-{int(d):02}" for y, m, d in found}


def contains(name: str, value: object, quote: str) -> str:
    """"yes", "loosely" (only without spaces and hyphens) or "no"."""
    if name in ("net", "vat", "total"):
        return "yes" if cents(value) in numbers_in(quote) else "no"
    if name == "date":
        return "yes" if value in dates_in(quote) else "no"
    if name == "currency":
        return "yes" if str(value) in quote or (value == "EUR" and "€" in quote) else "no"
    if name == "type":
        return "yes" if any(word in quote.lower() for word in TYPE_WORDS.get(str(value), ())) else "no"
    if plain(value).lower() in plain(quote).lower() or (name in ("iban", "vat_id") and squeeze(value) in squeeze(quote)):
        return "yes"
    return "loosely" if squeeze(value) and squeeze(value) in squeeze(quote) else "no"


def on_page(quote: str, page: dict) -> str:
    texts = (page["rows"], " ".join(word[0] for word in page["words"]))
    if not plain(quote):
        return "no"
    if any(plain(quote) in plain(text) for text in texts):
        return "yes"
    return "loosely" if squeeze(quote) and any(squeeze(quote) in squeeze(text) for text in texts) else "no"


def worst(*answers: str) -> str:
    return max(answers, key=("yes", "loosely", "no").index, default="no")


def row_contains(line: dict, quote: str) -> str:
    numbers = numbers_in(quote)
    if any(cents(line.get(key)) not in numbers for key in ("quantity", "price", "amount")):
        return "no"
    return contains("article", line.get("article"), quote)


def same(name: str, one: object, other: object) -> str:
    """Whether two readings of the same scan agree."""
    if one is None or other is None:
        return "yes" if one == other else "no"
    if name == "lines":
        if not one or len(one) != len(other):
            return "no"
        return worst(*(worst(same("article", a.get("article"), b.get("article")), *(same(key, a.get(key), b.get(key)) for key in ("quantity", "price", "amount"))) for a, b in zip(one, other)))
    if name in ("net", "vat", "total", "quantity", "price", "amount"):
        return "yes" if cents(one) == cents(other) else "no"
    if plain(one).lower() == plain(other).lower():
        return "yes"
    return ("yes" if name in ("iban", "vat_id") else "loosely") if squeeze(one) == squeeze(other) else "no"


def proof(name: str, reading: dict, page: dict, second: dict | None) -> str:
    """A value typed by a person needs no quote: the person is the proof, and the log keeps the name."""
    if name == "lines":
        lines = reading.get("lines") or []
        if page["scanned"]:
            others = (second or {}).get("lines") or []
            return "no" if len(others) != len(lines) else worst(*("yes" if line.get("by") else same("lines", [line], [other]) for line, other in zip(lines, others)))
        return worst(*("yes" if line.get("by") else worst(on_page(line.get("quote") or "", page), row_contains(line, line.get("quote") or "")) for line in lines))
    field = reading.get(name) or {}
    if field.get("by"):
        return "yes"
    if page["scanned"]:
        return same(name, value_of(reading, name), value_of(second, name)) if second else "no"
    return worst(on_page(field.get("quote") or "", page), contains(name, value_of(reading, name), field.get("quote") or ""))


# --- Does the value look right? --------------------------------------------------------------------------------------

def value_of(reading: dict | None, name: str) -> object:
    if not reading:
        return None
    if name == "lines":
        return reading.get("lines") or None
    value = (reading.get(name) or {}).get("value")
    return None if value == "" else value


def iban_is_valid(iban: object) -> bool:
    text = squeeze(iban)
    if not re.fullmatch(r"[A-Z]{2}\d\d[A-Z0-9]{11,30}", text) or (text.startswith("DE") and len(text) != 22):
        return False
    return int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 == 1


def has_format(name: str, value: object) -> bool:
    if name == "date":
        try:
            return 2020 <= date.fromisoformat(str(value)).year <= 2030
        except ValueError:
            return False
    if name == "iban":
        return iban_is_valid(value)
    if name == "currency":
        return value in CURRENCIES
    if name == "vat_id":
        text = squeeze(value)
        return bool(re.fullmatch(VAT_SHAPES.get(text[:2], r"(?!)"), text[2:]))
    if name == "type":
        return value in TYPE_WORDS
    if name == "lines":
        return all(cents(line.get(key)) is not None for line in value for key in ("quantity", "price", "amount")) and all(line.get("article") for line in value)
    if name in ("net", "vat", "total"):
        return cents(value) is not None
    return bool(re.search(r"\d", str(value))) if name in ("number", "order", "original") else bool(value)


def shape(number: object) -> str:
    """RE-2026-00413 becomes AA-9999-99999: numbers of one supplier look alike."""
    return re.sub(r"[^\W\d_]", "A", re.sub(r"\d", "9", plain(number)))


# --- Everything together ---------------------------------------------------------------------------------------------

def check(reading: dict, page: dict, erp: Erp, second: dict | None = None) -> dict:
    """The fields with their confidence, the ERP value next to each one, and the rules that are broken."""
    got = {name: value_of(reading, name) for name in FIELD_NAMES}
    lines = [{key: cents(line.get(key)) for key in ("quantity", "price", "amount")} | {"article": line.get("article")} for line in got["lines"] or []]
    readable = bool(lines) and all(line[key] is not None for line in lines for key in ("quantity", "price", "amount"))
    net, vat, total = (cents(got[name]) for name in ("net", "vat", "total"))
    currency = got["currency"] or ""
    credit = got["type"] == "credit_note"
    vat_key, name_key = squeeze(got["vat_id"]), squeeze(got["supplier"])
    suppliers = erp.suppliers()
    by_vat = next((s for s in suppliers if vat_key and squeeze(s["vat_id"]) == vat_key), None)
    by_name = next((s for s in suppliers if name_key and squeeze(s["name"]) == name_key), None)
    supplier = by_vat if by_vat and by_name and by_vat["id"] == by_name["id"] else None
    likely = supplier or by_vat or by_name
    order = erp.order(got["order"])
    booked = erp.booked(likely["id"]) if likely else []
    rules: list[dict] = []
    fits: dict[str, bool | None] = {}  # None: cannot be checked

    def broken(rule: str, field: str, text: str) -> None:
        rules.append({"rule": rule, "field": field, "text": text})

    # Can it be compared at all?
    missing = [FIELD_NAMES[name] for name in ("type", "supplier", "number", "date", "currency", "iban", "lines", "net", "vat", "total") if got[name] is None]
    if missing or not readable or None in (net, vat, total):
        broken("unread", "lines" if not readable else "total", f"Not everything could be read: {', '.join(missing) or 'an amount'}.")

    # Supplier and bank account
    if not likely:
        broken("stranger", "supplier", "This supplier is not on file.")
    elif not supplier:
        broken("stranger", "vat_id" if by_name else "supplier", f"The {'VAT ID' if by_name else 'name'} is not the one on file for {likely['name']}.")
    fits["supplier"] = None if not likely else bool(by_name)
    fits["vat_id"] = None if not likely else bool(by_vat)
    fits["iban"] = squeeze(got["iban"]) == squeeze(likely["iban"]) if likely else None
    if likely and not fits["iban"]:
        broken("iban", "iban", "The IBAN is not the one on file.")

    # Order
    if not order:
        broken("no_order", "order", "There is no order number on the invoice." if not got["order"] else "This order number does not exist.")
    elif likely and order["supplier"] != likely["id"]:
        broken("no_order", "order", "This order belongs to another supplier.")
    fits["order"] = None if not got["order"] else bool(order) and (not likely or order["supplier"] == likely["id"])
    fits["currency"] = currency == order["currency"] if order else None
    if order and not fits["currency"]:
        broken("currency", "currency", f"The order is in {order['currency']}, the invoice in {currency or 'an unknown currency'}.")
    ordered = {squeeze(line["article"]): line for line in order["lines"]} if order else {}
    known_articles = True
    if order and readable:
        billed: dict[str, int] = {}
        for line in lines:
            on_order = ordered.get(squeeze(line["article"]))
            if not on_order:
                known_articles = False
                broken("price", "lines", f"{line['article'] or 'One line'} is not on the order.")
                continue
            if line["price"] != on_order["price"]:
                broken("price", "lines", f"{line['article']} costs {money(line['price'], currency)}. The order says {money(on_order['price'], order['currency'])}.")
            billed[on_order["article"]] = billed.get(on_order["article"], 0) + line["quantity"]
        for article, quantity in billed.items():
            on_order = ordered[squeeze(article)]
            open_units = on_order["delivered"] - on_order["billed"]
            if not credit and quantity > open_units * 100:
                before = f" and {on_order['billed']} already billed" if on_order["billed"] else ""
                broken("quantity", "lines", f"{article}: {quantity / 100:g} billed, but {on_order['delivered']} delivered{before}.")

    # Sums. Up to one cent for each line, five at most.
    slack = min(max(len(lines), 1), 5)
    fits["lines"] = fits["net"] = fits["vat"] = fits["total"] = False
    if readable and None not in (net, vat, total):
        rate = 19 if vat_key.startswith("DE") else 0
        rows_fit = all(abs(line["quantity"] * line["price"] / 100 - line["amount"]) <= 1 for line in lines)
        fits["net"] = abs(sum(line["amount"] for line in lines) - net) <= slack
        fits["vat"] = abs(net * rate / 100 - vat) <= slack
        fits["total"] = abs(net + vat - total) <= slack
        fits["lines"] = None if rows_fit and fits["net"] and not order else rows_fit and fits["net"] and known_articles
        for fine, field, text in ((rows_fit, "lines", "Quantity times price does not give the amount of a line."),
                                  (fits["net"], "net", f"The lines add up to {money(sum(line['amount'] for line in lines), currency)}, not {money(net, currency)}."),
                                  (fits["vat"], "vat", f"{rate} % of the net amount is {money(round(net * rate / 100), currency)}, not {money(vat, currency)}."),
                                  (fits["total"], "total", f"Net plus VAT is {money(net + vat, currency)}, not {money(total, currency)}.")):
            if not fine:
                broken("sum", field, text)
        if abs(total) >= HIGH_AMOUNT * 100:
            broken("high_amount", "total", f"Every invoice from {HIGH_AMOUNT:,} {currency} needs a second look.")

    # Seen before?
    twin = next((b for b in booked if squeeze(b["number"]) == squeeze(got["number"])), None) if got["number"] else None
    if twin:
        broken("duplicate", "number", f"Invoice {twin['number']} from this supplier was booked on {twin['booked_date']}.")
    else:
        twin = next((b for b in booked if order and (b["total"], b["booked_date"], b["order_number"]) == (total, got["date"], order["number"])), None)
        if twin:
            broken("duplicate", "number", f"Same amount, date and order as {twin['number']}, which is already booked.")
    fits["number"] = shape(got["number"]) in {shape(b["number"]) for b in booked} if booked else None

    # Credit notes
    original = next((b for b in booked if squeeze(b["number"]) == squeeze(got["original"])), None) if got["original"] else None
    if credit:
        fits["original"] = bool(original) if likely else None
        if not original:
            broken("credit", "original", "The credit note does not name an invoice that is booked.")
        elif total is not None:
            before = sum(b["total"] for b in booked if b["original"] and squeeze(b["original"]) == squeeze(original["number"]))
            if -total > original["total"] + before:
                broken("credit", "total", f"The credit is higher than what is left of invoice {original['number']}.")
    fits["type"] = total is not None and (total < 0) == credit
    if total is not None and not fits["type"]:
        broken("credit", "type", "A credit note has to be negative and an invoice positive.")

    ordered_on = order["ordered_on"] if order else None
    fits["date"] = None if not ordered_on or not has_format("date", got["date"]) else got["date"] >= ordered_on
    if page["hidden"]:
        broken("hidden_text", "type", "The PDF contains text that cannot be seen on the page.")

    on_file = {
        "supplier": likely and likely["name"], "vat_id": likely and likely["vat_id"], "iban": likely and likely["iban"], "order": order and order["number"],
        "currency": order and order["currency"], "date": order and f"ordered {ordered_on}", "original": original and original["number"],
        "number": f"last one {booked[-1]['number']}" if booked else None,
    }
    result, confidence = {}, 1.0
    for name in FIELD_NAMES:
        if name == "original" and not credit and got[name] is None:
            continue
        doubts, sure = [], 1.0
        if got[name] is None and name == "order":
            doubts, sure, shown = ["cannot be checked"], 1 - CANNOT_CHECK, "none"
        else:
            shown = proof(name, reading, page, second) if got[name] is not None else "no"
            if shown == "no":
                sure -= NOT_PROVED
                doubts.append("the two readings differ" if page["scanned"] else "not found on the page")
            elif shown == "loosely":
                sure -= LOOSELY_PROVED
                doubts.append("spaces or hyphens differ")
            if got[name] is None or not has_format(name, got[name]):
                sure -= BAD_FORMAT
                doubts.append("wrong format")
            if fits.get(name) is False:
                sure -= DOES_NOT_FIT
                doubts.append("does not fit")
            elif fits.get(name) is None:
                sure -= CANNOT_CHECK
                doubts.append("cannot be checked")
        confidence *= sure
        entry = {"value": got[name], "confidence": round(sure, 2), "proof": shown, "doubts": doubts, "erp": on_file.get(name)}
        entry["quote"] = [line.get("quote") or "" for line in got[name] or []] if name == "lines" else (reading.get(name) or {}).get("quote") or ""
        result[name] = entry
    return {"fields": result, "confidence": round(confidence, 4), "rules": rules, "order": order, "supplier": likely}


def decide(checked: dict, threshold: float) -> dict:
    """The only automatic end is "ready". Nothing is paid and nothing is refused."""
    reasons = [rule["text"] for rule in checked["rules"]]
    if not reasons and checked["confidence"] < threshold:
        doubtful = [name for name, field in checked["fields"].items() if field["confidence"] < 1]
        names = [FIELD_NAMES[name] for name in sorted(doubtful, key=lambda name: checked["fields"][name]["confidence"])[:3]]
        reasons.append(f"We are not sure that we read this well: {', '.join(names)}.")
    return {"status": "review" if reasons else "ready", "reasons": reasons}
