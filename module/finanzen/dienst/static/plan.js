const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (n, ccy = BASIS, d = 0) => n == null ? "—"
  : new Intl.NumberFormat(ZAHL, { style: "currency", currency: ccy, minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
const fmt2 = (n, ccy = BASIS) => fmt(n, ccy, 2);
// Accounts are roles (main = salary account, spending = everyday account); their names come from the plan settings.
const MAIN = () => T(state.data.roles.main), SPEND = () => T(state.data.roles.spending);
const konto = (a) => a === "main" ? MAIN() : a === "spending" ? SPEND() : a === "main card" ? tr`${MAIN()} card` : T(a || "");
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(await grund(r));
  return r.json();
};
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const day = (iso) => { const d = new Date(iso + "T12:00"); return `${d.getDate()}${TAG} ${MONTHS[d.getMonth()]}`; };
const wday = (iso) => new Date(iso + "T12:00").toLocaleDateString(DATUM, { weekday: "short" });

// Group colours: fixed order, starting at series-2 so the accent (series-1) stays reserved for money you move.
const GROUP_ORDER = ["housing", "taxes", "loans", "health", "family", "subs", "annual", "mobility", "fees", "internet", "pension"];
// "other" = unsorted plan items: neutral grey instead of a category colour
const gcolor = (k) => (k === "other" ? css("--text-muted") : css(`--series-${GROUP_ORDER.indexOf(k) + 2}`));
const alpha = (hex, a) => `color-mix(in srgb, ${hex} ${Math.round(a * 100)}%, transparent)`;

const state = { data: null, buffer: 500, filter: null };
let fcChart, donutChart;

function toast(msg, ms = 3500) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}
const tip = {
  show(html, e) { const t = $("#tip"); t.innerHTML = html; t.hidden = false; this.move(e); },
  move(e) {
    const t = $("#tip"), w = t.offsetWidth, h = t.offsetHeight;
    t.style.left = Math.min(e.clientX + 14, innerWidth - w - 8) + "px";
    t.style.top = Math.min(e.clientY + 14, innerHeight - h - 8) + "px";
  },
  hide() { $("#tip").hidden = true; },
};

async function load() {
  const [d] = await Promise.all([api("/api/plan"), eigeneTexte()]);
  state.data = d;
  if (!d.groups || !d.forecast) {
    toast(T("The server is still running an older version. Close its Terminal window, start it again (Start.command) and reload this page."), 60000);
    return;
  }
  state.buffer = Number(d.settings.buffer || 0);
  state.groupOf = {};
  d.groups.groups.forEach((g) => g.items.forEach((i) => (state.groupOf[i.id] = g.key)));
  const t = new Date(d.today.date + "T12:00");
  $("#subtitle").textContent = tr`${t.toLocaleDateString(DATUM, { weekday: "long", day: "numeric", month: "long", year: "numeric" })} · plan checked against bank data and documents`;
  $("#buffer").value = state.buffer;
  $("#setRate").value = d.settings.eur_chf;
  $("#rateBase").textContent = $("#calcBase").textContent = BASIS;
  $("#roleMain").value = d.roles.main; $("#roleSpending").value = d.roles.spending;
  $("#sheetSource").textContent = T(d.settings.sheet_source || "");
  renderAll();
}

function renderAll() {
  renderKpis(); renderCalc(); renderForecast(); renderSankey(); renderDonut(); renderChecklist(); renderPlan(); renderCalendar(); renderFindings();
}

// ------------------------------------------------------------------ 1 · KPIs
const movableNow = () => {
  const t = state.data.today;
  return t.main_balance - t.pending_total - t.open_total - t.reserve_now - state.buffer;
};
function renderKpis() {
  const t = state.data.today, mv = movableNow();
  const sal = state.data.items.find((i) => i.active && i.kind === "income");
  const ubsBills = state.data.items.filter((i) => i.active && i.account === "main" && ["monthly", "periodic", "saving"].includes(i.kind) && i.due_this_month);
  const paid = ubsBills.filter((i) => i.paid_this_month);
  const paidSum = paid.reduce((s, i) => s + (i.marked_paid?.amount || i.actual?.this_month || 0), 0);
  $("#bufVal").textContent = fmt(state.buffer);
  $("#kpis").innerHTML = html`
    <div class="kpi"><div class="lbl">${tr`On ${MAIN()} now`}</div><div class="val">${fmt(t.main_balance)}</div>
      <div class="sub">as of ${day(t.main_balance_date)} · ${t.balance_source === "manual" ? html`<b>entered by you</b>` : T("bank data")}</div>${t.pending_total ? `<div class="sub">${tr`${fmt(t.pending_total)} paid, not debited yet`}</div>` : ""}</div>
    <div class="kpi hero"><div class="lbl">${tr`Can move to ${SPEND()} now`}</div><div class="val">${fmt(Math.max(mv, 0))}</div>
      <div class="sub">${mv < 0 ? tr`${MAIN()} is short by ${fmt(-mv)} – move it back from ${SPEND()}`
        : t.salary_open ? html`after the salary (~${t.salary_day}.): <b>${fmt(mv + t.salary_expected)}</b>` : T("salary for this month is in")}</div></div>
    <div class="kpi"><div class="lbl">Coming in</div><div class="val">${sal ? fmt(sal.paid_this_month ? sal.actual.this_month : sal.amount) : "—"}</div>
      <div class="sub">${sal ? (sal.paid_this_month ? tr`salary ✓ received ${day(sal.actual.last_date)}` : html`salary expected around the <b>${sal.typical_day}.</b>`) : ""}</div></div>
    <div class="kpi"><div class="lbl">${tr`Still going out from ${MAIN()}`}</div><div class="val">${fmt(t.open_total)}</div>
      <div class="sub">${t.open_bills.length} payments open · ${paid.length} done (${fmt(paidSum)})</div>
      <div class="bar"><span style="flex:${paidSum || 0.001};background:var(--pos)"></span><span style="flex:${t.open_total || 0.001};background:var(--series-2)"></span></div></div>`;
}

