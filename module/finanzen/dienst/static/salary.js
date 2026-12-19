// Salary page: how pay developed since the first job – per year, per month, per employer. The data lives in the app
// (payslips, salary certificates, the old workbook); amounts are shown in CHF or EUR (yearly average rates).
// ≈ = reconstructed month, hatched / dashed = planned.
const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (n, ccy = S.ccy, d = 0) => n == null ? "—"
  : new Intl.NumberFormat(ZAHL, { style: "currency", currency: ccy, minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
const pct = (n, d = 1) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(d)}%`;
const monthLong = (ym) => `${MONTHS[Number(ym.slice(5)) - 1]} ${ym.slice(0, 4)}`;
const monthsBetween = (a, b) => (Number(b.slice(0, 4)) - Number(a.slice(0, 4))) * 12 + Number(b.slice(5)) - Number(a.slice(5));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const rgba = (hex, a) => { const h = hex.replace("#", ""); const n = parseInt(h.length === 3 ? h.split("").map((x) => x + x).join("") : h, 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
function canvasHatch(color) {
  const c = document.createElement("canvas"); c.width = c.height = 8;
  const x = c.getContext("2d");
  x.globalAlpha = 0.3; x.fillStyle = color; x.fillRect(0, 0, 8, 8);
  x.globalAlpha = 1; x.strokeStyle = color; x.lineWidth = 2.2;
  x.beginPath(); x.moveTo(-2, 10); x.lineTo(10, -2); x.moveTo(6, 10); x.lineTo(10, 6); x.moveTo(-2, 2); x.lineTo(2, -2); x.stroke();
  return x.createPattern(c, "repeat");
}
// colour = what kind of money it is (validated: blue / amber / violet, light and dark)
const COL = { salary: "--series-1", extra: "--series-4", grant: "--series-7" };
const col = (k) => css(COL[k]);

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
const tooltipStyle = () => ({ backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"),
  footerColor: css("--text-muted"), borderColor: css("--border"), borderWidth: 1, padding: 10, boxPadding: 4 });

const S = { first: true, yview: "gross", mrange: 0, base: null, ccy: localStorage.getItem("salary.ccy") || (BASIS === "EUR" ? "EUR" : "CHF"), erange: 24, edit: null };
let D, yearChart, monthChart;

async function load() {
  [D] = await Promise.all([fetch(`/api/salary?ccy=${S.ccy}`).then((r) => r.json()), eigeneTexte()]);
  document.querySelectorAll("#ccy button").forEach((x) => x.classList.toggle("on", x.dataset.c === S.ccy));
  const has = D.months.length > 0;
  $("#empty").hidden = has;
  document.querySelectorAll("main.fm > [data-pane]").forEach((p) => (p.hidden = !has));
  document.querySelector('[data-pane="entries"]').hidden = false;  // the form stays usable on an empty page
  if (!has) { $("#subtitle").textContent = T("No salary data yet"); renderEntries(); return; }
  const k = D.kpis;
  const planned = D.months.filter((m) => m.projected).length;
  $("#subtitle").textContent = tr`Since ${monthLong(k.start)} · last payslip ${monthLong(k.actual_until)}`
    + `${planned ? tr` · ${planned} months forecast until ${monthLong(D.months.at(-1).month)}` : ""}`
    + tr`${k.estimated_months ? tr` · ${k.estimated_months} months reconstructed (≈)` : ""} · shown in ${D.currency}`;
  S.base ??= defaultBase();
  renderAll();
  S.first = false;
}
function renderAll() { renderKpis(); renderYears(); renderMonths(); renderCareer(); renderTable(); renderEntries(); }

// ---- derived data
const jobs = () => D.phases.filter((p) => p.kind === "main" && !p.grant && p.first_gross);
// default "career start": the job with the biggest step up in typical monthly pay against the job before it
function defaultBase() {
  const j = jobs();
  let best = j[0]?.name ? j[0] : null, step = 0;
  j.forEach((p, i) => { if (i && j[i - 1].last_gross && p.first_gross / j[i - 1].last_gross > step) { step = p.first_gross / j[i - 1].last_gross; best = p; } });
  return best ? `${best.name}|${best.start}` : null;
}
const baseJob = () => jobs().find((p) => `${p.name}|${p.start}` === S.base);
function yearSplit(y) {  // actual vs planned money of one year, by kind
  const r = { salary: 0, extra: 0, grant: 0, net: 0, psalary: 0, pextra: 0, pnet: 0 };
  D.months.filter((m) => m.month.startsWith(String(y))).forEach((m) => {
    const p = m.projected ? "p" : "";
    if (m.grant) r.grant += m.main_gross; else r[p + "salary"] += m.main_gross;
    r[p + "extra"] += m.extra_gross;
    r[p + "net"] += m.net;
  });
  return r;
}
const actualYears = () => D.years.filter((y) => y.months === 12);  // incl. years completed by forecast months
const fc = (y) => (y?.projected_months ? tr` · incl. ${y.projected_months} mo. forecast` : "");

// ------------------------------------------------------------------ KPIs
function spark(values) {
  if (values.length < 2) return "";
  const W = 120, H = 34, min = Math.min(...values), max = Math.max(...values), r = max - min || 1;
  const pts = values.map((v, i) => [i / (values.length - 1) * W, H - 3 - (v - min) / r * (H - 6)]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
    <path d="${d} L${W},${H} L0,${H} Z" class="a"></path><path d="${d}" class="l"></path>
    <circle cx="${pts.at(-1)[0]}" cy="${pts.at(-1)[1]}" r="2.6"></circle></svg>`;
}
function renderKpis() {
  const k = D.kpis, full = actualYears(), best = full.reduce((a, y) => (!a || y.gross > a.gross ? y : a), null);
  const b = baseJob();
  let growth = html`<div class="val">—</div><div class="sub">click a job under “Career steps”</div>`;
  if (b && k.regular_gross) {
    const yrs = monthsBetween(b.start, k.actual_until) / 12, f = k.regular_gross / b.first_gross;
    growth = html`<div class="val">×${f.toFixed(1)}</div><div class="sub"><span class="perf up">${pct((Math.pow(f, 1 / Math.max(yrs, 1 / 12)) - 1) * 100)} a year</span>
      since ${esc(b.name)}, ${monthLong(b.start)}<br>${fmt(b.first_gross)} → ${fmt(k.regular_gross)} a month</div>`;
  }
  const ly = k.latest_year;
  $("#kpis").innerHTML = html`
    <div class="kpi hero"><div class="lbl">Monthly gross today</div><div class="val">${fmt(k.regular_gross)}</div>
      <div class="sub"><b>${fmt(k.regular_net)}</b> net · ${esc(k.current_employer || "")}<br>typical month up to ${monthLong(k.actual_until)}</div>
      ${spark(full.map((y) => y.gross))}</div>
    <div class="kpi" title="Typical monthly gross now vs. at the start of the chosen job">${html`<div class="lbl">Growth</div>`}${growth}</div>
    <div class="kpi"><div class="lbl">Best full year</div><div class="val">${best ? fmt(best.gross) : "—"}</div>
      <div class="sub">${best ? html`${best.year} · <b>${fmt(best.net)}</b> net${fc(best)}` : ""}</div></div>
    <div class="kpi"><div class="lbl">Earned so far</div><div class="val">${fmt(k.lifetime_gross)}</div>
      <div class="sub"><b>${fmt(k.lifetime_net)}</b> net · since ${monthLong(k.start)}</div></div>
    <div class="kpi" title="Net as a share of gross in the last full year"><div class="lbl">Kept of gross</div>
      <div class="val">${ly && ly.gross ? (ly.net / ly.gross * 100).toFixed(0) + "%" : "—"}</div>
      <div class="sub">${ly ? tr`in ${ly.year}${ly.chf ? T(" (paid in CHF)") : ""}${fc(ly)}` : ""}</div></div>`;
}

