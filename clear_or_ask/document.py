"""Reads what a PDF really shows: visible words with their place, and any text that is there but cannot be seen."""
from __future__ import annotations

import io
from pathlib import Path

import pypdfium2

SCALE = 2  # pixels per point when looking whether a word can be seen
CONTRAST = 40  # of 255; less than this between a word and its background is invisible
SMALLEST = 3  # points; nobody reads text smaller than this


def _words(page) -> list[dict]:
    """Words in the order of the file. Boxes are x0, top, x1, bottom in points from the top left corner."""
    text, height = page.get_textpage(), page.get_height()
    words, current = [], None
    for n in range(text.count_chars()):
        char = text.get_text_range(n, 1)
        if not char.strip():
            current = None
            continue
        left, bottom, right, top = text.get_charbox(n, loose=True)
        box = [left, height - top, right, height - bottom]
        if current and abs(box[1] - current["box"][1]) < 2 and -4 < box[0] - current["box"][2] < (box[3] - box[1]) * .3:
            current["text"] += char
            current["box"] = [current["box"][0], min(current["box"][1], box[1]), box[2], max(current["box"][3], box[3])]
        else:
            current = {"text": char, "box": box}
            words.append(current)
    return words


def _can_be_seen(box: list[float], picture, width: float, height: float) -> bool:
    left, top, right, bottom = box
    if right <= 0 or bottom <= 0 or left >= width or top >= height or bottom - top < SMALLEST:
        return False
    area = picture.crop((max(0, int(left * SCALE)), max(0, int(top * SCALE)), int(right * SCALE) + 1, int(bottom * SCALE) + 1))
    dark, light = area.getextrema()
    return light - dark >= CONTRAST


def _as_lines(words: list[dict]) -> str:
    """The words as a person reads them: row by row, left to right."""
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["box"][1] + w["box"][3])):
        middle = (word["box"][1] + word["box"][3]) / 2
        if rows and abs(middle - sum(rows[-1][0]["box"][1::2]) / 2) < 3:
            rows[-1].append(word)
        else:
            rows.append([word])
    return "\n".join(" ".join(w["text"] for w in sorted(row, key=lambda w: w["box"][0])) for row in rows)


def look(pdf: bytes | Path) -> dict:
    """The words of the first page as [text, x0, top, x1, bottom], with places from 0 to 1."""
    document = pypdfium2.PdfDocument(pdf)
    try:
        page = document[0]
        width, height = page.get_size()
        words = _words(page)
        picture = page.render(scale=SCALE).to_pil().convert("L")
        visible, hidden = [], []
        for word in words:
            (visible if _can_be_seen(word["box"], picture, width, height) else hidden).append(word)
    finally:
        document.close()
    size = (width, height, width, height)
    return {
        "scanned": not words,
        "rows": _as_lines(visible),
        "words": [[w["text"], *(round(value / side, 4) for value, side in zip(w["box"], size))] for w in visible],
        "hidden": " ".join(w["text"] for w in hidden),
    }


def picture(pdf: bytes | Path, scale: float = 1.7, quality: int = 78) -> bytes:
    """The first page as a JPEG, for the review screen."""
    document = pypdfium2.PdfDocument(pdf)
    try:
        page = document[0].render(scale=scale).to_pil().convert("RGB")
    finally:
        document.close()
    out = io.BytesIO()
    page.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()
