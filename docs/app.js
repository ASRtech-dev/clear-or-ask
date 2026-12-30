// One screen for two uses: with the local server it works on the real queue, without it on the invoices saved in data/.
{
const LIVE = !!document.documentElement.dataset.live;
const C = window.ClearOrAsk;
const $ = (id) => document.getElementById(id);
const esc = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const money = (value, currency = "") => (value === null || value === undefined ? "–" : `${Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`.trim());
const percent = (value) => (value === null ? "–" : `${(value * 100).toFixed(1)}%`);
const some = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const LABELS = { unread: "Not read yet", ready: "Ready to post", review: "Needs a person", waiting: "Waiting for the supplier", approved: "Approved", not_posted: "Not posted" };
const DONE = { approve: "approved", ask: "waiting", do_not_post: "not_posted" };
const saved = (key, value) => { try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch { /* private window */ } return null; };

let cases = [], view = "queue", now = null, detail = null, panel = null, marked = null, timing = [], searched = "";

// --- Where the data comes from ---
async function ask(path, body) {
  const answer = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await answer.json();
  if (!answer.ok) throw new Error(data.error || answer.status);
  return data;
}
const live = {
  list: () => ask("/api/cases"), open: (id) => ask(`/api/cases/${id}`), search: (text) => ask(`/api/search?q=${encodeURIComponent(text)}`),
  decide: (id, body) => ask(`/api/cases/${id}/decide`, body), correct: (id, body) => ask(`/api/cases/${id}/correct`, body),
};
let store;
const mine = JSON.parse(saved("clear-or-ask") || "{}");
const keep = () => saved("clear-or-ask", JSON.stringify(mine));
const demo = {
  async list() {
    return store.cases.map((c) => { const v = values(c); return { invoice: c.invoice, status: mine[c.invoice]?.status || c.status, supplier: v.supplier, number: v.number, total: v.total, currency: v.currency }; });
  },
  async open(id) {
    const c = store.cases.find((item) => item.invoice === id), own = mine[id] || {};
    if (!own.values) return { ...c, status: own.status || c.status, log: [...c.log, ...(own.log || [])] };
    const lines = c.line_proofs.map((p, n) => (own.by?.[`lines.${n}`] ? "yes" : p)), order = ["yes", "loosely", "no"];
    const proofs = Object.fromEntries(c.fields.map((f) => [f.name, own.by?.[f.name] ? "yes" : f.proof]));
    if (Object.keys(own.by).some((k) => k.startsWith("lines."))) proofs.lines = lines.reduce((a, b) => (order.indexOf(a) > order.indexOf(b) ? a : b), "yes");
    const checked = C.check(own.values, proofs, store.erp, { scanned: c.scanned, hidden: c.hidden });
    const fields = Object.entries(checked.fields).map(([name, f]) => ({ name, label: C.NAMES[name], ...f, by: own.by?.[name], boxes: c.fields.find((x) => x.name === name)?.boxes || [] }));
    return { ...c, ...checked, fields, reasons: C.decide(checked, c.limit).reasons, status: own.status || c.status, log: [...c.log, ...(own.log || [])] };
  },
  async search(text) {
    const key = C.squeeze(text), has = (...list) => list.some((item) => C.squeeze(item).includes(key));
    if (key.length < 3) return { suppliers: [], orders: [], booked: [] };
    const suppliers = store.erp.suppliers.filter((s) => has(s.name, s.vat_id, s.iban)), ids = suppliers.map((s) => s.id);
    return { suppliers: suppliers.slice(0, 5), orders: store.erp.orders.filter((o) => has(o.number)).slice(0, 5), booked: store.erp.booked.filter((b) => has(b.number, b.order_number) || ids.includes(b.supplier)).reverse().slice(0, 12) };
  },
  async decide(id, body) {
    const c = await demo.open(id), open = new Set(c.rules.map((r) => r.rule));
    if (body.mode !== "manual") {
      if (body.action === "approve" && open.size && !body.reason) throw new Error("A check is still open: write why it can be approved");
      if (body.action === "approve" && (open.has("iban") || open.has("stranger")) && !body.called) throw new Error("Confirm that you called a phone number that was already known, not the one on the invoice");
      if (body.action === "do_not_post" && !body.reason) throw new Error("Write why this invoice is not posted");
      note(id, body.action, body).status = DONE[body.action];
    } else note(id, `${body.action} (by hand)`, body);
    keep();
  },
  async correct(id, body) {
    const c = store.cases.find((item) => item.invoice === id), own = (mine[id] ||= {});
    own.values ||= structuredClone(values(c)); own.by ||= {};
    const [name, row, key] = body.field.split("."), number = ["net", "vat", "total", "quantity", "price", "amount"].includes(key || name);
    const value = number ? Number(body.value) : body.value.trim() || null;
    if (number && (body.value.trim() === "" || Number.isNaN(value))) throw new Error("Write the number with a point, for example 1234.50");
    if (!key && value !== null && !C.hasFormat(name, value)) throw new Error(`This does not look like a valid ${C.NAMES[name]}`);
    const old = key ? own.values.lines[row][key] : own.values[name];
    if (key) { own.values.lines[row][key] = value; own.by[`lines.${row}`] = body.person; } else { own.values[name] = value; own.by[name] = body.person; }
    note(id, "correct", { ...body, reason: `${C.NAMES[name]}: ${old ?? "nothing"} → ${value ?? "nothing"}` });
    keep();
  },
};
const values = (c) => mine[c.invoice]?.values || Object.fromEntries(c.fields.map((f) => [f.name, f.value]));
const note = (id, action, body) => { const own = (mine[id] ||= {}); (own.log ||= []).push({ at: new Date().toISOString(), person: body.person, seconds: body.seconds, action, reason: body.reason }); return own; };
const api = LIVE ? live : demo;

// --- The clock runs while a case is open, and stops with the button ---
const clock = { before: 0, since: null, start() { this.before = 0; this.since = Date.now(); }, seconds() { return Math.round((this.before + (this.since ? Date.now() - this.since : 0)) / 100) / 10; },
  toggle() { if (this.since) { this.before += Date.now() - this.since; this.since = null; } else this.since = Date.now(); } };
const showClock = () => { const s = Math.floor(clock.seconds()); if ($("time")) $("time").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
setInterval(showClock, 500);
const clockHtml = () => `<div class="clock"><span id="time" aria-label="Time on this case">0:00</span><button type="button" id="pause">Pause</button></div>`;

// --- The list ---
function list() {
  const item = (c, extra = "") => `<button type="button" class="item" data-open="${c.invoice}" ${extra} aria-current="${c.invoice === now}">${esc(c.supplier || `Invoice ${c.invoice}`)}<small>${esc(c.number || LABELS[c.status])}${c.total ? `, ${money(c.total, c.currency)}` : ""}</small></button>`;
  if (view === "timing") {
    const left = timing.filter((t) => !t.done).length;
    $("list").innerHTML = `<p>${timing.length ? `${left} of ${timing.length} left. Take them in order. The clock starts when the invoice opens.` : "There is no list yet. Run python -m clear_or_ask timing"}</p>` +
      timing.map((t, n) => `<button type="button" class="item" data-open="${t.invoice}" data-mode="${t.mode}" ${t.done ? "disabled" : ""} aria-current="${t.invoice === now}">${n + 1}. ${t.mode === "manual" ? "By hand" : "With the queue"}<small>${t.done ? "Done" : `Invoice ${t.invoice}`}</small></button>`).join("");
    return;
  }
  if (view === "manual") {
    $("list").innerHTML = "<p>The invoice and a search in the ERP. Nothing is read or compared for you.</p>" + cases.map((c) => `<button type="button" class="item" data-open="${c.invoice}" aria-current="${c.invoice === now}">Invoice ${c.invoice}</button>`).join("");
    return;
  }
  const group = (name, wanted) => { const some_ = cases.filter((c) => wanted.includes(c.status)); return some_.length ? `<h2>${name} (${some_.length})</h2>${some_.map((c) => item(c)).join("")}` : ""; };
  $("list").innerHTML = group("Needs a person", ["review", "unread"]) + group("Waiting for the supplier", ["waiting"]) + group("Ready to post", ["ready"]) + group("Closed by a person", ["approved", "not_posted"])
    + (!LIVE && Object.keys(mine).length ? '<p><button type="button" class="link" id="reset">Start again</button></p>' : "") || "<p>The queue is empty.</p>";
}

function sheet(boxes = []) {
  const src = LIVE ? `/invoices/${now}.jpg` : `invoices/${now}.jpg`;
  if ($("page").dataset.now !== now) { $("page").dataset.now = now; $("page").innerHTML = `<div class="sheet"><img src="${src}" alt="Invoice ${now}" width="1012" height="1431"><span id="marks"></span></div>`; $("page").scrollTop = 0; }
  $("marks").innerHTML = boxes.map(([x0, y0, x1, y1]) => `<i style="left:${x0 * 100 - 0.4}%;top:${y0 * 100 - 0.2}%;width:${(x1 - x0) * 100 + 0.8}%;height:${(y1 - y0) * 100 + 0.4}%"></i>`).join("");
  const first = JSON.stringify([now, boxes[0]]), pane = $("page"), mark = $("marks").firstElementChild;
  if (mark && pane.dataset.mark !== first) {  // bring the highlighted words into view, once
    const m = mark.getBoundingClientRect(), p = pane.getBoundingClientRect();
    if (m.top < p.top || m.bottom > Math.min(p.bottom, innerHeight)) pane.scrollTop += m.top - p.top - pane.clientHeight * 0.75;
  }
  pane.dataset.mark = first;
}

// --- One case ---
const text = (f) => (f.value === null ? "–" : ["net", "vat", "total"].includes(f.name) ? money(f.value) : f.name === "type" ? { invoice: "Invoice", credit_note: "Credit note" }[f.value] || f.value : f.name === "iban" ? String(f.value).replace(/(.{4})/g, "$1 ").trim() : f.value);
function render() {
  const d = detail, open = ["review", "waiting"].includes(d.status);
  const value = (name) => d.fields?.find((f) => f.name === name)?.value;
  if (!d.fields) { $("case").innerHTML = `<h3>Invoice ${d.invoice}</h3><ul class="why"><li>${esc(d.reasons[0])}</li></ul>`; return sheet(); }
  const broken = new Set(d.rules.map((r) => r.field));
  const rows = d.fields.filter((f) => f.name !== "lines").map((f) => {
    const say = f.by ? `corrected by ${f.by}` : f.doubts.filter((x) => x !== "cannot be checked" || f.confidence < 0.9).join(", ");
    const erp = f.name === "iban" && f.erp ? String(f.erp).replace(/(.{4})/g, "$1 ").trim() : f.erp;
    return `<tr data-field="${f.name}" class="${f.doubts.length || broken.has(f.name) ? "doubt" : ""} ${marked === f.name ? "on" : ""}"><td>${esc(f.label[0].toUpperCase() + f.label.slice(1))}</td><td>${esc(text(f))}${say ? `<small>${esc(say)}</small>` : ""}</td><td>${esc(erp || "")}</td><td>${open ? `<button type="button" class="link" data-fix="${f.name}" aria-label="Correct the ${f.label}">Correct</button>` : ""}</td></tr>`;
  }).join("");
  const order = new Map((d.order?.lines || []).map((l) => [C.squeeze(l.article), l]));
  const lines = (value("lines") || []).map((l, n) => {
    const o = order.get(C.squeeze(l.article)), bad = o && (C.cents(l.price) !== o.price || l.quantity > o.delivered - o.billed);
    return `<tr class="${!o || bad ? "doubt" : ""}"><td>${esc(l.article)}<small>${esc(l.description)}</small></td><td class="n">${esc(l.quantity ?? "–")}<small>${o ? `${o.delivered} delivered${o.billed ? `, ${o.billed} billed before` : ""}` : "not on the order"}</small></td><td class="n">${money(l.price)}<small>${o ? `order: ${money(o.price / 100)}` : ""}</small></td><td class="n">${money(l.amount)}</td><td>${open ? `<button type="button" class="link" data-fix="lines.${n}" aria-label="Correct line ${n + 1}">Correct</button>` : ""}</td></tr>`;
  }).join("");
  const lineTable = `<div class="block wide"><table><thead><tr><th>Line</th><th class="n">Quantity</th><th class="n">Price</th><th class="n">Amount</th><th></th></tr></thead><tbody>${lines}</tbody></table></div>`;
  $("case").innerHTML = `<div class="head"><div><h3>${esc(value("supplier") || "Unknown supplier")}</h3><small>${esc(value("number") || "No number")}, ${LABELS[d.status].toLowerCase()}</small></div>${open ? clockHtml() : ""}</div>
    ${d.reasons.length ? `<ul class="why">${d.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : `<p class="fine">${d.status === "ready" ? "Every value was found, nothing contradicts the ERP. Ready to post." : "All checks are fine now."}</p>`}
    ${open ? `<div class="choices"><button type="button" class="main" data-do="approve">Approve</button><button type="button" data-do="ask">Ask supplier</button><button type="button" class="link" data-do="do_not_post">Do not post</button></div>` : ""}
    <div id="panel"></div>
    ${broken.has("lines") ? lineTable : ""}
    <div class="block"><table><thead><tr><th>Field</th><th>On the invoice</th><th>In the ERP</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
    ${broken.has("lines") ? "" : lineTable}
    <div class="block"><small>Confidence in the reading: ${d.confidence.toFixed(2)}. It has to reach ${d.limit.toFixed(2)} to pass alone.${d.scanned ? " This is a scan, so two models have to read the same." : " Choose a field to see it on the invoice."}</small></div>
    ${d.log?.length ? `<details class="block"><summary>What happened so far</summary><ul class="log">${d.log.map((l) => `<li>${esc(l.at.slice(0, 16).replace("T", " "))} ${esc(l.person)}: ${esc(l.action.replaceAll("_", " "))}${l.seconds ? `, ${l.seconds} s` : ""}${l.field ? `, ${esc(l.field)} from ${esc(l.old)} to ${esc(l.new)}` : ""}${l.reason ? `. ${esc(l.reason)}` : ""}</li>`).join("")}</ul></details>` : ""}`;
  form();
  sheet(d.fields.find((f) => f.name === marked)?.boxes);
  showClock();
}

function form() {
  if (!panel || !$("panel")) return;
  const d = detail, open = new Set((d.rules || []).map((r) => r.rule)), end = (label) => `<p class="error" role="alert"></p><div class="choices" style="margin:0"><button class="main">${label}</button><button type="button" class="link" data-cancel>Cancel</button></div>`;
  let html = "";
  if (panel === "approve") {
    const risky = open.has("iban") || open.has("stranger");
    html = `${open.size ? '<label>Why can it be approved?<textarea name="reason"></textarea></label>' : "<p>All checks are fine. Approve it?</p>"}
      ${risky ? `<label class="tick"><input type="checkbox" name="called"><span>I called a phone number that we already knew${d.supplier ? `, ${esc(d.supplier.phone)},` : ""} not the one on the invoice.</span></label>` : ""}${end("Approve")}`;
  } else if (panel === "ask") html = `<label>Message to the supplier<textarea class="long" name="message">${esc(d.message)}</textarea></label><p>Copy it into your mail program. Nothing is sent from here.</p>${end("Copy and wait for the answer")}`;
  else if (panel === "do_not_post") html = `<label>Why is it not posted?<textarea name="reason"></textarea></label>${end("Do not post")}`;
  else if (panel.startsWith("lines.")) {
    const line = d.fields.find((f) => f.name === "lines").value[panel.split(".")[1]];
    html = `<h3>Correct this line</h3>${["article", "quantity", "price", "amount"].map((k) => `<label>${k[0].toUpperCase() + k.slice(1)}<input name="${k}" value="${esc(line[k])}" data-old="${esc(line[k])}" autocomplete="off"></label>`).join("")}${end("Save and check again")}`;
  } else {
    const f = d.fields.find((x) => x.name === panel);
    html = `<label>${panel === "date" ? "Date, as 2026-12-31" : panel === "type" ? "Document type, invoice or credit_note" : f.label[0].toUpperCase() + f.label.slice(1)}<input name="value" value="${esc(f.value)}" autocomplete="off"></label>${end("Save and check again")}`;
  }
  $("panel").innerHTML = `<form class="act">${html}</form>`;
  $("panel").querySelector("textarea,input")?.focus();
}

function manual() {
  panel = null;
  $("case").innerHTML = `<div class="head"><div><h3>Invoice ${now}</h3><small>By hand</small></div>${clockHtml()}</div>
    <div class="choices"><button type="button" class="main" data-hand="approve">Approve</button><button type="button" data-hand="ask">Ask supplier</button><button type="button" class="link" data-hand="do_not_post">Do not post</button></div><p class="error" role="alert" id="problem"></p>
    <div class="block"><label><b>Search the ERP</b><input id="search" placeholder="Supplier, VAT ID, IBAN, order or invoice number" value="${esc(searched)}" autocomplete="off"></label></div><div id="found"></div>`;
  sheet();
  if (searched) find();
}

async function find() {
  const r = await api.search(searched), t = (head, rows) => (rows.length ? `<div class="block wide"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : "");
  if (!$("found")) return;
  $("found").innerHTML = t(["Supplier", "VAT ID", "IBAN", "Phone"], r.suppliers.map((s) => [s.name, s.vat_id, s.iban.replace(/(.{4})/g, "$1 "), s.phone]))
    + r.orders.map((o) => `<div class="block"><b>${esc(o.number)}</b>, ordered on ${esc(o.ordered_on)}, ${esc(o.currency)}</div>` + t(["Item", "Ordered", "Delivered", "Billed before", "Price"], o.lines.map((l) => [`${l.article} ${l.description}`, l.quantity, l.delivered, l.billed, money(l.price / 100)]))).join("")
    + t(["Booked invoice", "Date", "Order", "Total"], r.booked.map((b) => [b.number, b.booked_date, b.order_number, money(b.total / 100, b.currency)])) || (searched.length > 2 ? "<p class='block'>Nothing found in the ERP.</p>" : "");
}

async function open(id, mode) {
  now = id; panel = marked = null; searched = "";
  $("page").dataset.mode = mode || (view === "manual" ? "manual" : "queue");
  clock.start();
  if ($("page").dataset.mode === "manual") { manual(); list(); return; }
  detail = await api.open(id);
  const first = detail.rules?.[0]?.field;
  if (first && first !== "lines") marked = first; else if (first) marked = "lines";
  render(); list();
  $("case").scrollTop = 0;
}

const person = () => { const name = $("person").value.trim(); if (!name) { $("person").focus(); throw new Error("Write your name at the top first."); } return name; };
async function next(mode) {
  cases = await api.list();
  if (view === "timing") { timing = await ask("/api/timing"); const t = timing.find((item) => !item.done); if (t) return open(t.invoice, t.mode); $("case").innerHTML = "<h3>All 40 are timed. Thank you.</h3>"; return list(); }
  if (mode === "manual") { list(); const at = cases.findIndex((c) => c.invoice === now); return open(cases[(at + 1) % cases.length].invoice); }
  const waiting = cases.find((c) => c.status === "review" && c.invoice > now) || cases.find((c) => c.status === "review");
  return open(waiting ? waiting.invoice : now);
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("button"), row = event.target.closest("tr[data-field]");
  if (!button) { if (row && detail) { marked = marked === row.dataset.field ? null : row.dataset.field; render(); } return; }
  const { dataset: d } = button;
  if (d.view) {
    view = d.view; document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b === button));
    if (view === "timing") { timing = await ask("/api/timing"); list(); $("case").innerHTML = "<h3>Choose the first one when you are ready</h3>"; $("page").innerHTML = ""; $("page").dataset.now = ""; now = null; } else open(now || cases[0].invoice);
  } else if (d.open) open(d.open, d.mode);
  else if (button.id === "pause") { clock.toggle(); button.textContent = clock.since ? "Pause" : "Continue"; }
  else if (d.do) { panel = d.do; form(); }
  else if (d.fix) { panel = d.fix; if (!d.fix.startsWith("lines.")) marked = d.fix; render(); $("panel").scrollIntoView({ block: "center" }); }
  else if ("cancel" in d) { panel = null; $("panel").innerHTML = ""; }
  else if (d.hand) { try { await api.decide(now, { person: person(), action: d.hand, seconds: clock.seconds(), mode: "manual" }); await next("manual"); } catch (error) { $("problem").textContent = error.message; } }
  else if (button.id === "reset") { for (const key of Object.keys(mine)) delete mine[key]; keep(); cases = await api.list(); open(cases.find((c) => c.status === "review").invoice); }
});

