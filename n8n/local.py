"""Runs the mail part on this computer, without Docker and without any real mail.

python n8n/local.py          starts everything and waits; type an invoice number to mail it
python n8n/local.py --check  sends test mails, compares what happened, and stops everything

It needs the programs named in n8n/README.md in .cache/. Everything they write stays there too.
"""
from __future__ import annotations

import json
import os
import shutil
import smtplib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
HOME, MAIL, LOGS = CACHE / "n8n", CACHE / "mail", CACHE / "n8n" / "logs"
STATE = HOME / "mail-demo.db"
N8N = HOME / "node_modules" / "n8n" / "bin" / "n8n"
FLOWS = {"coaInvoiceMail01": "1-invoice-by-mail.json", "coaFailed0000001": "2-something-failed.json"}
PORTS = {"review screen": 8770, "n8n": 5678, "n8n's helper": 5679, "invoice mailbox": 3143, "mail in": 3025, "notices": 1025, "notices page": 8025}
ENV = os.environ | {
    "N8N_USER_FOLDER": str(HOME), "TEMP": str(CACHE / "tmp"), "TMP": str(CACHE / "tmp"), "TMPDIR": str(CACHE / "tmp"), "N8N_LISTEN_ADDRESS": "127.0.0.1", "N8N_PORT": "5678",
    "N8N_DIAGNOSTICS_ENABLED": "false", "N8N_VERSION_NOTIFICATIONS_ENABLED": "false", "N8N_TEMPLATES_ENABLED": "false", "N8N_PERSONALIZATION_ENABLED": "false",
    "GENERIC_TIMEZONE": "Europe/Berlin", "PYTHONUTF8": "1", "MP_DISABLE_VERSION_CHECK": "true"}
running: list[subprocess.Popen] = []


def start(name: str, *command: object) -> None:
    log = open(LOGS / f"{name}.log", "w", encoding="utf-8")
    running.append(subprocess.Popen([str(part) for part in command], cwd=ROOT, env=ENV, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL))


def stop() -> None:
    for process in reversed(running):
        if os.name == "nt":  # n8n has a helper process that would stay behind
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        else:
            process.terminate()
        process.wait()
    running.clear()


def in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def until(what: str, true, seconds: float = 60) -> object:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = true()
        if found:
            return found
        time.sleep(0.5)
    raise SystemExit(f"Gave up waiting for: {what}. See {LOGS}")


def get(url: str) -> object:
    try:
        with urllib.request.urlopen(url, timeout=5) as answer:
            return json.loads(answer.read() or b"null")
    except (urllib.error.URLError, ConnectionError, TimeoutError, ValueError):
        return None