// ------------------------------------------------------------------ per year
function renderYears() {
  const ys = D.years, sp = ys.map((y) => yearSplit(y.year)), net = S.yview === "net";
  const anyGrant = sp.some((s) => s.grant), anyExtra = sp.some((s) => s.extra + s.pextra);
  const bar = (label, data, color, hatch) => ({ type: "bar", label, data, stack: "s", order: 1, borderRadius: 4, borderSkipped: "start",
    borderColor: css("--surface-1"), borderWidth: { top: 2 }, backgroundColor: hatch ? canvasHatch(color) : rgba(color, 0.92), hoverBackgroundColor: hatch ? canvasHatch(color) : color });
  const sets = net ? [
    bar(T("Net"), sp.map((s) => s.net), col("salary")),
    bar(T("Net, planned"), sp.map((s) => s.pnet), col("salary"), true),
  ] : [
    ...(anyGrant ? [bar(T("Student grant (BAföG)"), sp.map((s) => s.grant), col("grant"))] : []),
    bar(T("Salary"), sp.map((s) => s.salary), col("salary")),
    ...(anyExtra ? [bar(T("Extras (bonus, side jobs, refunds)"), sp.map((s) => s.extra), col("extra"))] : []),
    bar(T("Planned"), sp.map((s) => s.psalary + s.pextra), col("salary"), true),
    { type: "line", label: T("Net"), data: sp.map((s) => s.net + s.pnet), borderColor: css("--text-primary"), backgroundColor: css("--text-primary"),
      borderWidth: 2, pointRadius: 3, pointHoverRadius: 6, pointBorderColor: css("--surface-1"), pointBorderWidth: 2, cubicInterpolationMode: "monotone", order: 0, stack: "net",
      segment: { borderDash: (c) => (ys[c.p1DataIndex].projected_months ? [5, 4] : undefined) } },
  ];
  yearChart?.destroy();
  yearChart = new Chart($("#yearChart"), {
    data: { labels: ys.map((y) => (y.projected_months ? `${y.year}*` : String(y.year))), datasets: sets.filter((d) => d.data.some((v) => v > 0.5)) },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      animation: { duration: S.first && !reduced ? 700 : 250 },
      scales: { x: { stacked: true, grid: { display: false }, ticks: { color: css("--text-muted") } },
                y: { stacked: true, beginAtZero: true, grid: { color: css("--grid") }, border: { display: false },
                     ticks: { color: css("--text-muted"), callback: (v) => fmt(v) } } },
      plugins: {
        legend: { position: "bottom", labels: { color: css("--text-secondary"), boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "rectRounded" } },
        tooltip: { ...tooltipStyle(), filter: (c) => Math.abs(c.raw) > 0.5,
          callbacks: {
            title: (it) => { const y = ys[it[0].dataIndex]; return `${y.year}${y.projected_months ? tr` · ${y.projected_months} of ${y.months} months planned` : y.months < 12 ? tr` · ${y.months} months` : ""}${y.estimated_months ? tr` · ≈ ${y.estimated_months} reconstructed` : ""}`; },
            label: (c) => ` ${c.dataset.label}: ${fmt(c.raw)}`,
            footer: (it) => { const i = it[0].dataIndex, y = ys[i], prev = ys[i - 1];
              const lines = [tr`Gross ${fmt(y.gross)} · net ${fmt(y.net)} (${y.gross ? (y.net / y.gross * 100).toFixed(0) : 0}% kept)`];
              if (prev?.gross) lines.push(tr`${pct((y.gross / prev.gross - 1) * 100)} gross vs. ${prev.year}`);
              const who = [...new Set(D.months.filter((m) => m.month.startsWith(String(y.year)) && m.source).map((m) => m.source))];
              if (who.length) lines.push(who.join(" → "));
              return lines; } } } },
    },
  });
}
document.querySelectorAll("#yview button").forEach((b) => b.addEventListener("click", () => {
  S.yview = b.dataset.v;
  document.querySelectorAll("#yview button").forEach((x) => x.classList.toggle("on", x === b));
  renderYears();
}));