// ------------------------------------------------------------------ 1a · pay with the QR code of the filed bill
const QR_ICON = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM16 16h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z"/></svg>`;
const groups4 = (s) => s.replace(/(.{4})(?=.)/g, "$1 ");
function payDialog(id) {
  const b = state.data.today.main_bills_this_month.find((x) => x.id === id), s = b?.slip;
  if (!s) return;
  const line = (k, v) => `<dt>${T(k)}</dt><dd>${v}</dd>`;
  $("#pay").innerHTML = html`<h3>${esc(T(b.name))}</h3>
    <img src="/api/plan/bill/${id}/qr?slip=${s.id}" alt="QR code" width="260" height="260" />
    <p class="muted">Scan the code with your banking app.</p>
    <dl>${line("Amount", s.amount == null ? T("Amount open – type in the one on the bill") : `<b>${fmt2(s.amount, s.currency)}</b>`)}
      ${line("Payable to", `${esc(s.creditor)}<br>${groups4(s.iban)}`)}${s.due && !s.reused ? line("Payable by", dateFull(s.due)) : ""}${s.message ? line("Message", esc(s.message)) : ""}
      ${line("Slip", `${esc(s.file)}, ${tr`page ${s.page}`}`)}</dl>
    ${s.new_account ? html`<p class="warn">⚠ This account differs from earlier slips of this creditor. Check it before you pay.</p>` : ""}
    ${s.reused ? html`<p class="muted">Slip of an earlier month: account and reference stay the same, the text of the old month is left out.</p>` : ""}
    ${s.amount != null && Math.abs(s.amount - b.amount) >= 0.01 ? `<p class="muted">${tr`The plan says ${fmt2(b.amount)}.`}</p>` : ""}
    <p class="ask"><b>Have you paid?</b></p>
    <div class="paybtns"><button class="btn" type="button" data-close>Not yet</button><button class="btn primary" type="button" data-paid="${id}">Yes, paid</button></div>`;
  $("#pay").showModal();
}
const dateFull = (iso) => new Date(iso + "T12:00").toLocaleDateString(DATUM, { day: "numeric", month: "long", year: "numeric" });
async function markPaid(id, paid) {
  const b = state.data.today.main_bills_this_month.find((x) => x.id === id);
  try {
    await post(`/api/plan/bill/${id}/paid`, { paid, slip_id: b?.slip?.id ?? null });
    paid ? calc.gone.add(id) : calc.gone.delete(id);
    if ($("#pay").open) $("#pay").close();
    await load();
    toast(paid ? tr`${T(b.name)}: marked as paid.` : T("Marked as not paid."));
  } catch (err) { toast(T("Saving failed: ") + err.message, 8000); }
}

// ------------------------------------------------------------------ 1b · exact balance calculator
let wfChart;
const calc = { gone: new Set() };
function initCalc() {
  const t = state.data.today;
  calc.gone = new Set(t.main_bills_this_month.filter((b) => b.paid).map((b) => b.id));
  const m = t.manual;
  $("#calcAmount").value = m ? m.amount : "";
  $("#calcAmount").placeholder = t.main_balance != null ? t.main_balance.toFixed(2) : "";
  $("#calcDate").value = m ? m.date : t.date;
  $("#calcSalary").checked = m ? m.salary_in : !t.salary_open;
  for (const id of ["#calcAmount", "#calcDate", "#calcSalary"]) $(id).disabled = false;
}
function calcValues() {
  const t = state.data.today;
  const typed = $("#calcAmount").value;
  const amount = typed === "" ? t.main_balance : Number(typed);
  const open = t.main_bills_this_month.filter((b) => !calc.gone.has(b.id));
  const openSum = open.reduce((s, b) => s + b.amount, 0);
  // paid by you, not debited yet: still inside the balance, unless you type in one of a later day
  const later = (b) => typed !== "" && $("#calcDate").value > b.marked.paid_on;
  const pending = t.main_bills_this_month.filter((b) => b.marked && !later(b)).reduce((s, b) => s + b.marked.amount, 0);
  const move = amount - pending - openSum - t.reserve_now - state.buffer;
  return { amount, pending, typed: typed !== "", open, openSum, move, reserve: t.reserve_now, buffer: state.buffer };
}
// What the money on the everyday account is for: the fixed costs of this salary cycle (loans included), the rest is free.
// Money already moved in this cycle counts too, so the free amount stays the same before and after the transfer.
function freeAfterAll(v, salary) {
  const b = state.data.budget, moved = state.data.today.moved_to_spending || 0;
  const fixed = b.spending_costs + b.loan_base;
  return { fixed, moved, free: moved + v.move + salary - fixed };
}
function renderCalc() {
  const t = state.data.today;
  if (!renderCalc.done) { initCalc(); renderCalc.done = true; }
  const chip = $("#srcChip");
  chip.className = "srcchip" + (t.balance_source === "manual" ? " manual" : "");
  chip.textContent = t.balance_source === "manual"
    ? tr`using your entry: ${fmt2(t.main_balance)} on ${day(t.main_balance_date)}`
    : tr`bank data: ${fmt2(t.main_balance)} on ${day(t.main_balance_date)}`;
  $("#calcReset").hidden = t.balance_source !== "manual";
  $("#calcBills").innerHTML = t.main_bills_this_month.map((b) => {
    if (b.marked) calc.gone.add(b.id);
    const gone = calc.gone.has(b.id);
    const pay = b.marked ? html`<button class="btn small ghost" type="button" data-unpay="${b.id}">Undo</button>`
      : b.slip ? html`<button class="qrbtn" type="button" data-pay="${b.id}" title="Pay with QR code" aria-label="Pay with QR code">${QR_ICON}</button>`
        : b.slip_missing ? html`<small class="noslip" title="No unused payment slip is filed for this bill. It appears here as soon as the new bill has been filed.">slip missing</small>` : "<span></span>";
    return `<li class="${gone ? "gone" : ""}"><input type="checkbox" id="bill${b.id}" data-bill="${b.id}" ${gone ? "checked" : ""} ${b.marked ? "disabled" : ""} />
      <label for="bill${b.id}">${esc(T(b.name))}<small>${b.day ? `~${b.day}.` : ""}</small>${b.paid_by_bank ? html`<span class="bank">✓ seen in bank data</span>` : ""}${b.marked ? `<span class="bank">✓ ${tr`paid ${day(b.marked.paid_on)}, debit to follow`}</span>` : ""}</label>
      ${pay}<b>${fmt2(b.amount)}</b></li>`;
  }).join("") || html`<li><span></span><span class="muted">Nothing left this month.</span><span></span></li>`;
  updateCalc();
}
function updateCalc() {
  const v = calcValues(), t = state.data.today;
  const steps = [{ label: tr`${MAIN()} balance`, from: 0, to: v.amount, color: css("--pos") }];
  let run = v.amount;
  if (v.pending) { steps.push({ label: T("Paid, not debited yet"), from: run - v.pending, to: run, color: css("--text-muted"), neg: v.pending }); run -= v.pending; }
  v.open.forEach((b) => { steps.push({ label: T(b.name).replace(/\s*\(.*\)$/, ""), from: run - b.amount, to: run, color: css("--series-2"), neg: b.amount }); run -= b.amount; });
  steps.push({ label: T("Reserve (annual)"), from: run - v.reserve, to: run, color: gcolor("annual"), neg: v.reserve }); run -= v.reserve;
  steps.push({ label: T("Safety buffer"), from: run - v.buffer, to: run, color: css("--text-muted"), neg: v.buffer }); run -= v.buffer;
  steps.push({ label: "→ " + SPEND(), from: 0, to: Math.max(run, 0), color: css("--series-1"), result: true });
  wfChart?.destroy();
  wfChart = new Chart($("#waterfall"), {
    type: "bar",
    data: { labels: steps.map((s) => s.label), datasets: [{ data: steps.map((s) => [s.from, s.to]), backgroundColor: steps.map((s) => s.color),
      borderRadius: 4, borderSkipped: false, maxBarThickness: 46 }] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: {
        backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"), borderColor: css("--border"), borderWidth: 1, padding: 10,
        callbacks: { label: (c) => { const s = steps[c.dataIndex]; return s.neg ? tr` − ${fmt2(s.neg)} → ${fmt2(s.from)} left` : ` ${fmt2(s.to)}`; } } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: css("--text-muted"), maxRotation: 40, minRotation: 0, autoSkip: false, font: { size: 11 } } },
        y: { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--text-muted"), callback: (x) => fmt(x) } },
      },
    },
  });
  const box = $("#calcMove").closest(".move");
  box.classList.toggle("short", v.move < 0);
  $("#calcMove").textContent = fmt2(Math.max(v.move, 0));
  const salaryLater = !$("#calcSalary").checked && t.salary_expected;
  const f = freeAfterAll(v, salaryLater || 0), b = state.data.budget;
  $("#calcMoveLbl").textContent = tr`Transfer to ${SPEND()} now`;
  $("#calcFixedLbl").textContent = tr`Needed on ${SPEND()} for fixed costs`;
  $("#calcFixed").textContent = fmt2(f.fixed);
  $("#calcFixedNote").textContent = [T("taxes, loans, subscriptions … of this salary cycle"), b.loan_eur
    ? tr`${fmt2(b.loan_eur, "EUR")} of it to ${b.loan_account} (${fmt2(b.loan_base)})` : ""].filter(Boolean).join(" · ");
  $("#calcFree").textContent = fmt2(f.free);
  // the card's subscriptions are listed, but no card bill is planned: it still comes out of the free amount
  const cardOpen = state.data.items.some((i) => i.active && i.kind === "card")
    && !state.data.items.some((i) => i.active && i.kind === "monthly" && i.account === "main" && !state.groupOf[i.id]);
  $("#calcFreeNote").textContent = [T("after all fixed costs"), f.moved ? tr`${fmt2(f.moved)} already moved is included` : "",
    salaryLater ? T("expected salary is included") : "", cardOpen ? T("the credit card bill still comes off") : ""].filter(Boolean).join(" · ");
  $("#calcNote").textContent = v.move < 0
    ? tr`${MAIN()} is short by ${fmt2(-v.move)} – move this from ${SPEND()} to ${MAIN()}.`
    : (v.pending ? tr`${fmt2(v.pending)} already paid by you but not debited yet is taken off. ` : "")
      + tr`${fmt2(v.amount - v.pending)} − ${fmt2(v.openSum)} still to be debited − ${fmt2(v.reserve)} reserve − ${fmt2(v.buffer)} buffer`
      + (salaryLater ? tr` · salary (${fmt(t.salary_expected)}) not yet included` : "");
}