def n8n(*words: str) -> None:
    done = subprocess.run([shutil.which("node"), str(N8N), *words], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise SystemExit(f"n8n {words[0]} failed:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")


def review() -> None:
    start("review", sys.executable, "-m", "clear_or_ask", "serve", "--state", STATE)
    until("the review screen", lambda: get("http://127.0.0.1:8770/health"))


def up() -> None:
    java = next((p for p in MAIL.glob("java/*/bin/java*") if p.name in ("java", "java.exe")), None)
    mailpit = next((p for p in MAIL.glob("mailpit/mailpit*") if p.suffix in ("", ".exe")), None)
    if not (N8N.exists() and java and mailpit and (MAIL / "greenmail.jar").exists()):
        raise SystemExit("Something is not installed. n8n/README.md says what goes where.")
    busy = [f"{name} ({port})" for name, port in PORTS.items() if in_use(port)]
    if busy:
        raise SystemExit("Already in use, close it first: " + ", ".join(busy))
    LOGS.mkdir(parents=True, exist_ok=True)
    (CACHE / "tmp").mkdir(exist_ok=True)
    for old in HOME.glob("mail-demo.db*"):  # the mailbox starts empty, so the queue does too
        old.unlink()
    start("greenmail", java, "-Dgreenmail.setup.test.smtp", "-Dgreenmail.setup.test.imap", "-Dgreenmail.hostname=127.0.0.1", "-Dgreenmail.users=invoices:invoices@kiezgrund.example", "-jar", MAIL / "greenmail.jar")
    start("mailpit", mailpit, "--listen", "127.0.0.1:8025", "--smtp", "127.0.0.1:1025")
    review()
    until("the mail servers", lambda: in_use(3143) and in_use(3025) and in_use(1025))
    n8n("import:credentials", f"--input={ROOT / 'n8n' / 'demo' / 'mailboxes.json'}")
    for number, file in reversed(FLOWS.items()):
        n8n("import:workflow", f"--input={ROOT / 'n8n' / file}")
        n8n("publish:workflow", f"--id={number}")
    start("n8n", shutil.which("node"), N8N, "start")
    until("n8n", lambda: "Editor is now accessible" in (LOGS / "n8n.log").read_text(encoding="utf-8", errors="replace") and get("http://127.0.0.1:5678/healthz/readiness"), 120)


def send(subject: str, *files: tuple[str, bytes]) -> None:
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = "supplier@example.com", "invoices@kiezgrund.example", subject
    mail.set_content("Please find our invoice attached.")
    for name, data in files:
        mail.add_attachment(data, maintype="application", subtype="pdf", filename=name)
    with smtplib.SMTP("127.0.0.1", 3025, timeout=10) as server:
        server.send_message(mail)


def invoice(name: str) -> tuple[str, bytes]:
    return f"{name}.pdf", (ROOT / "data" / "invoices" / f"{name}.pdf").read_bytes()


def notices() -> list[dict]:
    found = (get("http://127.0.0.1:8025/api/v1/messages?limit=200") or {}).get("messages", [])
    return [{"to": m["To"][0]["Address"], "subject": m["Subject"], "text": get(f"http://127.0.0.1:8025/api/v1/message/{m['ID']}")["Text"].replace("\r", "")} for m in reversed(found)]


def cases() -> dict[str, str]:
    return {case["invoice"]: case["status"] for case in get("http://127.0.0.1:8770/api/cases") or []}


def check() -> bool:
    good = True

    def say(what: str, right: bool) -> None:
        nonlocal good
        good &= right
        print(("ok      " if right else "WRONG   ") + what, flush=True)

    def after(count: int) -> list[dict]:
        until(f"{count} notices", lambda: len(notices()) >= count, 45)
        return notices()

    send("Invoice", invoice("003"))
    got = after(1)
    say("a doubtful invoice by mail is in the queue, and a person is told why", cases() == {"003": "review"} and got[0]["to"].startswith("accounts@") and "003" in got[0]["subject"])
    print("        " + got[0]["text"].strip().replace("\n", "\n        "))

    send("Invoice, sent again", invoice("003"))
    send("Two invoices", invoice("197"), invoice("200"))
    got = after(2)
    until("the three cases", lambda: len(cases()) == 3)
    say("two PDFs in one mail are two cases, and the correct one makes no noise", cases() == {"003": "review", "197": "ready", "200": "review"} and "200" in got[1]["subject"])

    send("Not one of ours", ("strange.pdf", b"%PDF-1.4 not an invoice"), invoice("198"))
    send("Forgot the file")
    until("the two failures", lambda: all(any(words in n["text"] for n in notices()) for words in ("strange.pdf", "no PDF", "Every invoice from")), 45)
    failed = [n for n in notices() if n["to"].startswith("operations@")]
    until("invoice 198", lambda: "198" in cases())
    say("a PDF that is refused and a mail without a PDF are told to operations, with step and cause",
        any("strange.pdf" in n["text"] for n in failed) and any("no PDF" in n["text"] for n in failed) and all("Step: Hand over the PDF" in n["text"] for n in failed))
    for n in failed:
        print("        " + n["text"].strip().replace("\n", "\n        "))

    before = len(notices())
    program = running.pop(2)  # the review screen
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(program.pid)], capture_output=True)
    else:
        program.terminate()
    program.wait()
    send("While the program is down", invoice("199"))
    got = after(before + 1)
    say("with Clear or Ask switched off, operations hear about it", got[-1]["to"].startswith("operations@") and "199.pdf" in got[-1]["text"])
    print("        " + got[-1]["text"].strip().replace("\n", "\n        "))

    review()
    send("Sent again", invoice("199"))
    until("invoice 199", lambda: "199" in cases(), 45)
    say("back on and sent again, the invoice that failed arrives", True)

    time.sleep(3)
    repeated = [n for n in notices() if "003" in n["subject"]]
    say("the invoice that came twice is one case and one notice", list(cases()).count("003") == 1 and len(repeated) == 1)
    return good


def main() -> int:
    try:
        up()
        if "--check" in sys.argv:
            return 0 if check() else 1
        print("Review screen  http://localhost:8770\nn8n            http://localhost:5678\nNotices        http://localhost:8025\n\nType an invoice number (001 to 200) to mail it, or nothing to stop.")
        while name := input("> ").strip():
            if (ROOT / "data" / "invoices" / f"{name}.pdf").is_file():
                send(f"Invoice {name}", invoice(name))
            else:
                print("There is no such invoice")
        return 0
    except (KeyboardInterrupt, EOFError):
        return 0
    finally:
        stop()


if __name__ == "__main__":
    sys.exit(main())