// ------------------------------------------------------------------ per month
const employerLines = {  // vertical rule + name where a new main employer starts
  id: "employerLines",
  afterDatasetsDraw(chart, _, opts) {
    const { ctx, chartArea: a, scales: { x } } = chart;
    ctx.save();
    ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif";
    let row = 0, lastX = -1e9;
    opts.marks.forEach((m) => {
      const px = x.getPixelForValue(m.index);
      if (px < a.left - 1 || px > a.right) return;
      ctx.strokeStyle = css("--border"); ctx.lineWidth = 1; ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(px, a.top); ctx.lineTo(px, a.bottom); ctx.stroke();
      row = px - lastX < 90 ? (row + 1) % 3 : 0;  // close-together starts step down instead of overlapping
      lastX = px;
      ctx.fillStyle = css("--text-secondary");
      ctx.fillText(m.name, Math.min(px + 4, a.right - ctx.measureText(m.name).width - 2), a.top + 11 + row * 13);
    });
    ctx.restore();
  },
};
function renderMonths() {
  const all = D.months, ms = S.mrange ? all.slice(-S.mrange) : all;
  const marks = [];
  ms.forEach((m, i) => { if (m.source && !m.grant && (i === 0 || m.source !== ms[i - 1].source)) marks.push({ index: i, name: m.source }); });
  const dash = (c) => (ms[c.p1DataIndex].projected ? [5, 4] : undefined);
  const line = (label, data, color, width) => ({ label, data, borderColor: color, backgroundColor: color, borderWidth: width, stepped: "before",
    pointRadius: 0, pointHoverRadius: 5, pointHoverBorderColor: css("--surface-1"), pointHoverBorderWidth: 2, segment: { borderDash: dash } });
  monthChart?.destroy();
  monthChart = new Chart($("#monthChart"), {
    type: "line",
    data: { labels: ms.map((m) => m.month), datasets: [line(T("Gross"), ms.map((m) => m.gross), col("salary"), 2), line(T("Net"), ms.map((m) => m.net), css("--text-primary"), 1.6)] },
    plugins: [employerLines],
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      animation: { duration: S.first && !reduced ? 700 : 250 }, layout: { padding: { top: 34 } },
      scales: { x: { grid: { display: false }, ticks: { color: css("--text-muted"), autoSkip: false, maxRotation: 0,
                       callback: (_, i) => { const m = ms[i].month, every = ms.length > 100 ? 2 : 1;
                         return m.endsWith("-01") && Number(m.slice(0, 4)) % every === 0 ? m.slice(0, 4) : null; } } },
                y: { beginAtZero: true, grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--text-muted"), callback: (v) => fmt(v) } } },
      plugins: {
        employerLines: { marks },
        legend: { position: "bottom", labels: { color: css("--text-secondary"), boxWidth: 18, boxHeight: 2 } },
        tooltip: { ...tooltipStyle(), callbacks: {
          title: (it) => { const m = ms[it[0].dataIndex]; return `${m.estimated ? "≈ " : ""}${monthLong(m.month)}${m.projected ? T(" · planned") : m.estimated ? T(" · reconstructed") : ""}`; },
          label: (c) => ` ${c.dataset.label}: ${fmt(c.raw)}`,
          footer: (it) => { const m = ms[it[0].dataIndex], l = [];
            if (m.source) l.push(`${m.grant ? T("Grant") : T("Paid by")}: ${m.raw_source || m.source}`);
            if (m.paid_in && m.paid_in !== D.currency && m.orig_gross) l.push(tr`Paid in ${m.paid_in}: ${fmt(m.orig_gross, m.paid_in)} gross`);
            m.extras.forEach((e) => l.push(`+ ${T(e.source)}: ${e.gross ? fmt(e.gross) + T(" gross") : fmt(e.net) + T(" net")}`));
            m.origins.map(T).forEach((o) => l.push(tr`Source: ${o.length > 70 ? "…" + o.slice(-68) : o}`));
            return l; } } } },
    },
  });
}
document.querySelectorAll("#mrange button").forEach((b) => b.addEventListener("click", () => {
  S.mrange = Number(b.dataset.r);
  document.querySelectorAll("#mrange button").forEach((x) => x.classList.toggle("on", x === b));
  renderMonths();
}));

// ------------------------------------------------------------------ career
function renderCareer() {
  const ps = D.phases, t0 = D.months[0].month, total = monthsBetween(t0, D.months.at(-1).month) + 1;
  const pos = (ym) => monthsBetween(t0, ym) / total * 100;
  const main = jobs();
  const rows = ps.map((p) => {
    const kind = p.grant ? "grant" : p.kind === "main" ? "salary" : "extra";
    const i = main.indexOf(p), prev = i > 0 ? main[i - 1] : null;
    const ratio = prev?.last_gross && p.first_gross ? p.first_gross / prev.last_gross - 1 : null;
    const step = ratio == null ? "" : `<span class="perf ${ratio >= 0 ? "up" : "down"}">${pct(ratio * 100, 0)}</span>`;
    const yrs = p.months / 12;
    const len = p.months === 12 ? T("1 year") : p.months > 12 ? tr`${yrs.toFixed(p.months % 12 ? 1 : 0)} years` : tr`${p.months} months`;
    const clickable = i >= 0;
    const key = `${p.name}|${p.start}`;
    const pay = p.first_gross == null ? "" : p.first_gross === p.last_gross || !p.last_gross ? fmt(p.first_gross) : `${fmt(p.first_gross)} → ${fmt(p.last_gross)}`;
    return `<div class="crow ${kind !== "salary" ? "side" : ""} ${S.base === key ? "base" : ""}" ${clickable ? `data-key="${esc(key)}" tabindex="0"` : ""}
        title="${clickable ? T("Measure growth from here") : kind === "grant" ? T("Student grant – not a salary") : T("Side job")}">
      <div class="nm"><b>${esc(p.name)}${p.chf ? ` <span class="tag flag">CH</span>` : ""}</b>
        <small>${monthLong(p.start)} – ${monthLong(p.end)}${p.projected ? T(" (planned)") : ""} · ${len}${kind === "grant" ? T(" · grant") : kind === "extra" ? T(" · side job") : ""}</small></div>
      <div class="track"><em class="${p.projected ? "proj" : ""}" style="--c:${col(kind)};left:${pos(p.start)}%;width:${(p.months / total) * 100}%"></em></div>
      <div class="pay">${pay}<small>${step ? tr`${step} vs. the job before · ` : ""}${pay ? T("a month, gross") : ""}</small></div></div>`;
  });
  const y0 = Number(t0.slice(0, 4)), y1 = Number(D.months.at(-1).month.slice(0, 4));
  const ticks = [];
  for (let y = y0 + 1; y <= y1; y += y1 - y0 > 10 ? 2 : 1) ticks.push(`<span style="left:${pos(`${y}-01`)}%">${y}</span>`);
  $("#career").innerHTML = rows.join("") + `<div class="axis"><span></span><div class="ticks">${ticks.join("")}</div><span></span></div>`;
  document.querySelectorAll("#career .crow[data-key]").forEach((r) => {
    const pick = () => { S.base = r.dataset.key; renderKpis(); renderCareer(); };
    r.addEventListener("click", pick);
    r.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pick()));
  });
}

