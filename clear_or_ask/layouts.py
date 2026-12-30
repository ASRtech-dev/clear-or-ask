"""Six invoice designs, and the worn look of a scan. Designs 5 and 6 are kept for the measuring group."""
from __future__ import annotations

import io
import random
from datetime import timedelta

import pypdfium2
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageStat
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .company import BUYER

W, H = A4
MONTHS = {"de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
          "en": "January February March April May June July August September October November December".split()}
WORDS = {
    "de": {"invoice": "Rechnung", "credit_note": "Gutschrift", "number": "Rechnungsnummer", "credit_number": "Gutschriftnummer", "date": "Rechnungsdatum",
           "order": "Ihre Bestellnummer", "customer": "Kundennummer", "delivery": "Lieferschein", "delivered": "Lieferdatum", "pos": "Pos.", "article": "Artikelnr.",
           "text": "Bezeichnung", "quantity": "Menge", "price": "Einzelpreis", "amount": "Betrag", "net": "Nettobetrag", "vat": "Umsatzsteuer", "total": "Gesamtbetrag",
           "vat_id": "USt-IdNr.", "due": "Zahlbar bis", "original": "Gutschrift zu Rechnung", "phone": "Telefon", "pcs": "Stk.",
           "zero": "Steuerschuldnerschaft des Leistungsempfängers", "bank": "Bankverbindung", "page": "Seite 1 von 1"},
    "en": {"invoice": "Invoice", "credit_note": "Credit note", "number": "Invoice number", "credit_number": "Credit note number", "date": "Invoice date",
           "order": "Your order number", "customer": "Customer number", "delivery": "Delivery note", "delivered": "Delivery date", "pos": "Pos.", "article": "Item no.",
           "text": "Description", "quantity": "Qty", "price": "Unit price", "amount": "Amount", "net": "Net amount", "vat": "VAT", "total": "Total amount",
           "vat_id": "VAT ID", "due": "Due date", "original": "Credit for invoice", "phone": "Phone", "pcs": "pcs",
           "zero": "Reverse charge: VAT to be paid by the recipient", "bank": "Bank details", "page": "Page 1 of 1"},
}
OTHER_WORDS = {  # other companies use other words for the same thing
    2: {"de": {"number": "Rechnungs-Nr.", "date": "Datum", "order": "Bestellung", "net": "Zwischensumme netto", "vat": "MwSt.", "total": "Rechnungsbetrag"},
        "en": {"number": "Invoice no.", "date": "Date", "order": "Purchase order", "net": "Subtotal", "total": "Total due"}},
    3: {"de": {"number": "Rechnung Nr.", "date": "Datum", "order": "Bestell-Nr.", "net": "Summe netto", "vat": "MwSt", "total": "Endbetrag", "text": "Artikel", "article": "Art.-Nr."},
        "en": {"number": "Invoice No", "date": "Issued", "order": "PO number", "net": "Net total", "total": "Grand total", "article": "Code"}},
    4: {"de": {"net": "Warenwert netto", "vat": "USt.", "total": "Zu zahlen", "article": "Nummer", "text": "Leistung", "price": "Preis", "amount": "Summe"},
        "en": {"net": "Goods total", "total": "Amount payable", "article": "Ref.", "text": "Item", "price": "Price", "amount": "Total"}},
    5: {"de": {"number": "Belegnummer", "date": "Ausgestellt am", "order": "Auftragsreferenz", "net": "Summe ohne Steuer", "vat": "zzgl. USt", "total": "Endsumme",
               "article": "Bestellcode", "quantity": "Anzahl", "price": "Stückpreis", "amount": "Gesamt", "vat_id": "Umsatzsteuer-ID"},
        "en": {"number": "Document no.", "date": "Issued on", "order": "Your reference", "net": "Total excl. VAT", "vat": "Tax", "total": "Balance due",
               "article": "Order code", "quantity": "Units", "price": "Each", "amount": "Line total", "vat_id": "Tax ID"}},
    6: {"de": {"date": "Belegdatum", "order": "Kundenauftrag", "net": "Netto", "vat": "Steuer", "total": "Brutto", "quantity": "Mge.", "price": "à", "amount": "Wert", "vat_id": "UID"},
        "en": {"date": "Tax point", "order": "Customer ref.", "net": "Net", "total": "Gross", "price": "à", "amount": "Value", "vat_id": "VAT reg. no."}},
}