// ------------------------------------------------------------------ 2 · forecast
const todayLine = {
  id: "todayLine",
  afterDatasetsDraw(chart, _, opts) {
    const i = chart.data.labels.indexOf(opts.label);
    if (i < 0) return;
    const x = chart.scales.x.getPixelForValue(i), { top, bottom } = chart.chartArea, c = chart.ctx;
    c.save(); c.strokeStyle = css("--text-muted"); c.setLineDash([2, 3]); c.beginPath(); c.moveTo(x, top); c.lineTo(x, bottom); c.stroke();
    c.setLineDash([]); c.fillStyle = css("--text-muted"); c.font = "11px -apple-system, sans-serif"; c.fillText(T("today"), x + 4, top + 10); c.restore();
  },
};
function renderForecast() {
  const f = state.data.forecast, t = state.data.today;
  const mustStay = t.reserve_now + state.buffer;
  const pts = f.points;
  const labels = pts.map((p) => p.date);
  const pos = css("--pos"), out = css("--series-2"), line = css("--series-1");
  const opts = {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: false },
      todayLine: { label: t.date },
      tooltip: {
        backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"),
        borderColor: css("--border"), borderWidth: 1, padding: 12, displayColors: false,
        callbacks: {
          title: (items) => `${wday(labels[items[0].dataIndex])} ${day(labels[items[0].dataIndex])}`,
          label: () => null,
          afterBody: (items) => {
            const p = pts[items[0].dataIndex];
            return [
              ...p.events.map((e) => `${e.amount > 0 ? "▲" : "▼"} ${T(e.name)}: ${fmt2(e.amount)}`),
              ...(p.events.length ? [""] : []),
              tr`${MAIN()} balance: ${fmt(p.balance)}`,
              tr`Must stay: ${fmt(mustStay)}`,
              tr`Could be moved: ${fmt(Math.max(p.balance - mustStay, 0))}`,
            ];
          },
        },
      },
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: css("--text-muted"), maxRotation: 0, autoSkip: true, maxTicksLimit: 10, callback: (v) => day(labels[v]) } },
      y: { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--text-muted"), callback: (v) => fmt(v) } },
    },
  };
  fcChart?.destroy();
  fcChart = new Chart($("#forecast"), {
    type: "line",
    plugins: [todayLine],
    data: {
      labels,
      datasets: [
        { label: T("Must stay"), data: pts.map(() => mustStay), borderColor: css("--text-secondary"), borderDash: [6, 5],
          borderWidth: 1.5, pointRadius: 0, fill: false },
        { label: tr`${MAIN()} balance`, data: pts.map((p) => p.balance), stepped: "before", borderColor: line, borderWidth: 2.5,
          fill: { target: 0, above: alpha(line, 0.16), below: alpha(css("--neg"), 0.16) },
          pointRadius: pts.map((p) => (p.events.length ? 5 : 0)), pointHoverRadius: 7,
          pointBackgroundColor: pts.map((p) => (p.events.reduce((s, e) => s + e.amount, 0) > 0 ? pos : out)),
          pointBorderColor: css("--surface-1"), pointBorderWidth: 2 },
      ],
    },
    options: opts,
  });
  $("#events").innerHTML = f.events.map((e) => `
    <div class="ev ${e.amount > 0 ? "in" : ""}"><div class="d">${wday(e.date)} ${day(e.date)}</div>
      <div class="n" title="${esc(T(e.name))}">${esc(T(e.name))}</div><div class="a">${e.amount > 0 ? "+" : ""}${fmt2(e.amount)}</div></div>`).join("");
}

