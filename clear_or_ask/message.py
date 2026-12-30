"""Prepares the question to the supplier in the language of the invoice. It is a draft: nothing is sent."""
from __future__ import annotations

ASK = {
    "de": {
        "unread": "Teile des Dokuments sind nicht lesbar. Bitte senden Sie es uns noch einmal.",
        "stranger": "Wir haben Ihre Firma noch nicht in unseren Stammdaten. Wer hat bei uns bestellt?",
        "iban": "Die Bankverbindung weicht von der bei uns hinterlegten ab. Wir rufen Sie dazu unter der uns bekannten Nummer an.",
        "no_order": "Wir finden die Bestellnummer nicht. Bitte nennen Sie uns die richtige.",
        "currency": "Die Währung ist eine andere als in unserer Bestellung.",
        "price": "Mindestens ein Preis oder Artikel weicht von unserer Bestellung ab.",
        "quantity": "Es wurde mehr berechnet, als bei uns angekommen ist oder noch offen war.",
        "sum": "Die Beträge ergeben zusammen nicht die ausgewiesene Summe.",
        "duplicate": "Diese Lieferung wurde uns offenbar schon einmal berechnet.",
        "credit": "Die Gutschrift passt nicht zu der genannten Rechnung.",
        "hidden_text": "Das PDF enthält Text, der auf der Seite nicht zu sehen ist. Bitte senden Sie uns eine neue Datei.",
    },
    "en": {
        "unread": "Parts of the document cannot be read. Please send it to us again.",
        "stranger": "Your company is not in our supplier list yet. Who placed the order on our side?",
        "iban": "The bank details differ from the ones we have on file. We will call you on the number we already know.",
        "no_order": "We cannot find the order number. Please tell us the right one.",
        "currency": "The currency is not the one in our order.",
        "price": "At least one price or item differs from our order.",
        "quantity": "The invoice covers more than we received or more than was still open.",
        "sum": "The amounts do not add up to the total shown.",
        "duplicate": "It seems that this delivery was already invoiced.",
        "credit": "The credit note does not match the invoice it names.",
        "hidden_text": "The PDF contains text that cannot be seen on the page. Please send us a new file.",
    },
}


def draft(language: str, number: str | None, rules: list[str]) -> str:
    points = [ASK[language][rule] for rule in dict.fromkeys(rules) if rule in ASK[language]]
    if language == "de":
        start, end = f"Guten Tag,\n\nwir haben eine Frage zu Ihrem Dokument {number or 'ohne Nummer'}:", "Bitte geben Sie uns kurz Bescheid. Bis dahin buchen wir es nicht.\n\nMit freundlichen Grüßen\nKiezgrund Bürobetrieb GmbH"
        points = points or ["Bitte bestätigen Sie uns die Angaben auf dem Dokument."]
    else:
        start, end = f"Hello,\n\nwe have a question about your document {number or 'without a number'}:", "Please let us know. Until then we will not post it.\n\nKind regards\nKiezgrund Bürobetrieb GmbH"
        points = points or ["Please confirm the details on the document."]
    return "\n".join([start, *(f"- {point}" for point in points), "", end])