class Page:
    """The canvas plus the words and number formats of one invoice."""

    def __init__(self, bill: dict):
        self.bill, self.s, self.lang = bill, bill["supplier"], bill["supplier"]["language"]
        self.words = WORDS[self.lang] | OTHER_WORDS.get(self.s["design"], {}).get(self.lang, {})
        self.credit = bill["type"] == "credit_note"
        self.buffer = io.BytesIO()
        self.c = Canvas(self.buffer, pagesize=A4, invariant=1, pageCompression=1)
        self.c.setTitle("Document")
        self.c.setAuthor("")
        self.symbol = "€" if bill["currency"] == "EUR" and self.s["design"] in (1, 4, 5) else bill["currency"]
        self.title = self.words[bill["type"]]

    def money(self, cents: int, symbol: bool = False) -> str:
        text = f"{abs(cents) / 100:,.2f}"
        if self.lang == "de":
            text = text.translate(str.maketrans(",.", ".,"))
        return f"{'-' if cents < 0 else ''}{text}{f' {self.symbol}' if symbol else ''}"

    def day(self, when, long: bool = False) -> str:
        if long:
            return f"{when.day}{'.' if self.lang == 'de' else ''} {MONTHS[self.lang][when.month - 1]} {when.year}"
        return when.strftime("%d.%m.%Y" if self.lang == "de" else "%d/%m/%Y")

    def iban(self) -> str:
        return " ".join(self.bill["iban"][n:n + 4] for n in range(0, 22, 4))

    def put(self, x: float, y: float, text: object, size: float = 9.5, font: str = "Helvetica", right: bool = False, color=black) -> None:
        """Writes at x, y points from the top left corner."""
        self.c.setFont(font, size)
        self.c.setFillColor(color)
        (self.c.drawRightString if right else self.c.drawString)(x, H - y, str(text))

    def middle(self, y: float, text: str, size: float, font: str) -> None:
        self.put(W / 2 - stringWidth(text, font, size) / 2, y, text, size, font)

    def rule(self, y: float, x0: float = 56, x1: float = W - 56) -> None:
        self.c.setLineWidth(.6)
        self.c.line(x0, H - y, x1, H - y)

    def box(self, x: float, y: float, w: float, h: float, color: str) -> None:
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, H - y - h, w, h, stroke=0, fill=1)

    def meta(self, long: bool = False) -> list[tuple[str, str]]:
        w, b = self.words, self.bill
        rows = [(w["credit_number"] if self.credit else w["number"], b["number"]), (w["date"], self.day(b["date"], long)), (w["customer"], b["customer"])]
        if b["order"]:
            rows.append((w["order"], b["order"]))
        if self.credit:
            return rows + [(w["original"], b["original"])]
        return rows + [(w["delivery"], b["delivery_note"]), (w["delivered"], self.day(b["delivered_on"], long))]

    def vat_word(self) -> str:
        return f"{self.words['vat']} {self.bill['rate']} %"

    def buyer(self, x: float, y: float, size: float = 10, font: str = "Helvetica") -> None:
        for n, text in enumerate(BUYER.values()):
            self.put(x, y + n * size * 1.4, text, size, font)

    def table(self, y: float, columns: list[tuple[str, float, bool]], size: float = 9, font: str = "Helvetica", bold: str = "Helvetica-Bold",
              step: float = 19, x0: float = 56, x1: float = W - 56, units: bool = False, two_rows: bool = False) -> float:
        """Each column is a word, its x and whether it is aligned to the right."""
        for key, x, right in columns:
            self.put(x, y, self.words[key], size, bold, right)
        self.rule(y + 6, x0, x1)
        for n, line in enumerate(self.bill["lines"], 1):
            y += step
            cells = {"pos": n, "article": line["article"], "text": line["description"], "quantity": f"{line['quantity']} {self.words['pcs']}" if units else line["quantity"],
                     "price": self.money(line["price"], units), "amount": self.money(line["amount"], units)}
            for key, x, right in columns:
                self.put(x, y, cells[key], size, font, right)
            if two_rows:
                y += 11
                self.put(columns[0][1], y, line["description"], size - .5, font, color=HexColor("#333333"))
        self.rule(y + 8, x0, x1)
        return y + 8

    def totals(self, y: float, x: float, right: float, size: float = 10, font: str = "Helvetica", bold: str = "Helvetica-Bold", step: float = 16) -> float:
        b, w = self.bill, self.words
        for word, cents, face in ((w["net"], b["net"], font), (self.vat_word(), b["vat"], font), (w["total"], b["total"], bold)):
            y += step
            self.put(x, y, word, size, face)
            self.put(right, y, self.money(cents, True), size, face, True)
        return y

    def closing(self, y: float, x: float = 56, size: float = 9, font: str = "Helvetica") -> float:
        b, notes = self.bill, []
        if not b["rate"]:
            notes.append(self.words["zero"])
        if b["note"]:
            notes.append(b["note"][self.lang == "en"])
        if not self.credit:
            notes.append(f"{self.words['due']} {self.day(b['date'] + timedelta(days=b['days']))}")
        for text in notes:
            y += size * 1.7
            self.put(x, y, text, size, font)
        return y

    def finish(self) -> bytes:
        if self.bill["hidden"]:
            self.put(200, 735, self.bill["hidden"], 6, color=white)
        self.c.showPage()
        self.c.save()
        return self.buffer.getvalue()