// ------------------------------------------------------------------ 3 · sankey
function flowModel() {
  const d = state.data, b = d.budget, rate = Number(d.settings.eur_chf);
  const act = d.items.filter((i) => i.active);
  const groupLabel = Object.fromEntries(d.groups.groups.map((g) => [g.key, T(g.label)]));
  const sumBy = (list) => {
    const m = {};
    list.forEach((i) => { const k = state.groupOf[i.id]; if (k) m[k] = (m[k] || 0) + i.per_month_base; });
    return Object.entries(m).sort((a, c) => GROUP_ORDER.indexOf(a[0]) - GROUP_ORDER.indexOf(c[0]));
  };
  const ubsCash = act.filter((i) => i.account === "main" && ["monthly", "periodic", "saving"].includes(i.kind));
  const ubs = sumBy(ubsCash);
  // outflows of the main account that are no fixed cost (the credit card bill): own grey leaf, so in = out
  const ubsOther = ubsCash.filter((i) => !state.groupOf[i.id]);
  // fixed transfers you route through another own account ("everyday EUR → bank B → Ben"): everyday → bank B → Ben
  const isVia = (i) => i.account === "spending" && i.kind === "monthly" && i.section === "Transfers";
  const via = act.filter(isVia).map((i) => {
    const parts = i.name.split("→").map((x) => x.trim());
    return { id: i.id, acct: parts.length > 2 ? parts[1] : T("Transfer"), leaf: T(parts[parts.length - 1]), v: i.per_month_base,
             eur: i.currency === "EUR" ? i.amount : null };
  });
  const rev = sumBy(act.filter((i) => i.account === "spending" && ["monthly", "periodic"].includes(i.kind) && !isVia(i)));
  const cons = act.filter((i) => i.kind === "loan").map((i) => ({ name: T(i.name), v: i.per_month_base, eur: i.currency === "EUR" ? i.amount : i.amount / rate }));
  const consTotal = cons.reduce((s, c) => s + c.v, 0);
  const viaTotal = via.reduce((s, x) => s + x.v, 0);
  const free = b.to_spending - rev.reduce((s, r) => s + r[1], 0) - consTotal - viaTotal;
  const nodes = [], links = [];
  const node = (id, label, col, kind, color) => (nodes.push({ id, label, col, kind, color }), id);
  // what each block is made of, shown when hovering it: rows of {name, v (CHF/month), sub}
  const det = {};
  const itemRow = (i) => ({
    name: T(i.name), v: i.per_month_base,
    sub: i.kind === "periodic" || i.kind === "saving"
      ? tr`${fmt2(i.amount, i.currency)} in ${(i.months || "").split(",").map((m) => MONTHS[m - 1]).join(", ")}`
      : i.currency === "EUR" ? fmt2(i.amount, "EUR") : "",
  });
  // "27.00 EUR = Music 18.00 + Storage 12.00 (…) − Video 3.00" → one row per part, in EUR
  const sheetRows = (txt) => {
    const rhs = (txt || "").split("=").slice(1).join("=").replace(/\([^)]*\)/g, " ");
    const parts = (" + " + rhs.trim()).split(/\s([+−-])\s/).slice(1);
    const rows = [];
    for (let i = 0; i + 1 < parts.length; i += 2) {
      const m = parts[i + 1].trim().match(/^(.*\S)\s+(\d+(?:[.,]\d+)?)$/);
      if (m) rows.push({ name: m[1] + (parts[i] === "+" ? "" : T(" (your share back)")),
                         eur: (parts[i] === "+" ? 1 : -1) * Number(m[2].replace(",", ".")) });
    }
    return rows.length > 1 ? rows : null;
  };
  const groupRows = (list, k) => list.filter((i) => state.groupOf[i.id] === k).map(itemRow);
  node("salary", T("Salary"), 0, "acct", css("--pos"));
  node("ubs", MAIN(), 1, "acct", css("--text-primary"));
  node("revolut", SPEND(), 2, "acct", css("--text-primary"));
  ubs.forEach(([k, v]) => { node("u_" + k, groupLabel[k], 2, "leaf", gcolor(k)); links.push({ s: "ubs", t: "u_" + k, v, color: gcolor(k) });
    det["u_" + k] = { rows: groupRows(ubsCash, k), note: k === "annual" ? T("Monthly share of the reserve: paid when due, saved up in between.") : "" }; });
  ubsOther.forEach((i) => { node("uo_" + i.id, tr`${T(i.name)} (variable)`, 2, "leaf", css("--text-muted"));
    links.push({ s: "ubs", t: "uo_" + i.id, v: i.per_month_base, color: css("--text-muted") });
    det["uo_" + i.id] = { rows: [itemRow(i)], note: T(i.note || "") }; });
  if (consTotal) node("loan", b.loan_account, 3, "acct", css("--text-primary"));
  const revItems = act.filter((i) => i.account === "spending" && ["monthly", "periodic"].includes(i.kind) && !isVia(i));
  rev.forEach(([k, v]) => { node("r_" + k, groupLabel[k], 3, "leaf", gcolor(k)); links.push({ s: "revolut", t: "r_" + k, v, color: gcolor(k) });
    det["r_" + k] = { rows: groupRows(revItems, k) }; });
  [...new Set(via.map((x) => x.acct))].forEach((a) => node("via_" + a, a, 3, "acct", css("--text-primary")));
  if (free > 0) node("free", T("Free to spend or save"), 3, "free", css("--pos"));
  via.forEach((x) => { node("vl_" + x.id, x.leaf, 4, "leaf", gcolor("subs"));
    const it = act.find((i) => i.id === x.id);
    det["vl_" + x.id] = { rows: sheetRows(it.sheet_value) || [itemRow(it)], note: T(it.note || ""),
                          totalEur: it.currency === "EUR" ? it.amount : null };
    links.push({ s: "via_" + x.acct, t: "vl_" + x.id, v: x.v, color: gcolor("subs"), eur: x.eur }); });
  const consItems = act.filter((i) => i.kind === "loan");
  cons.forEach((c, i) => { node("c_" + i, c.name, 4, "leaf", gcolor("loans")); links.push({ s: "loan", t: "c_" + i, v: c.v, color: gcolor("loans"), eur: c.eur });
    det["c_" + i] = { rows: [itemRow(consItems[i])], note: T(consItems[i].note || "") }; });
  const sal = act.filter((i) => i.kind === "income");
  det.salary = { rows: sal.map(itemRow), note: tr`Arrives on ${MAIN()} around the ${sal[0]?.typical_day || 25}.` };
  det.free = { rows: [
      { name: `${MAIN()} → ${SPEND()}`, v: b.to_spending },
      ...rev.map(([k, v]) => ({ name: groupLabel[k], v: -v })),
      ...(consTotal ? [{ name: tr`to ${b.loan_account}`, v: -consTotal }] : []),
      ...[...new Set(via.map((x) => x.acct))].map((a) => ({ name: tr`to ${a}`, v: -via.filter((x) => x.acct === a).reduce((s, x) => s + x.v, 0) })),
    ], note: T("Not planned: day-to-day spending, travel, saving or investing.") };
  links.unshift({ s: "salary", t: "ubs", v: b.income, color: css("--pos"), move: true });
  links.splice(1, 0, { s: "ubs", t: "revolut", v: b.to_spending, color: css("--series-1"), move: true });
  if (consTotal) links.push({ s: "revolut", t: "loan", v: consTotal, color: css("--series-1"), move: true, eur: b.loan_eur });
  [...new Set(via.map((x) => x.acct))].forEach((a) => {
    const xs = via.filter((x) => x.acct === a), eurs = xs.map((x) => x.eur);
    links.push({ s: "revolut", t: "via_" + a, v: xs.reduce((s, x) => s + x.v, 0), color: css("--series-1"), move: true,
                 eur: eurs.every((e) => e != null) ? eurs.reduce((s, e) => s + e, 0) : null });
  });
  if (free > 0) links.push({ s: "revolut", t: "free", v: free, color: css("--pos") });
  // accounts: where their money goes (outgoing bands) – filled in from the links
  nodes.filter((n) => n.kind === "acct" && !det[n.id]).forEach((n) => {
    const lbl = Object.fromEntries(nodes.map((x) => [x.id, x.label]));
    det[n.id] = { rows: links.filter((l) => l.s === n.id).sort((a, c) => c.v - a.v)
      .map((l) => ({ name: (l.move ? "→ " : "") + lbl[l.t], v: l.v, sub: l.eur ? fmt2(l.eur, "EUR") : "" })) };
  });
  nodes.forEach((n) => (n.detail = det[n.id]));
  return { nodes, links, income: b.income };
}

