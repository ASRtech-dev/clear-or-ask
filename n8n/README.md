# The mail part, with n8n

| File | Starts | Does |
|---|---|---|
| `1-invoice-by-mail.json` | When a mail arrives | Hands every PDF to Clear or Ask and tells a person about the new doubtful ones |
| `2-something-failed.json` | When the other one fails | Tells operations at which step and why |

- **The same invoice twice is one case.** The PDF is recognised by its fingerprint, so a repeated mail changes nothing and sends no second notice.
- **n8n cannot decide.** It hands over invoices. Approving is only possible on the review screen.
- **It does not have the Gemini key.** For the 200 invoices of this project it uses the saved readings. Any other PDF is refused, and operations are told.
- **A failure is not repeated by itself.** Operations are told, and the mail has to be sent to the mailbox again. Doing that too often does no harm.

## Try it, without Docker

Only for a try on your own computer: the npm version of n8n is no longer the recommended one, and many of its packages have known weaknesses. Everything listens on this computer only and stops when you close it. For real work, use the Docker version.

It uses a pretend mailbox (GreenMail) and a pretend outbox (Mailpit). No mail leaves the computer.

1. Install n8n in `.cache/n8n` (Node 24): `npm install --prefix .cache/n8n n8n@2.50.22`
2. Put these in `.cache/mail`: [GreenMail standalone 2.1.3](https://repo1.maven.org/maven2/com/icegreen/greenmail-standalone/2.1.3/) as `greenmail.jar`, [Java 21](https://adoptium.net/temurin/releases/?version=21) (JRE, zip) unpacked in `java/`, and [Mailpit](https://github.com/axllent/mailpit/releases) unpacked in `mailpit/`.
3. `python n8n/local.py` starts everything. Type an invoice number to mail it.
4. `python n8n/local.py --check` sends the test mails and says whether each one did what it should.

To use the two workflows in your own n8n, import them, choose your mail accounts and change the addresses. `demo/mailboxes.json` only holds the made-up login of the pretend mailbox.
