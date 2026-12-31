# Clear or Ask

**Which supplier invoices can pass without anybody looking at them, and how do you know?**

An invented company in Berlin gets about 1,200 supplier invoices a month. Gemini reads each PDF, Python compares it with the ERP, and a person decides whatever is doubtful. This project measures how far that can be trusted.

![The review screen: the invoice on the left, what was read and the reason to ask on the right](docs/media/review.png)

### [▶ Try the demo](https://asrtech-dev.github.io/clear-or-ask/) (nothing to install)

## Results

<!-- results -->
| Measured on 140 unseen invoices | Passed alone | Wrong among them | Reviewed for nothing | Fields misread |
|---|---|---|---|---|
| With AI, all | 79 of 140 | 0 | 12 of 91 | 35 of 1684 |
| Without AI (text patterns), all | 51 of 140 | 0 | 40 of 91 | 97 of 1262 |
| With AI, digital PDFs only | 70 of 105 | 0 | 0 of 70 | 0 of 1262 |
| Without AI (text patterns), digital PDFs only | 51 of 105 | 0 | 19 of 70 | 97 of 1262 |

No wrong invoice in 79 is not zero risk. With this many, the real share could still be up to about 3.8% (95 %, 3/n).
<!-- /results -->

An invoice counts as wrong if it needed a person or if a single field was misread. Patterns without AI cannot read a scan, so every scan goes to a person. That is why the comparison is shown with and without them.

I created the invoices and the ERP to build and measure the whole process end to end.

## How it works

```mermaid
flowchart LR
    mail["n8n<br>collects the PDF"] --> read["Gemini 3.5 Flash-Lite<br>copies values and quotes"]
    read --> sure["Python<br>quote on the page? format? sums?"]
    sure --> erp["Python + SQLite<br>supplier, order, delivery,<br>earlier invoices"]
    erp -->|nothing wrong| ready["Ready to post"]
    erp -->|any doubt| person["Review screen<br>a person approves,<br>corrects or asks"]
```

n8n takes the PDF out of the mail, hands it over and tells a person about a doubtful one. If something fails, a second workflow says at which step and why. The same mail twice is one case. For the measurement the PDFs came from the folder `data/invoices`. [How to try the mail part](n8n/README.md).

- **The AI has no say.** It copies what is printed and the words that show it. It never sees the ERP, and its answer format has no field for an opinion.
- **Two gates.** A broken rule (other IBAN, unknown supplier, already booked, more billed than delivered) goes to a person with any confidence. The confidence only answers another question: did we read the paper well?
- **Scans are read twice.** There is no text to look the quote up in, so a second model (Gemini 3.1 Flash-Lite) has to read the same.
- **Nothing is paid or refused automatically.** The only automatic end is "ready to post".
- **A changed IBAN needs a phone call** to a number that was already known, not the one on the invoice.

## Why this threshold?

The confidence of an invoice is the product of the confidence of its fields, so small doubts add up. The threshold was chosen with 60 invoices, by a rule written before the first reading: the one that lets most invoices pass without a single wrong one, and the strictest if several do the same. Until it was saved in `threshold.json`, the program refused to open the other 140.

<!-- threshold -->
| Threshold | 60 to choose: passed / wrong | 140 unseen: passed / wrong | 140 without AI: passed / wrong |
|---|---|---|---|
| rules only | 33 / 0 | 81 / 0 | 51 / 0 |
| 0.50 | 33 / 0 | 81 / 0 | 51 / 0 |
| 0.55 | 33 / 0 | 81 / 0 | 51 / 0 |
| 0.60 | 33 / 0 | 81 / 0 | 51 / 0 |
| 0.65 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.70 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.75 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.80 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.85 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.90 | 33 / 0 | 79 / 0 | 51 / 0 |
| 0.95 | 33 / 0 | 79 / 0 | 51 / 0 |
| 1.00 (chosen) | 33 / 0 | 79 / 0 | 51 / 0 |

On the 140 unseen invoices the rules alone let no wrong one through, so the threshold had nothing left to stop. It only sent 2 more to a person. In this test the comparison with the ERP gives the safety, not the confidence number.
<!-- /threshold -->

"Rules only" is the honest rival: no threshold at all.

## What it would save

<!-- money -->
| | | |
|---|---|---|
| AI cost per invoice, at the paid price | 0.235 cents (I paid €0) | calculated |
| 1,200 invoices a month, 10% exceptions | 21.9% go to a person, about 938 pass alone | calculated |
| 1,200 invoices a month, 20% exceptions | 30.6% go to a person, about 833 pass alone | calculated |
| 1,200 invoices a month, 30% exceptions | 39.2% go to a person, about 729 pass alone | calculated |

I timed nobody, so there is no saving in euros here. The calculator in the demo works it out with your own minutes.
<!-- /money -->

The test has more exceptions than a normal month, on purpose. So the projection takes the rate of each group and applies it to three assumed mixes.

## What went wrong first

<!-- first-try -->
My first scans were too clean. The AI misread a field in 1 of the 60 invoices for choosing the threshold, and every threshold gave the same result. Before opening the other 140, I made the scans look like the ones offices send: crooked, stained, faxed. Then 8 of the 60 had a misread field. The first answers are kept in [`runs/first-try`](runs/first-try).

The curve stayed flat, for a better reason: the comparison with the ERP had already stopped every misread invoice in that group.
<!-- /first-try -->

## Run it

The numbers and the demo need Python 3.11 or newer and nothing else:

```bash
python -m clear_or_ask measure      # the numbers above, no key and no internet
python -m http.server 8088 -d docs  # the demo at http://localhost:8088
python -m unittest                  # the tests
```

To create the PDFs, read them or open the review screen: `pip install -r requirements.txt`, then

```bash
python -m clear_or_ask make         # the same 200 PDFs again
python -m clear_or_ask triage       # fill the queue
python -m clear_or_ask serve        # the review screen at http://localhost:8770
python -m clear_or_ask key          # asks for a Gemini key in a window and keeps it in memory
python -m clear_or_ask read tune    # in another terminal
```

## What it does not prove

- The same AI assistant (Claude) helped to write the invoices and the code. Two of the six invoice designs only appear in the 140, but real suppliers vary more.
- "Ready to post" does not check every tax requirement and does not choose the accounts.
- German companies are moving to e-invoices with structured data. Reading PDFs with AI will matter less there; the checks, the queue and the log will not.
- Before real use it needs logins, the paid Gemini API with a data processing agreement, legal archiving, and two people for every change of an IBAN.

## Who made it

**Alejandro Sánchez Ramírez**, AI Agents & Automation Specialist and Business Analyst in Berlin. I made this project with Claude Code.
[LinkedIn](https://www.linkedin.com/in/sralejandrodeutschland/) · [Portfolio](https://asrtech-dev.github.io) · [Written vs. Done](https://github.com/ASRtech-dev/written-vs-done)