function renderSankey() {
  const { nodes, links, income } = flowModel();
  const W = 1120, H = 520, NW = 12, PAD = 16, COLX = [0, 210, 450, 700, 930];
  const cols = [0, 1, 2, 3, 4].map((c) => nodes.filter((n) => n.col === c));
  const valueOf = (n) => Math.max(links.filter((l) => l.t === n.id).reduce((s, l) => s + l.v, 0),
                                  links.filter((l) => l.s === n.id).reduce((s, l) => s + l.v, 0));
  const maxCount = Math.max(...cols.map((c) => c.length));
  const k = (H - PAD * (maxCount - 1)) / income;
  const byIdPre = Object.fromEntries(nodes.map((n) => [n.id, n]));
  // order inside a column: account nodes (money moving on) first, then leaves in group order, "free" last
  cols.forEach((col) => {
    let y = 0;
    col.forEach((n) => { n.v = valueOf(n); const src = links.find((l) => l.t === n.id); n.py = src && byIdPre[src.s]?.y || 0; });
    // accounts first (bigger first), then leaves in group order, "free" last
    col.sort((a, b) => (a.kind === "acct" && b.kind === "acct" ? b.v - a.v : a.kind === "acct" ? -1 : b.kind === "acct" ? 1
      : a.kind === "free" ? 1 : b.kind === "free" ? -1 : a.py - b.py));  // leaves: grouped under the account they come from
    col.forEach((n) => {
      if (n.kind === "acct" && y > 0) y += 14;  // room for the account's label above its bar
      n.x = COLX[n.col]; n.y = y; n.h = Math.max(n.v * k, 3); y += n.h + PAD; n.outY = n.y; n.inY = n.y;
    });
  });
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  // links leave/enter in the order of their partner's position, so bands don't cross
  const sorted = [...links].sort((a, b) => byId[a.t].y - byId[b.t].y);
  const paths = sorted.map((l) => {
    const s = byId[l.s], t = byId[l.t], h = Math.max(l.v * k, 1);
    const x0 = s.x + NW, x1 = t.x, y0 = s.outY, y1 = t.inY, xm = (x0 + x1) / 2;
    s.outY += h; t.inY += h;
    const dPath = `M${x0},${y0} C${xm},${y0} ${xm},${y1} ${x1},${y1} L${x1},${y1 + h} C${xm},${y1 + h} ${xm},${y0 + h} ${x0},${y0 + h} Z`;
    const share = (l.v / income * 100).toFixed(0);
    const tipHtml = html`${esc(s.label)} → <b>${esc(t.label)}</b><br><b>${fmt2(l.v)}</b> per month${l.eur ? ` (≈ ${fmt2(l.eur, "EUR")})` : ""} · ${share}% of the salary`;
    return `<path class="link" d="${dPath}" fill="${l.color}" opacity="${l.move ? 0.42 : 0.3}" data-s="${l.s}" data-t="${l.t}" data-tip="${esc(tipHtml)}"></path>`;
  });
  const money = (v, cur) => (v < 0 ? "− " : "") + fmt2(Math.abs(v), cur);
  const nodeTip = (n) => {
    const dt = n.detail, share = (n.v / income * 100).toFixed(0);
    let h = html`<b>${esc(n.label)}</b> · <b>${fmt2(n.v)}</b> per month · ${share}% of the salary`;
    if (dt && dt.rows.length) {
      h += `<table class="tiptab">` + dt.rows.map((r) => `<tr><td>${esc(r.name)}${r.sub ? `<small>${esc(r.sub)}</small>` : ""}</td>`
        + `<td>${money(r.v != null ? r.v : r.eur, r.v != null ? BASIS : "EUR")}</td></tr>`).join("");
      const eurOnly = dt.rows.every((r) => r.v == null && r.eur != null);
      if (dt.rows.length > 1) h += html`<tr class="sum"><td>Total</td><td>${eurOnly ? fmt2(dt.totalEur ?? dt.rows.reduce((s, r) => s + r.eur, 0), "EUR") : fmt2(dt.rows.reduce((s, r) => s + (r.v || 0), 0))}</td></tr>`;
      h += `</table>`;
    }
    if (dt && dt.note) h += `<div class="tipnote">${esc(dt.note)}</div>`;
    return h;
  };
  const labels = nodes.map((n) => {
    const leaf = !links.some((l) => l.s === n.id);
    const x = leaf ? n.x + NW + 8 : n.x, y = leaf ? n.y + n.h / 2 + 4 : n.y - 8;
    const inEur = links.find((l) => l.t === n.id && l.eur);
    // money for an account abroad: the euro amount is the real one, the base currency only its equivalent
    const abroad = inEur && (n.id === "loan" || n.id.startsWith("via_") || n.id.startsWith("c_") || n.id.startsWith("vl_"));
    const val = abroad ? fmt2(inEur.eur, "EUR") : fmt(n.v), eur = abroad && n.kind === "acct" ? ` · ≈ ${fmt(n.v)}` : "";
    return n.kind === "acct"
      ? `<text class="acct" x="${x}" y="${y}">${esc(n.label)}</text><text class="v" x="${x + n.label.length * 8 + 10}" y="${y}">${val}${eur}</text>`
      : `<text x="${x}" y="${y}"><tspan class="v">${val}</tspan>  ${esc(n.col === 4 ? n.label.replace(/\s*\(.*\)$/, "").replace(/\s+\d{6,}$/, "") : n.label)}</text>`;  // last column: no room for "(your half)" or a contract number, the tooltip has it
  });
  // each block: bar + label in one hover group; an invisible wider strip makes thin bars easy to hit
  const groups = nodes.map((n, i) => `<g class="node" data-id="${n.id}" data-tip="${esc(nodeTip(n))}">
    <rect class="hit" x="${n.x - 4}" y="${n.y - 4}" width="${NW + 8}" height="${n.h + 8}"></rect>
    <rect x="${n.x}" y="${n.y}" width="${NW}" height="${n.h}" rx="3" fill="${n.color}"></rect>${labels[i]}</g>`);
  $("#sankey").innerHTML = html`<svg viewBox="-4 -26 ${W + 4} ${H + 40}" role="img" aria-label="Monthly money flow">${paths.join("")}${groups.join("")}</svg>`;
  $("#flowNote").textContent = `1 EUR = ${state.data.settings.eur_chf} ${BASIS}`;
  $("#sankey").querySelectorAll(".link").forEach((p) => {
    p.addEventListener("mousemove", (e) => tip.show(p.dataset.tip, e));
    p.addEventListener("mouseleave", () => tip.hide());
  });
  const svg = $("#sankey svg");
  svg.querySelectorAll(".node").forEach((g) => {
    g.addEventListener("mousemove", (e) => tip.show(g.dataset.tip, e));
    g.addEventListener("mouseenter", () => {
      svg.classList.add("focus");
      svg.querySelectorAll(".link").forEach((p) => p.classList.toggle("on", p.dataset.s === g.dataset.id || p.dataset.t === g.dataset.id));
    });
    g.addEventListener("mouseleave", () => { tip.hide(); svg.classList.remove("focus"); });
  });
}