// ------------------------------------------------------------------ table
function renderTable() {
  const ys = D.years, max = Math.max(...ys.map((y) => y.gross), 1);
  $("#ytab").innerHTML = html`<thead><tr><th>Year</th><th>Paid by</th><th class="num">Gross</th><th class="num">Net</th><th class="num">Kept</th>
      <th class="num">vs. year before</th></tr></thead><tbody>` + ys.slice().reverse().map((y) => {
    const prev = ys.find((p) => p.year === y.year - 1);
    const who = [...new Set(D.months.filter((m) => m.month.startsWith(String(y.year)) && m.source).map((m) => m.source))].join(" → ");
    return `<tr class="${y.projected_months ? "proj" : ""}"><td><b>${y.year}</b>${y.projected_months ? ` <span class="tag">${y.projected_months === y.months ? T("planned") : tr`${y.projected_months} mo. planned`}</span>` : y.months < 12 ? html` <span class="tag">${y.months} mo.</span>` : ""}${y.estimated_months ? html` <span class="tag est" title="Months without payslip, reconstructed from the salary certificate">≈ ${y.estimated_months} mo.</span>` : ""}</td>
      <td class="who">${esc(who)}</td>
      <td class="num"><span class="bar" style="width:${(y.gross / max) * 120}px"></span>${fmt(y.gross)}</td>
      <td class="num">${fmt(y.net)}</td><td class="num">${y.gross ? (y.net / y.gross * 100).toFixed(0) + "%" : "—"}</td>
      <td class="num">${prev?.gross ? `<span class="perf ${y.gross >= prev.gross ? "up" : "down"}">${pct((y.gross / prev.gross - 1) * 100, 0)}</span>` : ""}</td></tr>`;
  }).join("") + "</tbody>";
  const conv = Object.entries(D.rates || {});
  $("#ytabNote").textContent = tr`Shown in ${D.currency}. Gross includes allowances paid with the salary (e.g. representation fees).`
    + (conv.length ? tr` Converted with yearly average rates (CHF per EUR): ${conv.map(([y, r]) => `${y} ${r.toFixed(3)}`).join(", ")}.` : "");
}