document.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = event.target.elements, problem = event.target.querySelector(".error");
  try {
    const base = { person: person(), seconds: clock.seconds() };
    if (["approve", "ask", "do_not_post"].includes(panel)) {
      if (panel === "ask") try { await navigator.clipboard.writeText(fields.message.value); } catch { /* the text is still on the screen */ }
      await api.decide(now, { ...base, action: panel, reason: fields.reason?.value.trim() || "", called: !!fields.called?.checked });
      panel = null;
      return await next();
    }
    if (panel.startsWith("lines.")) { for (const key of ["article", "quantity", "price", "amount"]) if (fields[key].value !== fields[key].dataset.old) await api.correct(now, { ...base, field: `${panel}.${key}`, value: fields[key].value }); }
    else await api.correct(now, { ...base, field: panel, value: fields.value.value });
    panel = null; detail = await api.open(now); cases = await api.list(); render(); list();
  } catch (error) { problem.textContent = error.message; }
});
document.addEventListener("input", (event) => { if (event.target.id === "search") { searched = event.target.value; find(); } if (event.target.id === "person") saved("clear-or-ask-name", event.target.value); });

$("person").value = saved("clear-or-ask-name") || (LIVE ? "" : "You");
(async () => {
  if (!LIVE) {
    const get = async (name) => { const r = await fetch(`data/${name}.json`); if (!r.ok) throw new Error(name); return r.json(); };
    const [invoices, erp, results] = await Promise.all(["demo", "erp", "results"].map(get));
    store = { cases: invoices, erp };
    window.showResults?.(results, { $, esc, money, percent, some });
  }
  cases = await api.list();
  if (!cases.length) { $("case").innerHTML = "<p>The queue is empty. Fill it with <code>python -m clear_or_ask triage</code>.</p>"; return list(); }
  await open((cases.find((c) => c.status === "review") || cases[0]).invoice);
})().catch((error) => { $("case").innerHTML = `<p>The invoices could not be loaded (${esc(error.message)}). If you opened this file from your computer, start it with <code>python -m http.server -d docs</code>.</p>`; });
}