// ------------------------------------------------------------------ 4 · donut + checklist
function renderDonut() {
  const g = state.data.groups, gs = g.groups;
  const colors = gs.map((x) => gcolor(x.key));
  const center = (title, amount, sub) => ($("#donutCenter").innerHTML = `<div class="s">${title}</div><div class="big">${fmt(amount)}</div><div class="s">${sub}</div>`);
  const pct = (v) => `${(v / g.income * 100).toFixed(0)}%`;
  const showFree = () => center(T("free every month"), g.free, tr`${pct(g.free)} of ${fmt(g.income)}`);
  donutChart?.destroy();
  donutChart = new Chart($("#donut"), {
    type: "doughnut",
    data: { labels: [...gs.map((x) => T(x.label)), T("Free")], datasets: [{
      data: [...gs.map((x) => x.amount), Math.max(g.free, 0)],
      backgroundColor: [...colors, css("--grid")], borderColor: css("--surface-1"), borderWidth: 2, hoverOffset: 6 }] },
    options: {
      cutout: "68%", animation: false, responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      onHover: (_, els) => els.length && els[0].index < gs.length
        ? center(T(gs[els[0].index].label), gs[els[0].index].amount, tr`${pct(gs[els[0].index].amount)} of the salary`) : showFree(),
      onClick: (_, els) => els.length && els[0].index < gs.length && setFilter(gs[els[0].index].key),
    },
  });
  $("#donut").addEventListener("mouseleave", showFree);
  showFree();
  $("#dlegend").innerHTML = gs.map((x) => `
    <li data-g="${x.key}" class="${state.filter === x.key ? "on" : ""}"><i class="sw" style="background:${gcolor(x.key)}"></i>
      <span>${esc(T(x.label))}</span><b>${fmt(x.amount)}</b><span class="p">${pct(x.amount)}</span></li>`).join("")
    + html`<li class="free"><i class="sw" style="background:var(--grid);border:1px solid var(--border)"></i><span>Free</span><b>${fmt(g.free)}</b><span class="p">${pct(g.free)}</span></li>`
    + html`<li class="free" style="border:0;margin:0;padding-top:2px;font-weight:400;color:var(--text-muted)"><span></span><span>Salary</span><b>${fmt(g.income)}</b><span class="p">100%</span></li>`;
}

function renderChecklist() {
  const d = state.data, items = d.items.filter((i) => i.active);
  const cyc = new Date(d.today.cycle_month + "-01T12:00").toLocaleDateString(DATUM, { month: "long", year: "numeric" });
  $("#monthTitle").textContent = tr`${cyc} (salary cycle from ${day(d.today.cycle_start)})`;
  const row = (done, name, amount, when) =>
    `<li class="${done ? "done" : "todo"}"><span class="mark">${done ? "✓" : ""}</span><span class="nm">${esc(T(name))}<span class="when">${when}</span></span><b>${amount}</b></li>`;
  const out = [];
  const sal = items.find((i) => i.kind === "income");
  out.push(html`<li class="group">Money in</li>`);
  if (sal) out.push(row(sal.paid_this_month, sal.name, fmt2(sal.paid_this_month ? sal.actual.this_month : sal.amount),
    sal.paid_this_month ? tr`received ${day(sal.actual.last_date)}` : tr`expected ~${sal.typical_day}.`));
  out.push(html`<li class="group">Your transfers</li>`);
  const toRev = items.find((i) => i.kind === "transfer" && i.account === "spending");
  const toLoan = items.find((i) => i.kind === "transfer" && i.account === d.budget.loan_account);
  if (toRev) { const v = toRev.actual?.this_month || 0; out.push(row(v > 0, `${MAIN()} → ${SPEND()}`, fmt2(v), v ? T("moved so far") : tr`move ${fmt(Math.max(movableNow(), 0))} now`)); }
  if (toLoan) {
    const v = toLoan.actual?.this_month || 0, p = d.today.loan_plan_eur;
    out.push(row(v >= p * 0.95, `${SPEND()} EUR → ${d.budget.loan_account}`, `${fmt2(v, "EUR")} / ${fmt2(p, "EUR")}`, v >= p * 0.95 ? T("done") : tr`send ${fmt2(p - v, "EUR")}`));
  }
  // other fixed transfers you make yourself (e.g. everyday account → another own account → someone), section "Transfers"
  items.filter((i) => i.section === "Transfers" && i.kind === "monthly").forEach((i) => {
    const v = i.actual?.this_month || 0, ok = v >= i.amount * 0.95;
    out.push(row(ok, i.name, `${fmt2(v, i.currency)} / ${fmt2(i.amount, i.currency)}`, ok ? tr`done ${day(i.actual.last_date)}` : tr`send ${fmt2(i.amount - v, i.currency)}`));
  });
  const tax = items.find((i) => i.section === "Taxes");
  if (tax) out.push(row(tax.paid_this_month, tax.name, fmt2(tax.amount), tax.paid_this_month ? tr`done ${day(tax.actual.last_date)}` : tr`automatic ~${tax.typical_day || 25}.`));
  out.push(html`<li class="group">${tr`Bills from ${MAIN()}`}</li>`);
  const bills = items.filter((i) => i.account === "main" && ["monthly", "periodic", "saving"].includes(i.kind) && i.due_this_month)
    .sort((a, b) => (a.typical_day || 99) - (b.typical_day || 99));
  bills.forEach((i) => out.push(row(i.paid_this_month, i.name, fmt2(i.marked_paid ? i.marked_paid.amount : i.paid_this_month ? i.actual?.this_month || i.amount : i.amount),
    i.marked_paid ? tr`paid ${day(i.marked_paid.paid_on)}, debit to follow` : i.paid_this_month && i.actual?.this_month ? tr`paid ${day(i.actual.last_date)}` : tr`due ~${i.typical_day || "?"}.`)));
  $("#checklist").innerHTML = out.join("");
  const done = bills.filter((i) => i.paid_this_month).length;
  $("#progress").innerHTML = html`${tr`${done} of ${bills.length} bills from ${MAIN()} paid · statement up to ${day(d.today.statement_date)}`}<div class="track"><span style="width:${bills.length ? done / bills.length * 100 : 0}%"></span></div>`;
}

