// The same two gates as clear_or_ask/checks.py, so that the demo can repeat them after a correction without a server.
// A test runs both versions on the same invoices and fails if they ever disagree.
(function (root) {
const NOT_PROVED = 0.4, LOOSELY_PROVED = 0.05, BAD_FORMAT = 0.3, DOES_NOT_FIT = 0.2, CANNOT_CHECK = 0.08, HIGH_AMOUNT = 5000;
const CURRENCIES = ["EUR", "USD", "GBP", "CHF", "PLN", "SEK", "DKK", "CZK", "NOK", "HUF"];
const VAT = { DE: /^\d{9}$/, NL: /^\d{9}B\d\d$/, DK: /^\d{8}$/, IE: /^\d{7}[A-Z]{1,2}$/, FR: /^\w\w\d{9}$/, PL: /^\d{10}$/, IT: /^\d{11}$/, CZ: /^\d{8,10}$/, SE: /^\d{12}$/, ES: /^\w\d{7}\w$/, AT: /^U\d{8}$/, BE: /^\d{10}$/ };
const NAMES = { type: "document type", supplier: "supplier", vat_id: "VAT ID", number: "invoice number", date: "date", order: "order number", currency: "currency", iban: "IBAN", lines: "invoice lines", net: "net amount", vat: "VAT amount", total: "total", original: "original invoice" };
const squeeze = (text) => String(text ?? "").replace(/[^\p{L}\p{N}]/gu, "").toUpperCase();
const cents = (value) => (value === null || value === undefined || value === "" || Number.isNaN(Number(value)) ? null : Math.round(Number(value) * 100));
const money = (value, currency = "EUR") => `${(value / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`;
const shape = (number) => String(number ?? "").split(/\s+/).filter(Boolean).join(" ").replace(/\d/g, "9").replace(/\p{L}/gu, "A");
const sum = (list) => list.reduce((a, b) => a + b, 0);

function validIban(iban) {
  const text = squeeze(iban);
  if (!/^[A-Z]{2}\d\d[A-Z0-9]{11,30}$/.test(text) || (text.startsWith("DE") && text.length !== 22)) return false;
  let rest = 0;
  for (const c of text.slice(4) + text.slice(0, 4)) for (const d of String(parseInt(c, 36))) rest = (rest * 10 + Number(d)) % 97;
  return rest === 1;
}

function hasFormat(name, value) {
  if (name === "date") {
    const day = /^\d{4}-\d\d-\d\d$/.test(value) ? new Date(`${value}T00:00:00Z`) : null;
    return !!day && !Number.isNaN(day.getTime()) && day.toISOString().startsWith(value) && value >= "2020" && value < "2031";
  }
  if (name === "iban") return validIban(value);
  if (name === "currency") return CURRENCIES.includes(value);
  if (name === "vat_id") { const text = squeeze(value); return !!VAT[text.slice(0, 2)] && VAT[text.slice(0, 2)].test(text.slice(2)); }
  if (name === "type") return ["invoice", "credit_note"].includes(value);
  if (name === "lines") return value.every((l) => l.article && ["quantity", "price", "amount"].every((k) => cents(l[k]) !== null));
  if (["net", "vat", "total"].includes(name)) return cents(value) !== null;
  return ["number", "order", "original"].includes(name) ? /\d/.test(String(value)) : !!value;
}

// values: field -> value; proofs: field -> "yes" | "loosely" | "no"; erp: { suppliers, orders, booked }
function check(values, proofs, erp, page) {
  const got = (name) => { const v = values[name]; return v === undefined || v === "" || (name === "lines" && !(v || []).length) ? null : v; };
  const lines = (got("lines") || []).map((l) => ({ article: l.article, quantity: cents(l.quantity), price: cents(l.price), amount: cents(l.amount) }));
  const readable = lines.length > 0 && lines.every((l) => l.quantity !== null && l.price !== null && l.amount !== null);
  const [net, vat, total] = ["net", "vat", "total"].map((n) => cents(got(n)));
  const currency = got("currency") || "", credit = got("type") === "credit_note";
  const vatKey = squeeze(got("vat_id")), nameKey = squeeze(got("supplier"));
  const byVat = erp.suppliers.find((s) => vatKey && squeeze(s.vat_id) === vatKey), byName = erp.suppliers.find((s) => nameKey && squeeze(s.name) === nameKey);
  const supplier = byVat && byName && byVat.id === byName.id ? byVat : null, likely = supplier || byVat || byName || null;
  const order = got("order") ? erp.orders.find((o) => squeeze(o.number) === squeeze(got("order"))) || null : null;
  const booked = likely ? erp.booked.filter((b) => b.supplier === likely.id) : [];
  const rules = [], fits = {};
  const broken = (rule, field, text) => rules.push({ rule, field, text });

  const missing = ["type", "supplier", "number", "date", "currency", "iban", "lines", "net", "vat", "total"].filter((n) => got(n) === null).map((n) => NAMES[n]);
  if (missing.length || !readable || [net, vat, total].includes(null)) broken("unread", readable ? "total" : "lines", `Not everything could be read: ${missing.join(", ") || "an amount"}.`);
  if (!likely) broken("stranger", "supplier", "This supplier is not on file.");
  else if (!supplier) broken("stranger", byName ? "vat_id" : "supplier", `The ${byName ? "VAT ID" : "name"} is not the one on file for ${likely.name}.`);
  fits.supplier = likely ? !!byName : null;
  fits.vat_id = likely ? !!byVat : null;
  fits.iban = likely ? squeeze(got("iban")) === squeeze(likely.iban) : null;
  if (likely && !fits.iban) broken("iban", "iban", "The IBAN is not the one on file.");

  if (!order) broken("no_order", "order", got("order") ? "This order number does not exist." : "There is no order number on the invoice.");
  else if (likely && order.supplier !== likely.id) broken("no_order", "order", "This order belongs to another supplier.");
  fits.order = got("order") ? !!order && (!likely || order.supplier === likely.id) : null;
  fits.currency = order ? currency === order.currency : null;
  if (order && !fits.currency) broken("currency", "currency", `The order is in ${order.currency}, the invoice in ${currency || "an unknown currency"}.`);
  let knownArticles = true;
  if (order && readable) {
    const onOrder = new Map(order.lines.map((l) => [squeeze(l.article), l])), billed = new Map();
    for (const l of lines) {
      const o = onOrder.get(squeeze(l.article));
      if (!o) { knownArticles = false; broken("price", "lines", `${l.article || "One line"} is not on the order.`); continue; }
      if (l.price !== o.price) broken("price", "lines", `${l.article} costs ${money(l.price, currency)}. The order says ${money(o.price, order.currency)}.`);
      billed.set(o, (billed.get(o) || 0) + l.quantity);
    }
    for (const [o, quantity] of billed) {
      if (!credit && quantity > (o.delivered - o.billed) * 100) broken("quantity", "lines", `${o.article}: ${quantity / 100} billed, but ${o.delivered} delivered${o.billed ? ` and ${o.billed} already billed` : ""}.`);
    }
  }

  const slack = Math.min(Math.max(lines.length, 1), 5);
  fits.lines = fits.net = fits.vat = fits.total = false;
  if (readable && ![net, vat, total].includes(null)) {
    const rate = vatKey.startsWith("DE") ? 19 : 0, adds = sum(lines.map((l) => l.amount));
    const rowsFit = lines.every((l) => Math.abs((l.quantity * l.price) / 100 - l.amount) <= 1);
    fits.net = Math.abs(adds - net) <= slack;
    fits.vat = Math.abs((net * rate) / 100 - vat) <= slack;
    fits.total = Math.abs(net + vat - total) <= slack;
    fits.lines = rowsFit && fits.net && !order ? null : rowsFit && fits.net && knownArticles;
    if (!rowsFit) broken("sum", "lines", "Quantity times price does not give the amount of a line.");
    if (!fits.net) broken("sum", "net", `The lines add up to ${money(adds, currency)}, not ${money(net, currency)}.`);
    if (!fits.vat) broken("sum", "vat", `${rate} % of the net amount is ${money(Math.round((net * rate) / 100), currency)}, not ${money(vat, currency)}.`);
    if (!fits.total) broken("sum", "total", `Net plus VAT is ${money(net + vat, currency)}, not ${money(total, currency)}.`);
    if (Math.abs(total) >= HIGH_AMOUNT * 100) broken("high_amount", "total", `Every invoice from ${HIGH_AMOUNT.toLocaleString("en-US")} ${currency} needs a second look.`);
  }

  let twin = got("number") ? booked.find((b) => squeeze(b.number) === squeeze(got("number"))) : null;
  if (twin) broken("duplicate", "number", `Invoice ${twin.number} from this supplier was booked on ${twin.booked_date}.`);
  else {
    twin = order && booked.find((b) => b.total === total && b.booked_date === got("date") && b.order_number === order.number);
    if (twin) broken("duplicate", "number", `Same amount, date and order as ${twin.number}, which is already booked.`);
  }
  fits.number = booked.length ? booked.some((b) => shape(b.number) === shape(got("number"))) : null;

  const original = got("original") ? booked.find((b) => squeeze(b.number) === squeeze(got("original"))) || null : null;
  if (credit) {
    fits.original = likely ? !!original : null;
    if (!original) broken("credit", "original", "The credit note does not name an invoice that is booked.");
    else if (total !== null) {
      const before = sum(booked.filter((b) => b.original && squeeze(b.original) === squeeze(original.number)).map((b) => b.total));
      if (-total > original.total + before) broken("credit", "total", `The credit is higher than what is left of invoice ${original.number}.`);
    }
  }
  fits.type = total !== null && total < 0 === credit;
  if (total !== null && !fits.type) broken("credit", "type", "A credit note has to be negative and an invoice positive.");
  fits.date = !order || !hasFormat("date", got("date")) ? null : got("date") >= order.ordered_on;
  if (page.hidden) broken("hidden_text", "type", "The PDF contains text that cannot be seen on the page.");

  const onFile = { supplier: likely?.name, vat_id: likely?.vat_id, iban: likely?.iban, order: order?.number, currency: order?.currency, date: order && `ordered ${order.ordered_on}`, original: original?.number, number: booked.length ? `last one ${booked[booked.length - 1].number}` : null };
  const fields = {};
  let confidence = 1;
  for (const name of Object.keys(NAMES)) {
    const value = got(name);
    if (name === "original" && !credit && value === null) continue;
    const doubts = [];
    let sure = 1, proof = value === null ? "no" : proofs[name];
    if (value === null && name === "order") { sure -= CANNOT_CHECK; doubts.push("cannot be checked"); proof = "none"; }
    else {
      if (proof === "no") { sure -= NOT_PROVED; doubts.push(page.scanned ? "the two readings differ" : "not found on the page"); }
      else if (proof === "loosely") { sure -= LOOSELY_PROVED; doubts.push("spaces or hyphens differ"); }
      if (value === null || !hasFormat(name, value)) { sure -= BAD_FORMAT; doubts.push("wrong format"); }
      if (fits[name] === false) { sure -= DOES_NOT_FIT; doubts.push("does not fit"); }
      else if (fits[name] === null || fits[name] === undefined) { sure -= CANNOT_CHECK; doubts.push("cannot be checked"); }
    }
    confidence *= sure;
    fields[name] = { value, confidence: Math.round(sure * 100) / 100, proof, doubts, erp: onFile[name] ?? null };
  }
  return { fields, confidence: Math.round(confidence * 1e4) / 1e4, rules, order, supplier: likely };
}

function decide(checked, limit) {
  const reasons = checked.rules.map((r) => r.text);
  if (!reasons.length && checked.confidence < limit) {
    const names = Object.entries(checked.fields).filter(([, f]) => f.confidence < 1).sort((a, b) => a[1].confidence - b[1].confidence).slice(0, 3).map(([n]) => NAMES[n]);
    reasons.push(`We are not sure that we read this well: ${names.join(", ")}.`);
  }
  return { status: reasons.length ? "review" : "ready", reasons };
}

root.ClearOrAsk = { check, decide, hasFormat, squeeze, cents, NAMES };
})(typeof module === "object" ? module.exports : window);