// ------------------------------------------------------------------ payments & sources (view and edit)
function renderEntries() {
  const ms = (D.months || []).slice().reverse(), list = S.erange ? ms.slice(0, S.erange) : ms;
  const rows = list.flatMap((m) => m.entries.map((e, i) => `<tr class="${i ? "" : "mstart"} ${e.status !== "actual" ? "est" : ""}" data-id="${e.id}">
      <td>${i ? "" : `<b>${monthLong(m.month)}</b>`}</td>
      <td>${esc(e.payer)}</td><td>${esc(T(e.label))}${e.status === "estimated" ? html` <span class="tag est">≈ estimated</span>` : e.status === "planned" ? html` <span class="tag">planned</span>` : ""}</td>
      <td class="num">${e.gross == null ? "—" : fmt(e.gross, e.currency, 2)}</td><td class="num">${e.net == null ? "—" : fmt(e.net, e.currency, 2)}</td>
      <td class="src" title="${esc([e.origin, e.note].filter(Boolean).map(T).join(" · "))}">${esc(T(e.origin || ""))}${e.note ? ` · ${esc(T(e.note))}` : ""}</td></tr>`));
  $("#etab").innerHTML = html`<thead><tr><th>Month</th><th>Paid by</th><th>What</th><th class="num">Gross</th><th class="num">Net</th><th>Source</th></tr></thead>
    <tbody>${rows.join("")}</tbody>`;
  $("#payers").innerHTML = [...new Set((D.months || []).flatMap((m) => m.entries.map((e) => e.payer)))].reverse()
    .map((p) => `<option value="${esc(p)}">`).join("");
  document.querySelectorAll("#etab tr[data-id]").forEach((tr) => tr.addEventListener("click", () => editEntry(Number(tr.dataset.id))));
}
// The server knows these kinds of pay by their English names; the form shows and accepts the translated ones
const LABELS = ["Salary", "Side job", "Extra", "Performance bonus", "Referral bonus"];
function editEntry(id) {
  const e = D.months.flatMap((m) => m.entries).find((x) => x.id === id);
  if (!e) return;
  const f = $("#entryForm");
  ["month", "kind", "payer", "label", "currency", "gross", "net", "status", "note"].forEach((k) => (f.elements[k].value = e[k] ?? ""));
  f.elements.label.value = T(e.label);
  S.edit = e;
  $("#entryTitle").textContent = tr`Correct ${monthLong(e.month)} · ${e.payer} · ${T(e.label)}`;
  $("#entryDelete").hidden = false;
  $("#entryDelete").textContent = T("Delete");
  $("#entryBox").open = true;
  $("#entryBox").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
}
function resetEntryForm() {
  $("#entryForm").reset();
  S.edit = null;
  $("#entryTitle").textContent = T("Add or correct a payment");
  $("#entryDelete").hidden = true;
}
$("#entryForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const body = Object.fromEntries(new FormData(ev.target));
  body.label = LABELS.find((l) => T(l) === body.label.trim()) ?? body.label;
  if (S.edit && (S.edit.month !== body.month || S.edit.kind !== body.kind || S.edit.payer !== body.payer || S.edit.label !== (body.label || S.edit.label)))
    await fetch(`/api/salary/entry/${S.edit.id}`, { method: "DELETE" });  // key fields changed: move, don't duplicate
  if (S.edit && body.status === S.edit.status) body.origin = S.edit.origin;
  const r = await fetch("/api/salary/entry", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { toast(T(j.detail) || T("Could not save"), 6000); return; }
  toast(tr`Saved ${monthLong(body.month)}`);
  resetEntryForm(); $("#entryBox").open = false;
  await load();
});
$("#entryDelete").addEventListener("click", async (ev) => {
  const b = ev.currentTarget;
  if (b.textContent !== T("Really delete?")) { b.textContent = T("Really delete?"); return; }  // second click confirms
  await fetch(`/api/salary/entry/${S.edit.id}`, { method: "DELETE" });
  toast(tr`Deleted ${monthLong(S.edit.month)} · ${T(S.edit.label)}`);
  resetEntryForm(); $("#entryBox").open = false;
  await load();
});
document.querySelectorAll("#erange button").forEach((b) => b.addEventListener("click", () => {
  S.erange = Number(b.dataset.r);
  document.querySelectorAll("#erange button").forEach((x) => x.classList.toggle("on", x === b));
  renderEntries();
}));
document.querySelectorAll("#ccy button").forEach((b) => b.addEventListener("click", async () => {
  S.ccy = b.dataset.c; localStorage.setItem("salary.ccy", S.ccy);
  await load();
}));

// ------------------------------------------------------------------ payslip upload
$("#payslipFile").addEventListener("change", async (e) => {
  const files = [...e.target.files]; if (!files.length) return;
  const fd = new FormData(); files.forEach((f) => fd.append("files", f));
  const r = await fetch("/api/salary/payslips", { method: "POST", body: fd });
  const j = await r.json().catch(() => ({ files: [] }));
  e.target.value = "";
  const ok = j.files.filter((x) => !x.error), bad = j.files.filter((x) => x.error);
  toast([ok.length ? tr`Stored ${ok.map((x) => `${monthLong(x.month)} (${x.payer})`).join(", ")}` : "",
         bad.length ? tr`Not read: ${bad.map((x) => `${x.file} – ${T(x.error)}`).join("; ")}` : ""].filter(Boolean).join(" · ") || T("Nothing read"), 8000);
  await load();
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => D?.months.length && renderAll());
addEventListener("new-data", () => load().catch(() => {}));
load().catch((e) => toast(tr`Could not load: ${e.message}`, 6000));