// ------------------------------------------------------------------ 5 · plan table
const STATUS = { ok: T("matches"), differs: T("differs"), not_found: T("not found"), unverifiable: T("no bank data"), tracked: T("tracked") };
const whenOf = (i) => i.months ? i.months.split(",").map((m) => MONTHS[m - 1]).join(", ") : tr`monthly${i.typical_day ? ` ~${i.typical_day}.` : ""}`;
function setFilter(key) {
  state.filter = state.filter === key ? null : key;
  renderDonut(); renderPlan();
  if (state.filter) $("#planCard").scrollIntoView({ behavior: "smooth", block: "start" });
}
function renderPlan() {
  const d = state.data, rows = [];
  const label = state.filter && d.groups.groups.find((g) => g.key === state.filter)?.label;
  $("#filterChip").hidden = !label; $("#filterChip").textContent = T(label || "");
  let section = null;
  const secOrder = [...new Set(d.items.map((i) => i.section))];
  d.items.filter((i) => !state.filter || state.groupOf[i.id] === state.filter)
    .sort((a, b) => secOrder.indexOf(a.section) - secOrder.indexOf(b.section)).forEach((i) => {
    if (i.section !== section) { section = i.section; rows.push(`<tr class="section"><td colspan="8">${esc(T(section || ""))}</td></tr>`); }
    const a = i.actual?.found ? i.actual : null;
    const diff = a && i.amount && i.status === "differs" ? a.last_amount - i.amount : null;
    const g = state.groupOf[i.id];
    const plan = i.kind === "transfer"
      ? `<span class="muted">${i.account === "spending" ? fmt2(d.budget.to_spending) : fmt2(d.budget.loan_eur, "EUR")}</span>`
      : `<input class="amt" type="number" step="0.05" value="${i.amount}" data-id="${i.id}" /> <span class="muted">${i.currency !== BASIS ? `${i.currency}<br>≈ ${fmt2(i.per_month_base)}` : ""}</span>`;
    rows.push(html`<tr class="${i.active ? "" : "off"}">
      <td><input type="checkbox" ${i.active ? "checked" : ""} data-toggle="${i.id}" title="Count this item" /></td>
      <td class="name">${g ? `<i class="gsw" style="background:${gcolor(g)}"></i>` : ""}${esc(T(i.name))}${i.note ? `<small>${esc(T(i.note))}</small>` : ""}</td>
      <td>${esc(konto(i.account))}</td><td>${whenOf(i)}</td><td class="num">${plan}</td>
      <td class="num actual">${a ? `${fmt2(a.last_amount, a.currency)}<small>${day(a.last_date)}${diff ? ` · ${diff > 0 ? "+" : ""}${diff.toFixed(2)}` : ""}</small>` : "—"}</td>
      <td class="sheet">${esc(T(i.sheet_value || ""))}</td>
      <td>${i.active ? `<i class="badge ${i.status}">${STATUS[i.status]}</i>` : html`<i class="badge off">off</i>`}</td></tr>`);
  });
  $("#planBody").innerHTML = rows.join("");
}

// ------------------------------------------------------------------ 6 · calendar
// Blocks: bills due per budget month. Line: the reserve that has to sit on the main account – it rises by what you put aside each
// month and drops when the month's bills are paid (sawtooth). Rows below: the same numbers to read off.
const CAL_H = 150;
function renderCalendar() {
  const cal = state.data.calendar, t = state.data.today, cur = t.cycle_month;
  const max = Math.max(...cal.map((m) => Math.max(m.total, m.needed)), 1), color = gcolor("annual");
  renderCalendar.max = max;
  $("#calSwBill").style.background = color;
  $("#calNote").innerHTML = html`${tr`${fmt(cal.reduce((s, m) => s + m.total, 0))} due in 12 months · should be on ${MAIN()} now:`} <b>${fmt(t.reserve_now)}</b> · put aside ~${fmt(state.data.budget.main_reserve)}/month`;
  const label = (m) => { const [y, mm] = m.month.split("-"); return `${MONTHS[mm - 1]}${mm === "01" ? ` ${y.slice(2)}` : ""}`; };
  const monthTip = (m) => {
    const [y, mm] = m.month.split("-"), nx = cal[cal.indexOf(m) + 1];
    return html`<b>${MONTHS[mm - 1]} ${y}</b><br>${tr`On ${MAIN()} at the start:`} <b>${fmt2(m.needed)}</b>`
      + (m.total ? html`<br>Bills: −${fmt2(m.total)} (${m.items.map((i) => esc(T(i.name))).join(", ")})` : html`<br>No annual bills`)
      + html`<br>Left after paying: ${fmt2(m.after)}<br>Put aside during the month: <b>+${fmt2(m.save)}</b>`
      + html`<br>→ ${fmt2(m.after + m.save)} at the start of ${nx ? MONTHS[nx.month.split("-")[1] - 1] : T("the next month")}`;
  };
  $("#calbars").innerHTML = `<div></div>` + cal.map((m) => {
    const [y, mm] = m.month.split("-");
    const segs = m.items.map((i, k) => `<div class="seg" style="height:${i.amount / max * CAL_H}px;background:${color};opacity:${1 - (k % 3) * 0.22}"
      data-tip="${esc(`<b>${esc(T(i.name))}</b><br>${fmt2(i.amount)} · ${MONTHS[mm - 1]} ${y}`)}"></div>`).join("");
    return `<div class="col ${m.month === cur ? "now" : ""}"><div class="amt">${m.total ? fmt(m.total) : ""}</div>
      <div class="stack">${segs}</div></div>`;
  }).join("");
  const row = (lbl, cls, f) => `<div class="rl">${lbl}</div>` + cal.map((m) => `<div class="${cls(m)}" data-tip="${esc(monthTip(m))}">${f(m)}</div>`).join("");
  // both forms are rendered; a narrow tile shows the short one (no currency) via a container query
  const both = (sign, v) => `<span class="lf">${sign}${fmt(v)}</span><span class="sf">${sign}${Math.round(v).toLocaleString(ZAHL)}</span>`;
  $("#calrows").innerHTML =
      row("", (m) => (m.month === cur ? "m now" : "m"), label)
    + row(tr`On ${MAIN()} at start`, () => "need", (m) => both("", m.needed))
    + row(T("Bills"), () => "", (m) => (m.total ? both("−", m.total) : "–"))
    + row(T("Put aside"), () => "", (m) => both("+", m.save));
  $("#calbars").querySelectorAll(".seg").forEach(bindTip);
  $("#calrows").querySelectorAll("[data-tip]").forEach(bindTip);
  drawCalLine(monthTip);
  if (!renderCalendar.bound) { renderCalendar.bound = true; addEventListener("resize", () => drawCalLine(monthTip)); }
}
function bindTip(el) {
  el.addEventListener("mousemove", (e) => tip.show(el.dataset.tip, e));
  el.addEventListener("mouseleave", () => tip.hide());
}
function drawCalLine(monthTip) {
  const cal = state.data.calendar, max = renderCalendar.max, svg = $("#calline"), wrap = $("#calwrap").getBoundingClientRect();
  const cols = [...$("#calbars").querySelectorAll(".col")];
  if (!cols.length || !wrap.width) return;
  const base = cols[0].querySelector(".stack").getBoundingClientRect().bottom - wrap.top;
  const y = (v) => base - v / max * CAL_H;
  const xs = cols.map((c) => { const r = c.getBoundingClientRect(); return { l: r.left - wrap.left, c: r.left - wrap.left + r.width / 2, r: r.right - wrap.left }; });
  // left edge at the level of the first month, then: drop at each column centre, rise to the next centre
  let d = `M${xs[0].l},${y(cal[0].needed)} L${xs[0].c},${y(cal[0].needed)}`;
  cal.forEach((m, k) => {
    d += ` L${xs[k].c},${y(m.after)}`;
    const nextX = k + 1 < cal.length ? xs[k + 1].c : xs[k].r;
    d += ` L${nextX},${y(k + 1 < cal.length ? cal[k + 1].needed : m.after + m.save)}`;
  });
  const last = xs[xs.length - 1].r;
  svg.setAttribute("viewBox", `0 0 ${wrap.width} ${wrap.height}`);
  svg.innerHTML = `<path class="area" d="${d} L${last},${base} L${xs[0].l},${base} Z"></path><path class="ln" d="${d}"></path>`
    + cal.map((m, k) => `<circle class="pt" cx="${xs[k].c}" cy="${y(m.needed)}" r="3.5" data-tip="${esc(monthTip(m))}"></circle>`).join("");
  svg.querySelectorAll(".pt").forEach(bindTip);
}