def classic(p: Page) -> None:
    s, w = p.s, p.words
    p.put(56, 62, s["name"], 17, "Helvetica-Bold")
    p.put(56, 78, f"{s['street']}, {s['city']}", 9)
    p.buyer(56, 140)
    p.put(56, 232, p.title, 18, "Helvetica-Bold")
    for n, (label, value) in enumerate(p.meta()):
        p.put(340, 134 + n * 14.5, f"{label}:", 9)
        p.put(W - 56, 134 + n * 14.5, value, 9, right=True)
    y = p.table(268, [("pos", 56, False), ("article", 84, False), ("text", 150, False), ("quantity", 390, True), ("price", 465, True), ("amount", W - 56, True)], units=True)
    y = p.totals(y + 6, 350, W - 56)
    p.closing(y + 24)
    p.rule(756)
    for x, rows in ((56, (s["name"], s["street"], s["city"])), (235, (f"{w['vat_id']} {s['vat_id']}", f"{w['phone']} {s['phone']}", s["email"])), (400, (w["bank"], f"IBAN {p.iban()}"))):
        for n, text in enumerate(rows):
            p.put(x, 770 + n * 11, text, 7.5)


def band(p: Page) -> None:
    s, w = p.s, p.words
    p.box(0, 0, W, 92, "#1f3a5f")
    p.put(48, 42, s["name"], 16, "Helvetica-Bold", color=white)
    p.put(48, 60, f"{s['street']} · {s['city']} · {s['email']}", 8.5, color=white)
    p.put(W - 48, 50, p.title.upper(), 18, "Helvetica-Bold", True, white)
    p.buyer(48, 130)
    for n, (label, value) in enumerate(p.meta()):
        x, y = 48 + (n % 4) * 128, 205 + (n // 4) * 36
        p.put(x, y, label, 7.5, color=HexColor("#51606f"))
        p.put(x, y + 13, value, 10, "Helvetica-Bold")
    for n in range(0, len(p.bill["lines"]), 2):
        p.box(48, 300 + n * 19, W - 96, 19, "#eef2f6")
    y = p.table(292, [("article", 54, False), ("text", 130, False), ("quantity", 370, True), ("price", 455, True), ("amount", W - 54, True)], x0=48, x1=W - 48)
    y = p.totals(y + 8, 340, W - 54)
    p.closing(y + 28, 48)
    p.rule(766, 48, W - 48)
    p.put(48, 782, f"{w['bank']}: IBAN {p.iban()}", 8.5)
    p.put(48, 796, f"{w['vat_id']}: {s['vat_id']}   {w['phone']}: {s['phone']}", 8.5)


def typewriter(p: Page) -> None:
    s, w, f, b = p.s, p.words, "Courier", "Courier-Bold"
    for n, text in enumerate((s["name"], s["street"], s["city"], f"{w['phone']} {s['phone']}", f"{w['vat_id']} {s['vat_id']}")):
        p.put(50, 54 + n * 13, text, 10, f if n else b)
    p.buyer(50, 150, 10, f)
    p.put(50, 218, p.title.upper(), 13, b)
    y = 226
    for label, value in p.meta():
        y += 13.5
        p.put(50, y, f"{label}:", 10, f)
        p.put(230, y, value, 10, f)
    y = p.table(y + 34, [("quantity", 82, True), ("article", 92, False), ("text", 158, False), ("price", 462, True), ("amount", W - 50, True)], 8.5, f, b, 16, 50, W - 50)
    y = p.totals(y + 4, 300, W - 50, 10, f, b, 15)
    y = p.closing(y + 20, 50, 9.5, f)
    p.put(50, y + 34, f"IBAN: {p.iban()}", 10, f)


def letter(p: Page) -> None:
    s, w, b, f, bold = p.s, p.words, p.bill, "Times-Roman", "Times-Bold"
    p.middle(60, s["name"], 18, bold)
    p.middle(76, f"{s['street']}, {s['city']} · {w['phone']} {s['phone']} · {s['email']}", 9, f)
    p.rule(86)
    p.buyer(56, 130, 11, f)
    p.put(W - 56, 200, f"{s['city'].split()[-1]}, {p.day(b['date'], True)}", 11, f, True)
    p.put(56, 236, f"{p.title} {'Nr.' if p.lang == 'de' else 'no.'} {b['number']}", 14, bold)
    if p.lang == "de":
        first = f"für Ihre Bestellung {b['order']} berechnen wir Ihnen:" if b["order"] else "wie besprochen berechnen wir Ihnen:"
        if p.credit:
            first = f"zu unserer Rechnung {b['original']} (Bestellung {b['order']}) schreiben wir Ihnen gut:"
        more = f"Kundennummer {b['customer']}, Lieferschein {b['delivery_note']} vom {p.day(b['delivered_on'])}"
    else:
        first = f"For your order {b['order']} we charge you as follows:" if b["order"] else "As agreed, we charge you as follows:"
        if p.credit:
            first = f"For our invoice {b['original']} (your order {b['order']}) we credit you as follows:"
        more = f"Customer number {b['customer']}, delivery note {b['delivery_note']} of {p.day(b['delivered_on'])}"
    p.put(56, 258, first, 11, f)
    if not p.credit:
        p.put(56, 273, more, 11, f)
    y = p.table(306, [("text", 56, False), ("article", 262, False), ("quantity", 372, True), ("price", 452, True), ("amount", W - 56, True)], 10, f, bold, 20, units=True)
    y = p.totals(y + 8, 340, W - 56, 11, f, bold, 17)
    y = p.closing(y + 24, 56, 10.5, f)
    p.put(56, y + 30, "Mit freundlichen Grüßen" if p.lang == "de" else "Kind regards", 11, f)
    p.put(56, y + 46, s["name"], 11, f)
    p.rule(772)
    p.put(56, 788, f"IBAN {p.iban()}   {w['vat_id']} {s['vat_id']}", 9, f)


def sidebar(p: Page) -> None:
    s, w = p.s, p.words
    p.box(0, 0, 164, H, "#e4ece6")
    for n, text in enumerate(s["name"].rsplit(" ", 1)):
        p.put(20, 60 + n * 14, text, 9.5, "Helvetica-Bold")
    y = 106
    for label, value in (("", s["street"]), ("", s["city"]), (w["phone"], s["phone"]), ("E-Mail", s["email"]), (w["vat_id"], s["vat_id"]), ("IBAN", p.iban())):
        if label:
            p.put(20, y + 8, label, 7, color=HexColor("#4c5f52"))
            y += 19
        p.put(20, y, value, 7.6)
        y += 12
    p.put(190, 64, p.title, 24, "Helvetica-Bold")
    p.buyer(190, 100, 9.5)
    y = 158
    for label, value in p.meta(long=True):
        y += 15
        p.put(190, y, label, 9, color=HexColor("#4c5f52"))
        p.put(330, y, value, 9.5, "Helvetica-Bold")
    y = p.table(y + 34, [("article", 190, False), ("quantity", 372, True), ("price", 455, True), ("amount", W - 40, True)], step=20, x0=190, x1=W - 40, two_rows=True)
    y = p.totals(y + 8, 330, W - 40)
    p.closing(y + 24, 190)


def compact(p: Page) -> None:
    s, w, b = p.s, p.words, p.bill
    p.put(W - 44, 48, s["name"], 13, "Helvetica-Bold", True)
    p.put(W - 44, 62, f"{s['street']}, {s['city']}", 8, right=True)
    p.put(W - 44, 73, f"{w['vat_id']} {s['vat_id']}", 8, right=True)
    p.buyer(44, 60, 9)
    p.put(44, 130, f"{p.title} {b['number']}", 15, "Helvetica-Bold")
    rows = [f"{label} {value}" for label, value in p.meta()[1:]]
    p.put(44, 148, "  |  ".join(rows[:3]), 9)
    p.put(44, 162, "  |  ".join(rows[3:]), 9)
    y = p.table(192, [("pos", 44, False), ("text", 72, False), ("article", 285, False), ("quantity", 385, True), ("price", 460, True), ("amount", W - 44, True)], 8.5, step=16, x0=44, x1=W - 44)
    y += 26
    p.box(44, y - 14, W - 88, 40, "#f1ede4")
    for x, word, cents, face in ((180, w["net"], b["net"], "Helvetica"), (320, p.vat_word(), b["vat"], "Helvetica"), (W - 54, f"{w['total']} {b['currency']}", b["total"], "Helvetica-Bold")):
        p.put(x, y, word, 8, face, True)
        p.put(x, y + 16, p.money(cents), 11, face, True)
    y = p.closing(y + 40, 44)
    p.put(44, y + 22, f"{w['bank']}  IBAN {p.iban()}  ·  {w['phone']} {s['phone']}", 8.5)
    p.put(44, 806, w["page"], 7.5)


DESIGNS = {1: classic, 2: band, 3: typewriter, 4: letter, 5: sidebar, 6: compact}


def scan(pdf: bytes, seed: int) -> bytes:
    """Prints the page to an image as offices really send them, from a decent scan to a bad fax, in a PDF without text.

    The first version was too clean: every scan of the first 60 was read without a doubt, so the threshold had nothing to do."""
    rng = random.Random(seed)
    document = pypdfium2.PdfDocument(pdf)
    page = document[0].render(scale=rng.uniform(80, 125) / 72).to_pil().convert("L")
    document.close()
    w, h = page.size
    page = page.rotate(rng.uniform(-2.2, 2.2), resample=Image.Resampling.BICUBIC, fillcolor=255)
    page = page.filter(ImageFilter.GaussianBlur(rng.uniform(.3, .8)))
    marks = Image.new("L", (w, h), 0)
    pen = ImageDraw.Draw(marks)
    for _ in range(rng.randint(0, 2)):  # a fold or a dirty roller
        y = rng.randint(h // 8, h * 7 // 8)
        pen.line((0, y, w, y + rng.randint(-6, 6)), fill=rng.randint(50, 130), width=rng.randint(1, 3))
    for _ in range(rng.randint(0, 3)):  # coffee, fingers
        x, y, r = rng.randint(0, w), rng.randint(0, h * 2 // 3), rng.randint(12, 60)
        pen.ellipse((x, y, x + r * 2, y + r), fill=rng.randint(30, 110))
    page = ImageChops.subtract(page, marks.filter(ImageFilter.GaussianBlur(2)))
    small = (w // 2, h // 2)
    grain = Image.frombytes("L", small, bytes(max(0, min(255, int(rng.gauss(26, 16)))) for _ in range(small[0] * small[1]))).resize((w, h))
    page = ImageEnhance.Contrast(ImageChops.subtract(page, grain)).enhance(rng.uniform(.55, .95))
    if rng.random() < .35:  # a fax only knows black and white
        limit = ImageStat.Stat(page).median[0] * rng.uniform(.76, .84)
        page = page.point(lambda value: 255 if value > limit else 0)
    picture = io.BytesIO()
    page.save(picture, "JPEG", quality=rng.randint(28, 55))
    picture.seek(0)
    out = io.BytesIO()
    canvas = Canvas(out, pagesize=A4, invariant=1)
    canvas.setTitle("Document")
    canvas.setAuthor("")
    canvas.drawImage(ImageReader(picture), 0, 0, W, H)
    canvas.showPage()
    canvas.save()
    return out.getvalue()


def draw(bill: dict) -> bytes:
    page = Page(bill)
    DESIGNS[bill["supplier"]["design"]](page)
    pdf = page.finish()
    return scan(pdf, bill["seed"]) if bill["scanned"] else pdf
