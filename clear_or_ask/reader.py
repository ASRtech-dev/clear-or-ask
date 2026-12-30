"""Reads invoices one by one and keeps every answer in runs/. A run that was cut off continues where it stopped."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from . import ai
from .erp import DATA, ROOT

RUNS = ROOT / "runs"
THRESHOLD = ROOT / "threshold.json"
FROZEN = ("ai.py", "checks.py", "erp.py", "document.py", "patterns.py")  # what may not change between choosing the threshold and measuring


class NotYet(RuntimeError):
    """The measuring invoices stay closed until the threshold is fixed."""


def groups() -> dict[str, list[str]]:
    return json.loads((DATA / "groups.json").read_text(encoding="utf-8"))


def code_fingerprint() -> str:
    folder = Path(__file__).parent
    code = b"".join((folder / name).read_bytes().replace(b"\r\n", b"\n") for name in FROZEN if (folder / name).exists())
    return hashlib.sha256(code).hexdigest()[:16]


def threshold() -> dict | None:
    return json.loads(THRESHOLD.read_text(encoding="utf-8")) if THRESHOLD.exists() else None


def open_invoice(name: str) -> bytes:
    """The only way to an invoice. The 140 that measure cannot be opened before the threshold is fixed."""
    if name not in groups()["tune"]:
        fixed = threshold()
        if not fixed:
            raise NotYet(f"Invoice {name} belongs to the measuring group. Fix the threshold first: python -m clear_or_ask threshold")
        if fixed["code"] != code_fingerprint():
            raise NotYet("The code changed after the threshold was fixed. Fix it again before measuring.")
    return (DATA / "invoices" / f"{name}.pdf").read_bytes()


def load(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    return {line["invoice"]: line for line in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def save(path: Path, answers: dict[str, dict]) -> None:
    path.parent.mkdir(exist_ok=True)
    draft = path.with_suffix(".partial.json")
    draft.write_text("".join(json.dumps(answers[name], ensure_ascii=False) + "\n" for name in sorted(answers)), encoding="utf-8", newline="\n")
    draft.replace(path)


def look_at(names: list[str]) -> dict[str, dict]:
    """What each PDF shows, without any AI."""
    from .document import look
    path = RUNS / "pages.jsonl"
    pages = load(path)
    new = [name for name in names if name not in pages]
    for name in new:
        pages[name] = {"invoice": name, **look(open_invoice(name))}
    if new:
        save(path, pages)
    return pages


def read_with(model: str, names: list[str], address: str, key: str | None, pause: float = 4.3, call=ai.read, at_once: int = 3) -> None:
    """The free tier allows 15 requests a minute: one starts every few seconds, and up to three wait for their answer."""
    path = RUNS / f"{model}.jsonl"
    answers = load(path)
    waiting = [name for name in names if answers.get(name, {}).get("asked") != ai.asked()]
    lock, done, problems = threading.Lock(), [], []

    def work(name: str) -> None:
        if problems:  # the day is over: the rest waits for the next run
            return
        try:
            fields, tokens = call(open_invoice(name), model, address, key)
        except RuntimeError as error:
            problems.append(error)
            return
        with lock:
            answers[name] = {"invoice": name, "asked": ai.asked(), "read_on": date.today().isoformat(), "tokens": tokens, "reading": fields}
            save(path, answers)
            done.append(name)
            print(f"  {model}  {len(done)}/{len(waiting)}  invoice {name}", flush=True)

    with ThreadPoolExecutor(at_once) as pool:
        for name in waiting:
            if problems:
                break
            pool.submit(work, name)
            time.sleep(pause)
    if problems:
        raise problems[0]


def read(names: list[str], address: str, key: str | None = None) -> list[str]:
    """Both models at the same time; each has its own limit. Returns what went wrong."""
    pages, problems = look_at(names), []

    def work(model: str, mine: list[str]) -> None:
        try:
            read_with(model, mine, address, key)
        except RuntimeError as error:
            problems.append(f"{model}: {error}")

    jobs = [threading.Thread(target=work, args=(ai.READER, names)), threading.Thread(target=work, args=(ai.SECOND, [name for name in names if pages[name]["scanned"]]))]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join()
    return problems