// ------------------------------------------------------------------ 7 · findings
function renderFindings() {
  const d = state.data;
  $("#findings").innerHTML = d.sheet_findings.map((f) => `<li>${esc(T(f))}</li>`).join("");
  $("#notInPlanBox").hidden = !d.not_in_plan.length;
  $("#notInPlan").innerHTML = d.not_in_plan.map((r, k) =>
    html`<li>${esc(r.name)} · ${T(r.interval)} ${fmt2(r.amount)} (${fmt(r.annual)}/year) <button class="btn small ghost" data-add="${k}">Add to plan</button></li>`).join("");
}

// ------------------------------------------------------------------ events
$("#calcAmount").addEventListener("input", updateCalc);
$("#calcSalary").addEventListener("change", updateCalc);
$("#calcBills").addEventListener("change", (e) => {
  const id = Number(e.target.dataset.bill); if (!id) return;
  e.target.checked ? calc.gone.add(id) : calc.gone.delete(id);
  e.target.closest("li").classList.toggle("gone", e.target.checked);
  updateCalc();
});
$("#calcDate").addEventListener("change", updateCalc);
$("#calcBills").addEventListener("click", (e) => {
  const el = e.target.closest("[data-pay], [data-unpay]"); if (!el) return;
  el.dataset.pay ? payDialog(Number(el.dataset.pay)) : markPaid(Number(el.dataset.unpay), false);
});
$("#pay").addEventListener("click", (e) => {
  if (e.target === e.currentTarget || e.target.closest("[data-close]")) return $("#pay").close();
  const ok = e.target.closest("[data-paid]");
  if (ok) { ok.disabled = true; markPaid(Number(ok.dataset.paid), true).finally(() => (ok.disabled = false)); }
});
$("#calcSave").addEventListener("click", async () => {
  const v = $("#calcAmount").value;
  if (v === "") { toast(tr`Type in your ${MAIN()} balance first.`); $("#calcAmount").focus(); return; }
  try {
    await post("/api/plan/balance", { amount: Number(v), date: $("#calcDate").value, salary_in: $("#calcSalary").checked, paid_ids: [...calc.gone].filter((id) => !state.data.today.main_bills_this_month.some((b) => b.id === id && b.marked)) });
    toast(T("Balance saved – all views now use it.")); renderCalc.done = false; await load();
  } catch (err) { toast(T("Saving failed: ") + err.message, 8000); }
});
$("#calcReset").addEventListener("click", async () => {
  await api("/api/plan/balance", { method: "DELETE" }); renderCalc.done = false; toast(T("Back to bank data.")); await load();
});
$("#calcCopy").addEventListener("click", async () => {
  const v = calcValues();
  try { await navigator.clipboard.writeText(Math.max(v.move, 0).toFixed(2)); toast(T("Amount copied")); } catch { toast(T("Copy not allowed by the browser")); }
});
let bufT;
$("#buffer").addEventListener("input", (e) => {
  state.buffer = Number(e.target.value);
  renderKpis(); renderForecast(); updateCalc();
  clearTimeout(bufT);
  bufT = setTimeout(() => post("/api/plan/settings", { buffer: state.buffer }).catch((err) => toast(T("Saving failed: ") + err.message)), 500);
});
$("#dlegend").addEventListener("click", (e) => { const li = e.target.closest("li[data-g]"); if (li) setFilter(li.dataset.g); });
$("#filterChip").addEventListener("click", () => setFilter(state.filter));
document.addEventListener("change", async (e) => {
  const el = e.target;
  try {
    if (el.matches("input.amt")) { await post("/api/plan/item", { id: Number(el.dataset.id), amount: Number(el.value) }); toast(T("Saved.")); await load(); }
    else if (el.dataset.toggle) { await post("/api/plan/item", { id: Number(el.dataset.toggle), active: el.checked }); await load(); }
    else if (el.id === "setRate") { await post("/api/plan/settings", { eur_chf: el.value }); toast(T("Saved.")); await load(); }
    else if (el.id === "roleMain" || el.id === "roleSpending") {
      await post("/api/plan/settings", { roles: { main: { label: $("#roleMain").value }, spending: { label: $("#roleSpending").value } } });
      toast(T("Saved.")); await load();
    }
  } catch (err) { toast(T("Saving failed: ") + err.message, 8000); }
});
document.addEventListener("click", async (e) => {
  const k = e.target.dataset?.add;
  if (k == null) return;
  const r = state.data.not_in_plan[Number(k)], monthly = r.interval === "monthly";
  await post("/api/plan/item", {
    kind: monthly ? "monthly" : "periodic", section: "Added", name: r.name, amount: r.amount, account: "spending",
    months: monthly ? "" : String(Number(r.last.slice(5, 7))), match: r.merchant.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
    sheet_value: "not in the sheet", note: "Added from the recurring payments found in your bank data. Check the account.", sort: 900,
  });
  toast(tr`“${r.name}” added`); await load();
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => state.data && renderAll());

addEventListener("new-data", () => load().catch(() => {}));
load().catch((e) => toast(T("Loading failed: ") + e.message, 10000));
