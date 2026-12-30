"""Compares the results with the solutions. This is the only module that opens truth/."""
from __future__ import annotations

import json
import random
from collections import Counter
from datetime import date
from pathlib import Path

from . import ai, patterns, reader
from .checks import check, decide, same, value_of
from .erp import DATA, ROOT, Erp

TRUTH = ROOT / "truth" / "solutions.json"
TIMES = ROOT / "runs" / "times.json"
LIMITS = [0.0] + [round(.5 + .05 * n, 2) for n in range(11)]  # 0 is "rules only, no threshold"
METHODS = {"ai": "With AI", "patterns": "Without AI (text patterns)"}


def save_solutions(solutions: dict) -> None:
    TRUTH.parent.mkdir(exist_ok=True)
    lines = ",\n".join(f"{json.dumps(name)}: {json.dumps(answer, ensure_ascii=False)}" for name, answer in solutions.items())
    TRUTH.write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")


def load_solutions() -> dict:
    return json.loads(TRUTH.read_text(encoding="utf-8"))


# --- One row for each invoice ----------------------------------------------------------------------------------------

def rows(method: str, group: str, folder: Path | None = None) -> list[dict]:
    """What a method made of every invoice of a group, next to the solution."""
    solutions, erp = load_solutions(), Erp()
    pages = reader.load(reader.RUNS / "pages.jsonl")
    first, second = (reader.load((folder or reader.RUNS) / f"{model}.jsonl") for model in (ai.READER, ai.SECOND))
    out = []
    for name in reader.groups()[group]:
        truth = solutions[name]
        if name not in pages or (method == "ai" and name not in first):
            raise SystemExit(f"Invoice {name} has not been read yet: python -m clear_or_ask read {group}")
        reading = first[name]["reading"] if method == "ai" else patterns.read(pages[name])
        present = {field: value for field, value in truth["fields"].items() if value is not None}
        row = {"invoice": name, **{key: truth[key] for key in ("kind", "expected", "language", "scanned", "design")}, "fields": sorted(present)}
        if reading is None:  # nothing was read, so a person does everything
            out.append(row | {"read": False, "confidence": 0.0, "rules": ["not_read"], "reasons": ["This one cannot be read without AI."], "misread": []})
            continue
        checked = check(reading, pages[name], erp, second.get(name, {}).get("reading") if method == "ai" else None)
        misread = [field for field, value in truth["fields"].items() if same(field, value_of(reading, field), value) == "no"]
        out.append(row | {"read": True, "confidence": checked["confidence"], "rules": sorted({rule["rule"] for rule in checked["rules"]}),
                          "reasons": decide(checked, 0)["reasons"], "misread": misread})
    return out


def passes(row: dict, limit: float) -> bool:
    return not row["rules"] and row["confidence"] >= limit


def slipped(row: dict) -> bool:
    """An invoice that must not pass alone: it needed a person, or one of its fields is wrong."""
    return row["expected"] == "review" or bool(row["misread"])


# --- The threshold ---------------------------------------------------------------------------------------------------

def table(data: list[dict]) -> list[dict]:
    result = []
    for limit in LIMITS:
        alone = [row for row in data if passes(row, limit)]
        result.append({"limit": limit, "alone": len(alone), "wrong": sum(map(slipped, alone)), "of": len(data)})
    return result


def choose(lines: list[dict]) -> float:
    """Most invoices without a single wrong one; the highest if several do the same; 1.00 if none is clean."""
    clean = [line for line in lines if not line["wrong"]]
    return max(clean, key=lambda line: (line["alone"], line["limit"]))["limit"] if clean else 1.0


def fix_threshold() -> dict:
    tables = {method: table(rows(method, "tune")) for method in METHODS}
    fixed = {"threshold": choose(tables["ai"]), "patterns": choose(tables["patterns"]), "code": reader.code_fingerprint(),
             "asked": ai.asked(), "fixed_on": date.today().isoformat(), "invoices": len(reader.groups()["tune"])}
    reader.THRESHOLD.write_text(json.dumps(fixed, indent=1) + "\n", encoding="utf-8", newline="\n")
    return fixed


# --- The results -----------------------------------------------------------------------------------------------------

