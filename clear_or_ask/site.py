"""Writes the data of the demo page and the numbers of the README. Nothing here talks to a model."""
from __future__ import annotations

import json

from . import ai, measure, reader
from .checks import check, decide
from .desk import describe
from .erp import DATA, ROOT, Erp

DOCS = ROOT / "docs"
README = ROOT / "README.md"


def cases(names: list[str], limit: float) -> list[dict]:
    pages = reader.load(reader.RUNS / "pages.jsonl")
    first, second = (reader.load(reader.RUNS / f"{model}.jsonl") for model in (ai.READER, ai.SECOND))
    erp, out = Erp(), []
    for name in sorted(names):
        reading, other = first[name]["reading"], second.get(name, {}).get("reading")
        checked = check(reading, pages[name], erp, other)
        verdict = decide(checked, limit)
        out.append({"invoice": name, **verdict, "confidence": checked["confidence"], "limit": limit, "log": [], **describe(reading, checked, pages[name], other)})
    erp.close()
    return out


def in_readme(name: str, text: str) -> None:
    """The numbers between two marks come from the measurement, never from hand."""
    before, rest = README.read_text(encoding="utf-8").split(f"<!-- {name} -->")
    _, after = rest.split(f"<!-- /{name} -->")
    README.write_text(f"{before}<!-- {name} -->\n{text}\n<!-- /{name} -->{after}", encoding="utf-8", newline="\n")


def write_site() -> None:
    out = measure.results()
    names = measure.demo_list()
    (DOCS / "data").mkdir(parents=True, exist_ok=True)
    (DOCS / "invoices").mkdir(exist_ok=True)
    erp = Erp()
    for name, data in {"results": out, "demo": cases(names, out["threshold"]["threshold"]), "erp": erp.everything()}.items():
        (DOCS / "data" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    erp.close()
    missing = [name for name in names if not (DOCS / "invoices" / f"{name}.jpg").exists()]
    if missing:
        from .document import picture
        for name in missing:
            (DOCS / "invoices" / f"{name}.jpg").write_bytes(picture(DATA / "invoices" / f"{name}.pdf", 1.5, 72))
    if README.exists():
        for name, text in measure.readme(out).items():
            in_readme(name, text)
