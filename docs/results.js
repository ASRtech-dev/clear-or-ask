// Shows data/results.json. Every number on the page comes from that file; none is written here.
window.showResults = (R, { $, esc, money, percent, some }) => {
  const M = R.measure, ai = M.ai.all, plain = M.patterns.all, kind = (word) => `<span class="kind">${word}</span>`;
  const limitName = (limit) => (limit === 0 ? "rules only" : limit.toFixed(2));
  const risk = (s) => (s.wrong_alone ? "" : ` None in ${s.alone} is not zero risk: the real share could be up to about ${percent(s.risk_up_to)}.`);
  const WHY = { stranger: "Supplier or VAT ID not on file", iban: "Other IBAN", no_order: "Order missing or unknown", currency: "Other currency", price: "Other price or item", quantity: "More billed than delivered", sum: "Sums do not add up",
    duplicate: "Already booked", credit: "Credit note does not match", high_amount: "High amount", hidden_text: "Hidden text", unread: "Not everything readable", low_confidence: "Only the confidence was too low", not_read: "Cannot be read" };
  const KINDS = { clean: "correct invoice", partial_delivery: "partial delivery", rounding: "rounding difference", credit_note: "credit note", no_order: "order missing", duplicate: "duplicate", currency: "other currency", price: "other price", quantity: "other quantity",
    sum: "wrong sum", stranger: "unknown supplier", iban: "changed IBAN", high_amount: "high amount", hidden_text: "hidden text" };

  $("headline").innerHTML = `Of ${ai.invoices} invoices it had never seen, <strong>${ai.alone} passed without a person and ${ai.wrong_alone === 0 ? "none of them was" : some(ai.wrong_alone, "of them was", "of them were")} wrong</strong>. Text patterns without AI: ${plain.alone} passed, ${plain.wrong_alone} wrong.`;

  // --- Measured ---
  const row = (name, s) => `<tr><td>${name}</td><td class="n">${s.alone} of ${s.invoices}</td><td class="n">${s.wrong_alone}</td><td class="n">${s.needless} of ${s.fine}</td><td class="n">${s.misread} of ${s.fields}</td></tr>`;
  const split = (title, counts) => Object.entries(counts).map(([key, c]) => `<tr><td>${title[key] || key}</td><td class="n">${c.misread} of ${c.fields}</td><td class="n">${percent(c.fields ? c.misread / c.fields : null)}</td></tr>`).join("");
  $("measured").innerHTML = `<h2>How often is it right?</h2>
    <div class="tiles"><div><b>${ai.alone}</b><span>of ${ai.invoices} passed without a person ${kind("measured")}</span></div><div><b>${ai.wrong_alone}</b><span>of those were wrong ${kind("measured")}</span></div><div><b>${percent(ai.needless / ai.fine)}</b><span>of the fine invoices went to a person for nothing ${kind("measured")}</span></div></div>
    <p>An invoice counts as wrong if it needed a person or if a single field was misread.${risk(ai)}</p>
    <div class="wide"><table><thead><tr><th>${kind("measured")}</th><th class="n">Passed alone</th><th class="n">Wrong among them</th><th class="n">Reviewed for nothing</th><th class="n">Fields misread</th></tr></thead><tbody>
      ${row("With AI, all invoices", ai)}${row("Without AI, all invoices", plain)}${row("With AI, digital PDFs only", M.ai.digital)}${row("Without AI, digital PDFs only", M.patterns.digital)}</tbody></table></div>
    <p style="margin-top:10px">Patterns cannot read a scan, so all of those go to a person. That is why the comparison is shown twice.</p>
    <details><summary>Where the AI misread, and why invoices went to a person</summary>
      <div class="wide"><table><thead><tr><th>Fields the AI misread</th><th class="n">Misread</th><th class="n">Share</th></tr></thead><tbody>${split({ de: "German", en: "English" }, ai.misread_by_language)}${split({ digital: "Digital PDF", scanned: "Scan" }, ai.misread_by_pdf)}${split({ known: "Design seen before", new: "Design never seen" }, ai.misread_by_design)}</tbody></table></div>
      <div class="wide block"><table><thead><tr><th>Reason to ask a person</th><th class="n">Invoices</th></tr></thead><tbody>${Object.entries(ai.why).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<tr><td>${WHY[k] || k}</td><td class="n">${n}</td></tr>`).join("")}</tbody></table></div><p>One invoice can have several reasons. The test has more exceptions than a normal month, on purpose.</p></details>
    ${ai.wrong_list.length + plain.wrong_list.length ? `<details><summary>The invoices that should not have passed</summary><ul>${[["With AI", ai], ["Without AI", plain]].flatMap(([n, s]) => s.wrong_list.map((w) => `<li>${n}: invoice ${w.invoice}, ${KINDS[w.kind]}${w.misread.length ? `, misread: ${w.misread.map((f) => esc(window.ClearOrAsk.NAMES[f])).join(", ")}` : ""}</li>`)).join("")}</ul></details>` : ""}`;

  // --- Threshold ---
  const series = [["ai", "With AI", "var(--ai)"], ["patterns", "Without AI", "var(--plain)"]];
  const chart = (id, key, title) => {
    const narrow = innerWidth < 600, w = narrow ? 400 : 820, h = 250, left = 44, right = 110, top = 18, bottom = 34, n = M.ai.table.length, max = Math.max(4, ...series.flatMap(([m]) => M[m].table.map((l) => l[key]))), step = max > 60 ? 20 : max > 20 ? 10 : max > 8 ? 4 : 1;
    const x = (i) => left + (i * (w - left - right)) / (n - 1), y = (v) => h - bottom - (v * (h - top - bottom)) / max;
    const grid = Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => i * step).map((v) => `<line x1="${left}" x2="${w - right}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("");
    const ends = series.map(([m]) => y(M[m].table[n - 1][key])), apart = Math.abs(ends[0] - ends[1]) < 16 ? (ends[0] <= ends[1] ? [-8, 8] : [8, -8]) : [0, 0];
    const lines = series.map(([m, name, color], s) => `<path d="${M[m].table.map((l, i) => `${i ? "L" : "M"}${x(i)} ${y(l[key])}`).join("")}" fill="none" stroke="${color}" stroke-width="2" ${s ? 'stroke-dasharray="6 4"' : ""}/>${M[m].table.map((l, i) => `<circle cx="${x(i)}" cy="${y(l[key])}" r="4" fill="${color}" stroke="var(--bg)" stroke-width="2"/>`).join("")}<text class="name" x="${w - right + 12}" y="${ends[s] + 4 + apart[s]}">${name}</text>`).join("");
    const ticks = M.ai.table.map((l, i) => (i % (narrow ? 4 : 2) === 0 || i === n - 1 ? `<text x="${x(i)}" y="${h - 10}" text-anchor="middle">${limitName(l.limit)}</text>` : "")).join("");
    return `<h3 class="block">${title}</h3><div class="chart" id="${id}"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${title}. The table below has the same numbers.">${grid}${lines}${ticks}${M.ai.table.map((l, i) => `<rect data-i="${i}" x="${x(i) - 28}" y="0" width="56" height="${h}" fill="transparent"/>`).join("")}</svg><div class="tip" hidden></div></div>`;
  };
  const best = (g, m) => R[g][m].table.map((l) => l.alone), flat = (g) => new Set(best(g, "ai")).size === 1;
  const only = M.ai.table[0], at = M.ai.table.find((l) => l.limit === R.threshold.threshold) || only;
  const verdict = only.wrong > at.wrong ? `On the unseen invoices the threshold stopped ${only.wrong - at.wrong} wrong of the ${only.wrong} that the rules alone let through. It cost ${some(only.alone - at.alone - (only.wrong - at.wrong), "extra review")} of invoices that were fine.`
    : `On the unseen invoices the threshold did not stop a single wrong invoice that the rules had let through, and it sent ${some(only.alone - at.alone, "more invoice")} to a person.`;
  const tables = (g) => `<table><thead><tr><th>Threshold</th><th class="n">AI: passed</th><th class="n">AI: wrong</th><th class="n">Patterns: passed</th><th class="n">Patterns: wrong</th></tr></thead><tbody>${R[g].ai.table.map((l, i) => `<tr><td>${limitName(l.limit)}${l.limit === R.threshold.threshold ? " (chosen)" : ""}</td><td class="n">${l.alone}</td><td class="n">${l.wrong}</td><td class="n">${R[g].patterns.table[i].alone}</td><td class="n">${R[g].patterns.table[i].wrong}</td></tr>`).join("")}</tbody></table>`;
  $("threshold").innerHTML = `<h2>Why ${limitName(R.threshold.threshold)}?</h2>
    <p>There are two gates. The rules compare the invoice with the ERP. The confidence says how sure we are that the paper was read well, from 0 to 1. The threshold was chosen with ${R.threshold.invoices} other invoices: the most that pass without a single wrong one, and the strictest if several do the same.</p>
    <p>${flat("tune") ? `On those ${R.threshold.invoices}, every threshold gave the same result, because the rules had already stopped every misread invoice. So the strictest one was taken. ` : ""}${verdict}</p>
    ${chart("alone", "alone", `Invoices that pass alone, of ${ai.invoices}`)}${chart("wrong", "wrong", "Wrong invoices among them")}
    <details><summary>The same numbers as tables</summary><h3>The ${ai.invoices} unseen invoices</h3><div class="wide">${tables("measure")}</div><h3 class="block">The ${R.threshold.invoices} used to choose</h3><div class="wide">${tables("tune")}</div></details>`;
  for (const [id, key] of [["alone", "alone"], ["wrong", "wrong"]]) {
    const box = $(id), tip = box.querySelector(".tip");
    box.addEventListener("pointermove", (event) => {
      const i = event.target.dataset?.i;
      tip.hidden = i === undefined;
      if (tip.hidden) return;
      const place = event.target.getBoundingClientRect(), frame = box.getBoundingClientRect();
      tip.textContent = `${limitName(M.ai.table[i].limit)}: AI ${M.ai.table[i][key]}, patterns ${M.patterns.table[i][key]}`;
      tip.style.left = `${Math.min(Math.max(place.left + place.width / 2 - frame.left, 90), frame.width - 90)}px`; tip.style.top = "14px";
    });
    box.addEventListener("pointerleave", () => { tip.hidden = true; });
  }

  // --- Money ---
  const t = R.minutes, a = R.money.assumptions, cost = M.cost;
  $("money").innerHTML = `<h2>What would it save?</h2>
    <p>Reading one invoice costs ${(cost.eur_per_invoice * 100).toFixed(3)} cents at the paid price ${kind("calculated")}. The free tier was enough here, so I paid nothing. The rest is people’s time.</p>
    <p>${t ? `I timed ${t.timed} invoices ${kind("measured")}: ${t.by_hand_fine} minutes by hand for a correct one, ${t.by_hand_doubtful} for a doubtful one, and ${t.queue} for a doubtful one with the queue. One person timed them all, and knows the project.` : `I timed nobody, so there is no saving in euros here. Write the minutes your team needs and the table works it out.`}</p>
    <form id="calc" class="tiles">${[["hour", "Euros per hour, assumed", a.hourly_cost_eur], ["month", "Invoices per month, assumed", a.invoices_per_month], ["fine", "Minutes by hand, correct invoice", t?.by_hand_fine ?? ""], ["doubt", "Minutes by hand, doubtful invoice", t?.by_hand_doubtful ?? ""], ["queue", "Minutes with the queue", t?.queue ?? ""]].map(([id, label, value]) => `<label>${label}<input name="${id}" type="number" min="0" step="any" value="${value}"></label>`).join("")}</form>
    <div class="wide"><table><thead><tr><th>Exceptions in a month ${kind("assumed")}</th><th class="n">Go to a person ${kind("calculated")}</th><th class="n">Per month by hand</th><th class="n">Per month with the queue</th></tr></thead><tbody id="sums"></tbody></table></div>`;
  const add = () => {
    const f = $("calc").elements, v = Object.fromEntries(["hour", "month", "fine", "doubt", "queue"].map((k) => [k, f[k].value === "" ? null : Number(f[k].value)])), whole = (e) => `€${Math.round(e).toLocaleString("en-US")}`;
    const ready = Object.values(v).every((x) => x !== null);
    $("sums").innerHTML = R.money.mixes.map((m) => {
      const hand = ((m.exceptions * v.doubt + (1 - m.exceptions) * v.fine) * v.hour * v.month) / 60, queue = v.month * (cost.eur_per_invoice + (m.to_person * v.queue * v.hour) / 60);
      return `<tr><td>${percent(m.exceptions)}</td><td class="n">${percent(m.to_person)}</td><td class="n">${ready ? whole(hand) : "–"}</td><td class="n">${ready ? whole(queue) : "–"}</td></tr>`;
    }).join("");
  };
  $("calc").addEventListener("input", add);
  $("calc").addEventListener("submit", (event) => event.preventDefault());
  add();
};