def share(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def summary(data: list[dict], limit: float) -> dict:
    alone = [row for row in data if passes(row, limit)]
    wrong = [row for row in alone if slipped(row)]
    fine = [row for row in data if row["expected"] == "ready"]
    bothered = [row for row in fine if not passes(row, limit)]
    seen = [row for row in data if row["read"]]
    fields, misread = Counter(), Counter()
    by: dict[str, dict[str, list[int]]] = {"language": {}, "pdf": {}, "design": {}}
    for row in seen:
        fields.update(row["fields"])
        misread.update(row["misread"])
        for kind, key in (("language", row["language"]), ("pdf", "scanned" if row["scanned"] else "digital"), ("design", "new" if row["design"] in (5, 6) else "known")):
            count = by[kind].setdefault(key, [0, 0])
            count[0] += len(row["misread"])
            count[1] += len(row["fields"])
    why = Counter(rule for row in data for rule in row["rules"])
    why["low_confidence"] = sum(not row["rules"] and row["confidence"] < limit for row in data)
    return {
        "invoices": len(data), "limit": limit, "alone": len(alone), "wrong_alone": len(wrong), "wrong_list": [{k: row[k] for k in ("invoice", "kind", "misread")} for row in wrong],
        "risk_up_to": share(3, len(alone)) if not wrong else None,  # about 95 % sure that the real share is below this
        "to_person": len(data) - len(alone), "why": dict(sorted((k, v) for k, v in why.items() if v)),
        "needless": len(bothered), "fine": len(fine), "needless_list": [{k: row[k] for k in ("invoice", "kind", "misread", "reasons")} | {"confidence": row["confidence"]} for row in bothered],
        "misread": sum(misread.values()), "fields": sum(fields.values()), "misread_by_field": dict(sorted(misread.items())),
        **{f"misread_by_{kind}": {key: {"misread": bad, "fields": all_} for key, (bad, all_) in sorted(counts.items())} for kind, counts in by.items()},
    }


def ai_cost(names: list[str]) -> dict:
    """Tokens that were counted, at the paid price. What was paid is nothing: the free tier was enough."""
    facts = json.loads((DATA / "assumptions.json").read_text(encoding="utf-8"))
    dollars, tokens = 0.0, Counter()
    for model in (ai.READER, ai.SECOND):
        answers, price = reader.load(reader.RUNS / f"{model}.jsonl"), facts["usd_per_million_tokens"][model]
        for name in names:
            if name in answers:
                for way in ("in", "out"):
                    tokens[way] += answers[name]["tokens"][way]
                    dollars += answers[name]["tokens"][way] * price[way] / 1e6
    return {"tokens": dict(tokens), "eur_for_all": round(dollars / facts["usd_per_eur"]["rate"], 4), "eur_per_invoice": round(dollars / facts["usd_per_eur"]["rate"] / len(names), 6)}


def minutes() -> dict | None:
    """Timed work. Until somebody has timed the 40 invoices, there is nothing to show."""
    if not TIMES.exists():
        return None
    solutions = load_solutions()
    times = json.loads(TIMES.read_text(encoding="utf-8"))
    piles: dict[str, list[float]] = {"by_hand_fine": [], "by_hand_doubtful": [], "queue": []}
    right = Counter()
    for item in times:
        expected = solutions[item["invoice"]]["expected"]
        pile = "queue" if item["mode"] == "queue" else "by_hand_fine" if expected == "ready" else "by_hand_doubtful"
        piles[pile].append(item["seconds"] / 60)
        right[item["mode"]] += (item["action"] == "approve") == (expected == "ready")
    if any(not pile for pile in piles.values()):
        return None
    return {"timed": len(times), **{name: round(sum(pile) / len(pile), 2) for name, pile in piles.items()}, "right_by_hand": right["manual"], "right_queue": right["queue"]}


def money_case(data: list[dict], limit: float, cost: dict, timed: dict | None) -> dict:
    """Each group keeps its own rate; the mix of a normal month is an assumption."""
    facts = json.loads((DATA / "assumptions.json").read_text(encoding="utf-8"))
    rate = {}
    for name, expected in (("fine", "ready"), ("exceptions", "review")):
        group = [row for row in data if row["expected"] == expected]
        rate[name] = share(sum(not passes(row, limit) for row in group), len(group))
    mixes = []
    for mix in facts["exception_mixes"]:
        to_person = mix * rate["exceptions"] + (1 - mix) * rate["fine"]
        line = {"exceptions": mix, "to_person": round(to_person, 4)}
        if timed:
            hour, month = facts["hourly_cost_eur"], facts["invoices_per_month"]
            case = cost["eur_per_invoice"] + to_person * timed["queue"] * hour / 60
            hand = (mix * timed["by_hand_doubtful"] + (1 - mix) * timed["by_hand_fine"]) * hour / 60
            line |= {"eur_per_case": round(case, 3), "eur_per_case_by_hand": round(hand, 3), "eur_per_month": round(case * month), "eur_per_month_by_hand": round(hand * month)}
        mixes.append(line)
    return {"rates": rate, "mixes": mixes, "assumptions": facts}


def results() -> dict:
    """Everything that is published. It needs no key, no internet and nothing to install."""
    fixed, out = reader.threshold(), {}
    if not fixed:
        raise SystemExit("Fix the threshold first: python -m clear_or_ask threshold")
    ready = reader.load(reader.RUNS / f"{ai.READER}.jsonl")
    out["threshold"] = fixed
    for group, names in reader.groups().items():
        if not all(name in ready for name in names):
            out[group] = None
            continue
        out[group] = {}
        for method in METHODS:
            data, limit = rows(method, group), fixed["threshold" if method == "ai" else "patterns"]
            digital = [row for row in data if not row["scanned"]]
            out[group][method] = {"all": summary(data, limit), "digital": summary(digital, limit), "table": table(data)}
        out[group]["cost"] = ai_cost(names)
    first = rows("ai", "tune", reader.RUNS / "first-try")
    out["first_try"] = {"invoices": len(first), "with_misread": sum(bool(row["misread"]) for row in first), "table": table(first)}
    out["with_misread"] = sum(bool(row["misread"]) for row in rows("ai", "tune"))
    if out["measure"]:
        timed = minutes()
        out["minutes"] = timed
        out["money"] = money_case(rows("ai", "measure"), fixed["threshold"], out["measure"]["cost"], timed)
    return out


def percent(value: float | None) -> str:
    return "–" if value is None else f"{value:.1%}"


def report(out: dict) -> str:
    lines = [f"Threshold: {name_of(out['threshold']['threshold'])} (patterns: {name_of(out['threshold']['patterns'])}), chosen with {out['threshold']['invoices']} invoices"]
    for group in ("tune", "measure"):
        if not out[group]:
            lines.append(f"{group}: not read yet")
            continue
        for method, title in METHODS.items():
            for part in ("all", "digital"):
                s = out[group][method][part]
                lines.append(f"{group:<8} {title:<27} {part:<8} {s['alone']:>3} of {s['invoices']} passed alone, {s['wrong_alone']} of them wrong; "
                             f"{s['needless']} of {s['fine']} reviewed for nothing; {s['misread']} of {s['fields']} fields misread")
        lines.append(f"{'limit':>12} {'AI alone/wrong':>16} {'patterns alone/wrong':>22}")
        for one, other in zip(out[group]["ai"]["table"], out[group]["patterns"]["table"]):
            lines.append(f"{name_of(one['limit']):>12} {one['alone']:>10} / {one['wrong']:<3} {other['alone']:>16} / {other['wrong']}")
    return "\n".join(lines)


def name_of(limit: float) -> str:
    return "rules only" if limit == 0 else f"{limit:.2f}"


# --- The 40 invoices to time -----------------------------------------------------------------------------------------

def timing_list(seed: int = 40) -> list[dict]:
    """20 by hand (half of them doubtful) and 20 doubtful ones with the queue, in turns. The list does not say which is which."""
    fixed, rng = reader.threshold(), random.Random(seed)
    data = rows("ai", "measure")
    doubtful = [row["invoice"] for row in data if row["expected"] == "review" and not passes(row, fixed["threshold"])]
    fine = [row["invoice"] for row in data if row["expected"] == "ready"]
    doubtful = rng.sample(doubtful, 30)
    by_hand = doubtful[:10] + rng.sample(fine, 10)
    rng.shuffle(by_hand)
    return [{"invoice": name, "mode": mode} for pair in zip(by_hand, doubtful[10:]) for name, mode in zip(pair, ("manual", "queue"))]


def export_times(history: list[dict]) -> int:
    """Copies the timed decisions out of the queue, so that the published minutes can be repeated without it."""
    wanted = {(item["invoice"], item["mode"]) for item in timing_list()}
    times: dict[tuple, dict] = {}
    for row in history:
        key = (row["invoice"], row["mode"])
        if key in wanted and row["action"] in ("approve", "ask", "do_not_post") and key not in times:
            times[key] = {"invoice": row["invoice"], "mode": row["mode"], "action": row["action"], "seconds": row["seconds"]}
    ordered = [times[(item["invoice"], item["mode"])] for item in timing_list() if (item["invoice"], item["mode"]) in times]
    if len(ordered) == len(wanted):
        TIMES.write_text(json.dumps(ordered, indent=0) + "\n", encoding="utf-8", newline="\n")
    return len(ordered)


# --- What the demo and the README show -------------------------------------------------------------------------------

def demo_list(size: int = 24, seed: int = 24) -> list[str]:
    """One of each kind, then the invoices that were read wrong or in doubt, then correct ones in every design."""
    limit, rng = reader.threshold()["threshold"], random.Random(seed)
    data = rows("ai", "measure")
    rng.shuffle(data)
    chosen: list[str] = []
    for kind in dict.fromkeys(row["kind"] for row in sorted(data, key=lambda row: row["kind"])):
        chosen.append(next(row["invoice"] for row in sorted((r for r in data if r["kind"] == kind), key=lambda r: (r["scanned"], bool(r["misread"])))))
    slips = [row["invoice"] for row in data if passes(row, limit) and slipped(row)]
    unsure = [row["invoice"] for row in data if row["expected"] == "ready" and not passes(row, limit)]
    for name in slips + unsure[:5]:
        if name not in chosen:
            chosen.append(name)
    for design in (5, 6, 1, 2, 3, 4) * 4:
        extra = next((row["invoice"] for row in data if row["design"] == design and row["kind"] == "clean" and passes(row, limit) and row["invoice"] not in chosen), None)
        if extra and len(chosen) < size:
            chosen.append(extra)
    return sorted(chosen[:size])


def readme(out: dict) -> dict[str, str]:
    """The blocks of the README that hold numbers."""
    unseen, cost, timed = out["measure"], out["measure"]["cost"], out["minutes"]
    lines = ["| Measured on 140 unseen invoices | Passed alone | Wrong among them | Reviewed for nothing | Fields misread |", "|---|---|---|---|---|"]
    for part, words in (("all", "all"), ("digital", "digital PDFs only")):
        for method, title in METHODS.items():
            s = unseen[method][part]
            lines.append(f"| {title}, {words} | {s['alone']} of {s['invoices']} | {s['wrong_alone']} | {s['needless']} of {s['fine']} | {s['misread']} of {s['fields']} |")
    s = unseen["ai"]["all"]
    if not s["wrong_alone"]:
        lines += ["", f"No wrong invoice in {s['alone']} is not zero risk. With this many, the real share could still be up to about {percent(s['risk_up_to'])} (95 %, 3/n)."]
    table_ = ["| Threshold | 60 to choose: passed / wrong | 140 unseen: passed / wrong | 140 without AI: passed / wrong |", "|---|---|---|---|"]
    for one, two, three in zip(out["tune"]["ai"]["table"], unseen["ai"]["table"], unseen["patterns"]["table"]):
        chosen = " (chosen)" if one["limit"] == out["threshold"]["threshold"] else ""
        table_.append(f"| {name_of(one['limit'])}{chosen} | {one['alone']} / {one['wrong']} | {two['alone']} / {two['wrong']} | {three['alone']} / {three['wrong']} |")
    rules = unseen["ai"]["table"][0]
    at = next(line for line in unseen["ai"]["table"] if line["limit"] == out["threshold"]["threshold"])
    stopped, extra = rules["wrong"] - at["wrong"], rules["alone"] - at["alone"]
    table_ += ["", f"On the 140 unseen invoices the threshold stopped {stopped} of the {rules['wrong']} wrong ones that the rules alone let through, and it left {extra} fewer to pass alone." if rules["wrong"]
               else f"On the 140 unseen invoices the rules alone let no wrong one through, so the threshold had nothing left to stop. It only sent {extra} more to a person. In this test the comparison with the ERP gives the safety, not the confidence number."]
    facts = out["money"]["assumptions"]
    pay = ["| | | |", "|---|---|---|", f"| AI cost per invoice, at the paid price | {cost['eur_per_invoice'] * 100:.3f} cents (I paid €0) | calculated |"]
    if timed:
        pay += [f"| Minutes by hand, correct / doubtful | {timed['by_hand_fine']} / {timed['by_hand_doubtful']} | measured |",
                f"| Minutes for a doubtful one with the queue | {timed['queue']} | measured |",
                f"| Cost of an hour | €{facts['hourly_cost_eur']} | assumed |"]
    for mix in out["money"]["mixes"]:
        money = f"€{mix['eur_per_month']:,} instead of €{mix['eur_per_month_by_hand']:,} a month" if timed else f"about {round(facts['invoices_per_month'] * (1 - mix['to_person'])):,} pass alone"
        pay.append(f"| {facts['invoices_per_month']:,} invoices a month, {mix['exceptions']:.0%} exceptions | {percent(mix['to_person'])} go to a person, {money} | calculated |")
    if not timed:
        pay += ["", "I timed nobody, so there is no saving in euros here. The calculator in the demo works it out with your own minutes."]
    first, flat = out["first_try"], len({(line["alone"], line["wrong"]) for line in out["tune"]["ai"]["table"]}) == 1
    easy = len({(line["alone"], line["wrong"]) for line in first["table"]}) == 1
    story = [f"My first scans were too clean. The AI misread a field in {first['with_misread']} of the {first['invoices']} invoices for choosing the threshold"
             + (", and every threshold gave the same result." if easy else ".")
             + " Before opening the other 140, I made the scans look like the ones offices send: crooked, stained, faxed."
             + f" Then {out['with_misread']} of the {first['invoices']} had a misread field. The first answers are kept in [`runs/first-try`](runs/first-try)."]
    if flat:
        story += ["", "The curve stayed flat, for a better reason: the comparison with the ERP had already stopped every misread invoice in that group."]
    return {"first-try": "\n".join(story), "results": "\n".join(lines), "threshold": "\n".join(table_), "money": "\n".join(pay)}
