// Wealth page: net worth, where it sits, how available it is, how it developed, and every position with the
// date and source of its value. Click a part of the donut (or a legend row / KPI) to focus the page on one group.
const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (n, ccy = BASIS, d = 0) => n == null ? "—"
  : new Intl.NumberFormat(ZAHL, { style: "currency", currency: ccy, minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
const fmt2 = (n, ccy = BASIS) => fmt(n, ccy, 2);
const signed = (n) => `${n >= 0 ? "+" : "−"}${fmt(Math.abs(n))}`;
const pct = (n) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(1)}%`;
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(await grund(r));
  return r.json();
};
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const dateLong = (iso) => { const d = new Date(iso + "T12:00"); return `${d.getDate()}${TAG} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`; };
const ageDays = (iso) => Math.round((Date.now() - new Date(iso + "T12:00")) / 864e5);
const today = () => new Date().toISOString().slice(0, 10);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---- colours: one per group; tax reserve hatched (it is in the accounts, but owed to the tax office)
const GCOL = { bank: "--series-1", taxes: "--series-2", pension3a: "--series-3", pension2: "--series-11", securities: "--series-7", crypto: "--series-4",
               cash: "--series-9", deposit: "--series-10", loan: "--neg" };
const gcol = (k) => css(GCOL[k] || "--text-muted");
const isEarmarked = (k) => k === "taxes";
const hatch = (c) => `repeating-linear-gradient(135deg, ${c} 0 5px, color-mix(in srgb, ${c} 35%, transparent) 5px 9px)`;
const fillOf = (k) => (isEarmarked(k) ? hatch(gcol(k)) : gcol(k));
const rgba = (hex, a) => { const h = hex.replace("#", ""); const n = parseInt(h.length === 3 ? h.split("").map((x) => x + x).join("") : h, 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
function canvasHatch(color, a = 1) {
  const c = document.createElement("canvas"); c.width = c.height = 8;
  const x = c.getContext("2d");
  x.globalAlpha = 0.35 * a; x.fillStyle = color; x.fillRect(0, 0, 8, 8);
  x.globalAlpha = a; x.strokeStyle = color; x.lineWidth = 2.5;
  x.beginPath(); x.moveTo(-2, 10); x.lineTo(10, -2); x.moveTo(6, 10); x.lineTo(10, 6); x.moveTo(-2, 2); x.lineTo(2, -2); x.stroke();
  return x.createPattern(c, "repeat");
}
const EARMARK_TAG = html`<span class="tag earmark" title="Put aside for taxes: owed to the tax office, not free money">earmarked for taxes</span>`;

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
const bindTip = (el) => { el.addEventListener("mousemove", (e) => tip.show(el.dataset.tip, e)); el.addEventListener("mouseleave", () => tip.hide()); };

const S = { first: true, focus: null, range: 12, folded: new Set(), open: new Set() };
let D, histChart, donutChart;

// numbers count up once, on the first load
function countUp(root) {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const to = Number(el.dataset.count);
    if (reduced || !S.first) { el.textContent = fmt(to); return; }
    const t0 = performance.now(), dur = 900;
    const step = (t) => { const p = Math.min((t - t0) / dur, 1), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(to * e); if (p < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
}

async function load() {
  [D] = await Promise.all([api("/api/wealth"), eigeneTexte()]);
  $("#subtitle").textContent = tr`Everything you own and owe · ${new Date().toLocaleDateString(DATUM, { day: "numeric", month: "long", year: "numeric" })}`;
  renderAll();
  S.first = false;
}
function renderAll() { renderKpis(); renderDonut(); renderHistory(); renderAvail(); renderPositions(); renderFocusChip(); }

// ---- helpers over the data
const groupLabel = (k) => T(D.groups.find((g) => g.key === k)?.label || k);
const groupAmount = (k) => D.groups.find((g) => g.key === k)?.amount || 0;
function positionsOf(k) {
  if (k === "bank" || k === "taxes") return D.bank.filter((b) => b.group === k && b.counted).map((b) => ({ name: T(b.name), chf: b.chf }));
  return D.assets.filter((a) => a.kind === k && a.chf != null && a.counted).map((a) => ({ name: T(a.name), chf: a.chf }));
}
const listTable = (rows) => `<table class="tiptab">${rows.sort((a, b) => Math.abs(b.chf) - Math.abs(a.chf))
  .map((p) => `<tr><td>${esc(p.name)}</td><td>${fmt2(p.chf)}</td></tr>`).join("")}</table>`;
function setFocus(k) {
  S.focus = S.focus === k ? null : k;
  renderDonut(); renderHistory(); renderPositions(); renderFocusChip();
}
function renderFocusChip() {
  const c = $("#clearFocus");
  c.hidden = !S.focus;
  c.innerHTML = S.focus ? tr`Focus: ${esc(groupLabel(S.focus))}` : "";  // the ✕ comes from the shared .chip style
}
$("#clearFocus").addEventListener("click", () => setFocus(S.focus));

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
  const t = D.totals, h = D.history, first = h.length > 1 ? h[0] : null;
  const since = first ? t.net - first.net : null;
  const loans = D.assets.filter((a) => a.kind === "loan");
  const gains = D.assets.filter((a) => a.gain_chf != null), gain = gains.reduce((s, a) => s + a.gain_chf, 0);
  $("#kpis").innerHTML = html`
    <div class="kpi hero"><div class="lbl">Net worth</div><div class="val" data-count="${t.net}">${fmt(t.net)}</div>
      <div class="sub">${t.earmarked ? html`<b>${fmt(t.net_free)}</b> free – without ${fmt(t.earmarked)} tax reserve<br>` : ""}${since == null ? T("own minus owe")
        : tr`${signed(since)} since ${dateLong(first.date)}`}</div>${spark(h.map((p) => p.net))}</div>
    <div class="kpi click" data-focus="bank" title="Show the bank accounts"><div class="lbl">Liquid</div><div class="val" data-count="${t.liquid}">${fmt(t.liquid)}</div>
      <div class="sub">bank accounts &amp; cash${t.earmarked ? html`<br>+ ${fmt(t.earmarked)} earmarked for taxes` : ""}</div></div>
    <div class="kpi click" data-focus="securities" title="Show the securities"><div class="lbl">Invested</div><div class="val" data-count="${t.invested}">${fmt(t.invested)}</div>
      <div class="sub">securities &amp; crypto${gains.length ? html`<br><span class="perf ${gain >= 0 ? "up" : "down"}">${signed(gain)}</span> where the cost is known` : ""}</div></div>
    <div class="kpi click" data-focus="${groupAmount("pension2") > groupAmount("pension3a") ? "pension2" : "pension3a"}" title="Show the pension savings"><div class="lbl">Pension</div><div class="val" data-count="${t.pension}">${fmt(t.pension)}</div>
      <div class="sub">pension fund &amp; pillar 3a, locked until retirement</div></div>
    <div class="kpi neg click" data-focus="loan" title="Show the debts"><div class="lbl">Debts (your share)</div><div class="val" data-count="${t.debts}">${fmt(t.debts)}</div>
      <div class="sub">${loans.length === 1 ? T("1 loan") : tr`${loans.length} loans`}${loans.some((l) => l.share < 100) ? T(" · shared ones counted partly") : ""}</div></div>`;
  countUp($("#kpis"));
  document.querySelectorAll("#kpis [data-focus]").forEach((k) => k.addEventListener("click", () => setFocus(k.dataset.focus)));
}

// ------------------------------------------------------------------ donut
function centerHtml(k) {
  const gross = D.totals.gross || 1;
  if (!k) return html`<span>everything you own</span><b>${fmt(D.totals.gross)}</b><span>net ${fmt(D.totals.net)}</span>`;
  const a = groupAmount(k);
  return `<span>${esc(groupLabel(k))}</span><b>${k === "loan" ? "−" + fmt(-a) : fmt(a)}</b><span>${k === "loan" ? T("your share of debts") : (a / gross * 100).toFixed(1) + T("% of all")}</span>`;
}
function renderDonut() {
  const gs = D.groups.filter((g) => g.key !== "loan" && g.amount > 0), gross = D.totals.gross || 1;
  const colors = gs.map((g) => {
    const dim = S.focus && S.focus !== g.key;
    return isEarmarked(g.key) ? canvasHatch(gcol(g.key), dim ? 0.25 : 1) : rgba(gcol(g.key), dim ? 0.22 : 1);
  });
  donutChart?.destroy();
  donutChart = new Chart($("#donut"), {
    type: "doughnut",
    data: { labels: gs.map((g) => T(g.label)), datasets: [{ data: gs.map((g) => g.amount), backgroundColor: colors, borderColor: css("--surface-1"),
      borderWidth: 3, hoverOffset: 10, offset: gs.map((g) => (S.focus === g.key ? 12 : 0)) }] },
    options: {
      cutout: "70%", responsive: true, maintainAspectRatio: false, layout: { padding: 14 },
      animation: { animateRotate: S.first && !reduced, duration: S.first ? 900 : 250 },
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      onHover: (e, els) => {
        $("#donutCenter").innerHTML = centerHtml(els.length ? gs[els[0].index].key : S.focus);
        e.native.target.style.cursor = els.length ? "pointer" : "default";
        if (els.length) tip.show(`<b>${esc(T(gs[els[0].index].label))}</b> · ${(gs[els[0].index].amount / gross * 100).toFixed(1)}%${listTable(positionsOf(gs[els[0].index].key))}`, e.native);
        else tip.hide();
      },
      onClick: (_, els) => els.length && setFocus(gs[els[0].index].key),
    },
  });
  $("#donut").onmouseleave = () => { $("#donutCenter").innerHTML = centerHtml(S.focus); tip.hide(); };
  $("#donutCenter").innerHTML = centerHtml(S.focus);

  const debt = groupAmount("loan");
  $("#alloclist").innerHTML = gs.map((g) => `<li data-k="${g.key}" class="grp ${isEarmarked(g.key) ? "earm" : ""} ${S.focus === g.key ? "on" : ""} ${S.focus && S.focus !== g.key ? "dim" : ""}">
      <i style="background:${fillOf(g.key)}"></i><span>${esc(T(g.label))}</span><b>${fmt(g.amount)}</b><span class="p">${(g.amount / gross * 100).toFixed(0)}%</span>
      <em style="width:${g.amount / gross * 100}%;background:${fillOf(g.key)}"></em></li>`).join("")
    + html`<li class="sum"><i></i><span>Everything you own</span><b>${fmt(D.totals.gross)}</b><span class="p"></span></li>`
    + (debt ? html`<li data-k="loan" class="debt grp ${S.focus === "loan" ? "on" : ""}"><i style="background:${gcol("loan")}"></i><span>Debts (your share)</span><b>−${fmt(-debt)}</b><span class="p"></span></li>` : "")
    + html`<li class="net"><i></i><span>Net worth</span><b>${fmt(D.totals.net)}</b><span class="p"></span></li>`
    + (D.totals.earmarked ? html`<li class="debt earm"><i style="background:${fillOf("taxes")}"></i><span>of which tax reserve (owed)</span><b>−${fmt(D.totals.earmarked)}</b><span class="p"></span></li>
       <li class="free"><i></i><span>Free net worth</span><b>${fmt(D.totals.net_free)}</b><span class="p"></span></li>` : "");
  document.querySelectorAll("#alloclist li[data-k]").forEach((li) => {
    li.dataset.tip = `<b>${esc(groupLabel(li.dataset.k))}</b>${listTable(positionsOf(li.dataset.k))}`;
    bindTip(li);
    li.addEventListener("click", () => setFocus(li.dataset.k));
    li.addEventListener("mouseenter", () => ($("#donutCenter").innerHTML = centerHtml(li.dataset.k)));
    li.addEventListener("mouseleave", () => ($("#donutCenter").innerHTML = centerHtml(S.focus)));
  });
}

// ------------------------------------------------------------------ history
function renderHistory() {
  const all = D.history, h = S.range ? all.slice(-S.range) : all, keys = D.groups.map((g) => g.key);
  const label = (p) => { const d = new Date(p.date + "T12:00");
    return `${(p.estimated || []).length ? "≈ " : ""}${MONTHS[d.getMonth()]}${d.getMonth() === 0 || p === h[0] ? ` ${String(d.getFullYear()).slice(2)}` : ""}`; };
  const used = keys.filter((k) => h.some((p) => Math.abs(p[k]) > 0.5));
  const a0 = h[0], a1 = h.at(-1);
  const d = a1.net - a0.net, dFree = a1.net_free - a0.net_free;
  $("#histhead").innerHTML = h.length > 1 ? html`
    <div><span>Net worth</span><b>${fmt(a1.net)}</b><span class="perf ${d >= 0 ? "up" : "down"}">${signed(d)}${a0.net > 0.25 * Math.abs(a1.net) ? ` · ${pct(d / a0.net * 100)}` : ""}</span></div>
    ${D.totals.earmarked ? html`<div><span>Free net worth</span><b>${fmt(a1.net_free)}</b><span class="perf ${dFree >= 0 ? "up" : "down"}">${signed(dFree)}</span></div>` : ""}
    <div class="muted since">since ${dateLong(a0.date)}${h.some((p) => p.partial) ? tr` · until ${dateLong((h.find((p) => !p.partial) || a1).date)} only documented balances (incomplete)` : ""}</div>` : "";
  const dim = (k) => S.focus && S.focus !== k;
  histChart?.destroy();
  histChart = new Chart($("#history"), {
    data: {
      labels: h.map(label),
      datasets: [
        { type: "line", label: T("Net worth"), data: h.map((p) => p.net), borderColor: css("--text-primary"), backgroundColor: css("--text-primary"),
          borderWidth: 2.2, pointRadius: 0, pointHoverRadius: 5, tension: 0.3, order: 0, stack: "line-net" },
        ...(D.totals.earmarked ? [{ type: "line", label: T("Free net worth"), data: h.map((p) => p.net_free),
          borderColor: css("--text-secondary"), backgroundColor: css("--text-secondary"), borderDash: [5, 4], borderWidth: 1.5,
          pointRadius: 0, pointHoverRadius: 4, tension: 0.3, order: 0, stack: "line-free" }] : []),  // own stacks: lines are never added up
        ...used.map((k) => ({ type: "bar", label: groupLabel(k), data: h.map((p) => p[k]), stack: "s", borderRadius: 3, order: 1,
          backgroundColor: isEarmarked(k) ? canvasHatch(gcol(k), dim(k) ? 0.2 : 1) : rgba(gcol(k), dim(k) ? 0.15 : 0.92),
          hoverBackgroundColor: isEarmarked(k) ? canvasHatch(gcol(k)) : gcol(k) })),
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      animation: { duration: S.first && !reduced ? 700 : 250 },
      scales: { x: { stacked: true, grid: { display: false }, ticks: { color: css("--text-muted") } },
                y: { stacked: true, grid: { color: css("--grid") }, ticks: { color: css("--text-muted"), callback: (v) => fmt(v) } } },
      plugins: { legend: { position: "bottom", labels: { color: css("--text-secondary"), boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "rectRounded" } },
                 tooltip: { backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"),
                            footerColor: css("--text-muted"), borderColor: css("--border"), borderWidth: 1, padding: 10, boxPadding: 4,
                            callbacks: { title: (it) => dateLong(h[it[0].dataIndex].date), label: (c) => ` ${c.dataset.label}: ${fmt(c.raw)}`,
                                         footer: (it) => { const p = h[it[0].dataIndex], e = p.estimated || [];
                                           return [e.length ? tr`≈ estimated: ${e.map(T).join(", ")}` : "",
                                                   p.partial ? T("incomplete: no bank sync yet, only documented balances") : ""].filter(Boolean).join("\n"); } },
                            filter: (c) => Math.abs(c.raw) > 0.5 } },
    },
  });
}
document.querySelectorAll("#range button").forEach((b) => b.addEventListener("click", () => {
  S.range = Number(b.dataset.r);
  document.querySelectorAll("#range button").forEach((x) => x.classList.toggle("on", x === b));
  renderHistory();
}));

// ------------------------------------------------------------------ availability
function renderAvail() {
  const A = [
    { key: "today", label: T("Spend today"), sub: T("bank accounts & cash"), groups: ["bank", "cash"], color: css("--pos") },
    { key: "days", label: T("Sell within days"), sub: T("securities & crypto – prices move"), groups: ["securities", "crypto"], color: css("--series-7") },
    { key: "locked", label: T("Locked"), sub: T("pension fund and pillar 3a until retirement, rent deposit until you move out"), groups: ["pension3a", "pension2", "deposit"], color: css("--series-10") },
    { key: "owed", label: T("Not yours"), sub: T("tax reserve, owed to the tax office"), groups: ["taxes"], color: css("--series-2"), hatch: true },
  ].map((a) => ({ ...a, amount: a.groups.reduce((s, k) => s + groupAmount(k), 0) })).filter((a) => a.amount > 0);
  const gross = A.reduce((s, a) => s + a.amount, 0) || 1, debt = -groupAmount("loan");
  const tipOf = (a) => `<b>${esc(a.label)}</b> · ${fmt2(a.amount)} · ${(a.amount / gross * 100).toFixed(0)}%<br><span class="muted">${esc(a.sub)}</span>`
    + listTable(a.groups.flatMap(positionsOf));
  $("#availbar").innerHTML = A.map((a) => `<div style="flex:${a.amount};--c:${a.color}" class="${a.hatch ? "h" : ""}" data-tip="${esc(tipOf(a))}">
      <span>${esc(a.label)}</span><b>${fmt(a.amount)}</b></div>`).join("");
  $("#availlegend").innerHTML = A.map((a) => `<div><i style="background:${a.hatch ? hatch(a.color) : a.color}"></i><b>${(a.amount / gross * 100).toFixed(0)}%</b>
      ${esc(a.label)} <span class="muted">· ${esc(a.sub)}</span></div>`).join("")
    + (debt ? html`<div class="debtnote"><i style="background:${gcol("loan")}"></i>Against this: <b>${fmt(debt)}</b> debts (your share) → net <b>${fmt(D.totals.net)}</b>,
      of which free <b>${fmt(D.totals.net_free)}</b></div>` : "");
  document.querySelectorAll("#availbar [data-tip]").forEach(bindTip);
}

// ------------------------------------------------------------------ positions
function badge(a) {
  if (a.source === "synced") return html`<span class="fresh ok" title="synced">${dateLong(a.date)}</span>`;
  if (!a.date) return html`<span class="fresh none">no value yet</span>`;
  if (a.closed) return html`<span class="fresh none" title="last value 0 – closed or paid off">closed ${dateLong(a.date)}</span>`;
  const d = ageDays(a.date);
  return html`<span class="fresh ${a.stale ? "old" : "ok"}" title="${d} days old">${dateLong(a.date)}${a.stale ? tr` · ${d > 60 ? Math.round(d / 30) + T(" months") : d + T(" days")} old` : ""}</span>`;
}
const shareBar = (chf, k) => html`<span class="sbar" title="${(Math.abs(chf || 0) / (D.totals.gross || 1) * 100).toFixed(1)}% of everything you own">
  <em style="width:${Math.min(Math.abs(chf || 0) / (D.totals.gross || 1) * 100, 100)}%;background:${fillOf(k)}"></em></span>`;
const perfChip = (a) => a.gain_chf == null ? "" : html`<span class="perf ${a.gain_chf >= 0 ? "up" : "down"}" title="worth ${fmt2(a.chf)} vs. ${fmt2(a.invested_chf)} put in">${signed(a.gain_chf)} · ${pct(a.gain_pct)}</span>`;

function renderPositions() {
  const rows = [];
  D.groups.forEach((g) => {
    if (S.focus && S.focus !== g.key) return;
    const synced = g.key === "bank" || g.key === "taxes";
    const list = synced ? D.bank.filter((b) => b.group === g.key) : D.assets.filter((a) => a.kind === g.key);
    if (!list.length) return;
    const folded = S.folded.has(g.key);
    rows.push(`<tr class="grp ${isEarmarked(g.key) ? "earm" : ""} ${folded ? "folded" : ""}" data-g="${g.key}"><td colspan="6">
      <span class="caret">▾</span><i style="background:${fillOf(g.key)}"></i>${esc(T(g.label))} <span class="cnt">${list.length}</span>`
      + `${isEarmarked(g.key) ? html` <span class="muted grpnote">counts to net worth, but is owed to the tax office – not free money</span>` : ""}`
      + `<b>${g.key === "loan" ? "−" + fmt(-g.amount) : fmt(g.amount)}</b></td></tr>`);
    if (folded) return;
    list.forEach((a) => {
      if (synced) {
        rows.push(html`<tr class="prow ${isEarmarked(g.key) ? "earm" : ""} ${a.counted ? "" : "uncounted"}"><td class="nm">${countBox("account", a)}${esc(T(a.name))}${isEarmarked(g.key) ? EARMARK_TAG : ""}${a.counted ? shareBar(a.chf, g.key) : ""}</td>
          <td class="num">${fmt2(a.value, a.currency)}</td><td class="num">${a.counted ? fmt2(a.chf) : NOT_COUNTED}</td>
          <td>${badge({ ...a, source: "synced" })}</td><td class="src muted">synced</td><td></td></tr>`);
        return;
      }
      const isOpen = S.open.has(a.id), curs = [...new Set(a.holdings.map((h) => h.currency))];
      rows.push(`<tr class="prow click ${a.value == null ? "missing" : ""} ${isOpen ? "open" : ""} ${a.counted ? "" : "uncounted"}" data-id="${a.id}">
        <td class="nm">${countBox("asset", a)}${esc(T(a.name))} ${perfChip(a)}<small>${esc(T(a.institution || ""))}${a.share < 100 ? tr` · counted ${a.share}%` : ""}</small>${a.counted ? shareBar(a.chf, g.key) : ""}</td>
        <td class="num">${a.value == null ? "—" : fmt2(a.value, a.value_currency)}${curs.length > 1 ? html`<small>in ${curs.join(" + ")}</small>` : ""}</td>
        <td class="num">${!a.counted ? NOT_COUNTED : a.chf == null ? "—" : (a.kind === "loan" ? "−" : "") + fmt2(Math.abs(a.chf))}</td>
        <td>${badge(a)}</td>
        <td class="src muted" title="${esc(T(a.note || ""))}">${esc(T(a.source || a.note || ""))}</td>
        <td class="act"><span class="chev">▾</span></td></tr>`);
      if (isOpen) rows.push(detailRow(a, g.key));
    });
  });
  $("#positions").innerHTML = html`<thead><tr><th>Position</th><th class="num">Value</th><th class="num">Counted (${BASIS})</th><th>Value as of</th><th>Source</th><th></th></tr></thead><tbody>${rows.join("")}</tbody>`;
  $("#freshNote").innerHTML = D.stale.length || D.missing.length
    ? html`<span class="fresh old">${D.stale.length} need a fresh value</span>${D.missing.length ? html` <span class="fresh none">${D.missing.length} without value</span>` : ""}` : T("all values are recent");
  document.querySelectorAll("#positions tr.grp").forEach((r) => r.addEventListener("click", () => {
    S.folded.has(r.dataset.g) ? S.folded.delete(r.dataset.g) : S.folded.add(r.dataset.g); renderPositions();
  }));
  document.querySelectorAll("#positions tr.prow.click").forEach((r) => r.addEventListener("click", () => {
    const id = Number(r.dataset.id); S.open.has(id) ? S.open.delete(id) : S.open.add(id); renderPositions();
  }));
  document.querySelectorAll("#positions input.cnt").forEach((c) => {
    c.addEventListener("click", (e) => e.stopPropagation());
    c.addEventListener("change", () => setCounted(c.dataset.kind, c.dataset.id, c.checked));
  });
  document.querySelectorAll("form.valform").forEach((f) => f.addEventListener("submit", saveValue));
  document.querySelectorAll("form.invform").forEach((f) => f.addEventListener("submit", saveInvested));
}
// Checkbox «counts to net worth»: off = the position stays listed, but no total, chart or history includes it
const NOT_COUNTED = html`<span class="muted" title="left out of net worth – tick the box to count it">not counted</span>`;
const countBox = (kind, a) => html`<input type="checkbox" class="cnt" data-kind="${kind}" data-id="${esc(a.id)}" ${a.counted ? "checked" : ""}
  title="${a.counted ? T("Counts to net worth – untick to leave it out") : T("Left out of net worth – tick to count it")}" aria-label="Count ${esc(T(a.name))} in net worth">`;
async function setCounted(kind, id, on) {
  try {
    await (kind === "account" ? post("/api/wealth/account", { account_id: id, counted: on })
                              : post("/api/wealth/asset", { id: Number(id), counted: on }));
    toast(on ? T("Counted in net worth again.") : T("Left out of net worth.")); await load();
  } catch (err) { toast(T("Could not save: ") + err.message, 6000); }
}
function detailRow(a, k) {
  const conv = (v, cur) => v * (D.fx[cur] ?? 1);
  const total = a.holdings.reduce((s, h) => s + conv(h.value, h.currency), 0) || 1;
  const hold = a.holdings.length ? html`<div class="hold"><div class="muted">Positions as of ${dateLong(a.holdings_date)}</div>
      <table><tr><th>Name</th><th>ISIN / symbol</th><th class="num">Qty</th><th class="num">Value</th><th class="num">Share</th></tr>${a.holdings.map((h) => {
        const p = conv(h.value, h.currency) / total * 100;
        return `<tr><td><i class="hdot" style="background:${fillOf(k)}"></i>${esc(h.name)}</td><td class="muted">${esc(h.isin || "")}</td>
          <td class="num">${h.quantity == null ? "" : Number(h.quantity).toLocaleString(ZAHL, { maximumFractionDigits: 6 })}</td>
          <td class="num">${fmt2(h.value, h.currency)}</td>
          <td class="num share"><span class="hbar"><em style="width:${p}%;background:${fillOf(k)}"></em></span>${p.toFixed(1)}%</td></tr>`; }).join("")}</table></div>` : "";
  const isEst = (v) => (v.source || "").toLowerCase().startsWith("estimate");
  const hist = a.history.length > 1 ? html`<div class="vhist muted">Earlier: ${a.history.slice(0, -1).reverse().slice(0, 6)
      .map((v) => `${dateLong(v.date)} ${isEst(v) ? "≈ " : ""}${fmt2(v.value, v.currency)}`).join(" · ")}`
      + `${a.history.some(isEst) ? html` <span title="estimated: purchases at cost, no market price">(≈ = estimate at cost)</span>` : ""}</div>` : "";
  const perf = a.gain_chf == null ? "" : html`<div class="perfbox"><div><span>Put in</span><b>${fmt2(a.invested_chf)}</b></div>
      <div><span>Worth now</span><b>${fmt2(a.chf)}</b></div><div><span>Gain / loss</span><b class="perf ${a.gain_chf >= 0 ? "up" : "down"}">${signed(a.gain_chf)} · ${pct(a.gain_pct)}</b></div></div>`;
  return html`<tr class="detail"><td colspan="6">
    ${a.note ? `<p class="note">${esc(T(a.note))}</p>` : ""}${perf}
    <form class="valform" data-id="${a.id}">
      <label>Value as of <input type="date" name="date" value="${today()}" required /></label>
      <label>Value <span class="inwrap"><select name="currency">${[...new Set([BASIS, "CHF", "EUR", "USD", "GBP"])].map((c) => `<option ${c === (a.value_currency || a.currency) ? "selected" : ""}>${c}</option>`).join("")}</select>
        <input type="number" step="0.01" name="value" required placeholder="${a.value ?? ""}" /></span></label>
      <label class="grow">Source <input name="source" placeholder="e.g. statement 30 Nov 2026" /></label>
      <button class="btn primary" type="submit">Save value</button>
    </form>
    ${["securities", "crypto", "pension3a"].includes(a.kind) ? html`<form class="invform" data-id="${a.id}">
      <label title="What you paid in so far (cost basis) – shows gain / loss">Put in so far (${BASIS}) <input type="number" step="0.01" name="invested" value="${a.invested_chf ?? ""}" placeholder="optional" /></label>
      <button class="btn ghost sm" type="submit">Save</button></form>` : ""}
    ${hist}${hold}</td></tr>`;
}
async function saveValue(e) {
  e.preventDefault();
  const f = e.target, fd = new FormData(f);
  try {
    await post("/api/wealth/value", { asset_id: Number(f.dataset.id), date: fd.get("date"), value: Number(fd.get("value")),
                                      currency: fd.get("currency"), source: fd.get("source") || "entered by you" });
    S.open.delete(Number(f.dataset.id));
    toast(T("Value saved.")); await load();
  } catch (err) { toast(T("Could not save: ") + err.message, 6000); }
}
async function saveInvested(e) {
  e.preventDefault();
  const f = e.target, v = new FormData(f).get("invested");
  try {
    await post("/api/wealth/asset", { id: Number(f.dataset.id), invested: v === "" ? null : Number(v), invested_currency: BASIS });
    toast(T("Saved.")); await load();
  } catch (err) { toast(T("Could not save: ") + err.message, 6000); }
}

$("#addForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    const { id } = await post("/api/wealth/asset", { kind: fd.get("kind"), name: fd.get("name"), institution: fd.get("institution") || null,
      currency: fd.get("currency"), share: Number(fd.get("share") || 100), sort: 90,
      ...(fd.get("invested") ? { invested: Number(fd.get("invested")), invested_currency: fd.get("currency") } : {}) });
    e.target.reset(); S.open.add(id); toast(T("Added – enter its first value below.")); await load();
  } catch (err) { toast(T("Could not add: ") + err.message, 6000); }
});

addEventListener("new-data", () => load().catch(() => {}));
load().catch((e) => toast(T("Could not load: ") + e.message, 8000));
