const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(await grund(r));
  return r.json();
};
const state = { currency: BASIS, range: "all", data: null, detail: null };
const fmt = (n, digits = 0) => n == null ? "—"
  : new Intl.NumberFormat(ZAHL, { style: "currency", currency: state.currency, maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n);
let catChart, monthChart;

function toast(msg, ms = 4000) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}

// Which accounts count: the same switches as on the accounts page (stored as the switched-OFF ids), chosen right here.
const OFF_KEY = "accountsOff";
const loadOff = () => { try { return new Set(JSON.parse(localStorage.getItem(OFF_KEY) || "[]")); } catch { return new Set(); } };
async function accountParam() {
  const accounts = state.accounts ??= await api("/api/accounts");
  const off = loadOff();
  const visible = accounts.filter((a) => a.balance == null || Number(a.balance) !== 0);
  const on = visible.filter((a) => !off.has(a.id));
  const ccys = [...new Set(accounts.map((a) => a.currency).filter(Boolean))];
  $("#fCurrency").innerHTML = ccys.map((c) => `<option ${c === state.currency ? "selected" : ""}>${c}</option>`).join("");
  $("#fCurrency").hidden = ccys.length < 2;
  const money = (a) => a.balance == null ? "" : new Intl.NumberFormat(ZAHL, { style: "currency", currency: a.currency || BASIS }).format(a.balance);
  $("#acctList").innerHTML = visible.map((a) => `<label><input type="checkbox" value="${esc(a.id)}" ${off.has(a.id) ? "" : "checked"} />
      <span>${esc(a.name || a.id)}<small>${esc(a.bank)} · ${esc(a.currency || "")}</small></span><span class="bal">${money(a)}</span></label>`).join("");
  if (!off.size || on.length === visible.length) { $("#acctNote").textContent = T("All accounts"); return ""; }
  $("#acctNote").textContent = on.length ? tr`${on.length} of ${visible.length} accounts` : T("No account");
  return on.map((a) => a.id).join(",") || "none";
}
(() => {
  const pick = $("#acctPick"), btn = $("#acctBtn"), menu = $("#acctMenu");
  const set = (open) => { menu.hidden = !open; pick.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open)); };
  btn.addEventListener("click", (e) => { e.stopPropagation(); set(menu.hidden); });
  document.addEventListener("click", (e) => { if (!pick.contains(e.target)) set(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { set(false); btn.focus(); } });
  let t;
  const save = (off) => { localStorage.setItem(OFF_KEY, JSON.stringify([...off])); clearTimeout(t); t = setTimeout(() => { state.detail = null; load(); }, 250); };
  menu.addEventListener("change", (e) => {
    if (e.target.type !== "checkbox") return;
    const off = loadOff();
    e.target.checked ? off.delete(e.target.value) : off.add(e.target.value);
    save(off);
  });
  menu.querySelectorAll("[data-all]").forEach((b) => b.addEventListener("click", () => {
    const ids = [...menu.querySelectorAll("input[type=checkbox]")].map((i) => i.value);
    menu.querySelectorAll("input[type=checkbox]").forEach((i) => (i.checked = b.dataset.all === "on"));
    save(b.dataset.all === "on" ? new Set([...loadOff()].filter((id) => !ids.includes(id))) : new Set([...loadOff(), ...ids]));
  }));
})();

function rangeDates(r) {
  const now = new Date(), iso = (d) => d.toISOString().slice(0, 10);
  if (r === "all") return {};
  if (r === "ytd") return { date_from: `${now.getFullYear()}-01-01` };
  if (r === "lastyear") return { date_from: `${now.getFullYear() - 1}-01-01`, date_to: `${now.getFullYear() - 1}-12-31` };
  const d = new Date(now); d.setMonth(d.getMonth() - Number(r));
  return { date_from: iso(d) };
}

async function load() {
  const p = new URLSearchParams({ currency: state.currency, ...rangeDates(state.range) });
  const acct = await accountParam();
  if (acct) p.set("account", acct);
  const d = state.data = await api(`/api/analysis?${p}`);
  if (d.empty) { $("#period").textContent = T("No transactions in this currency."); return; }
  state.labels = Object.fromEntries(d.category_defs.map((c) => [c.key, T(c.label)]));
  $("#period").textContent = tr`${d.period.from} – ${d.period.to} · ${d.period.months} months · ${d.currency}`;
  renderKpis(d); renderCategories(d); renderMerchants(); renderKinds(d); renderMonthly(d);
  renderRecurring(d); renderUnassigned(d); renderSmall(d);
}

// ------------------------------------------------------------------ KPIs
function renderKpis(d) {
  const t = d.totals;
  const fixedShare = t.spending ? Math.round((d.kinds.fixed || 0) / t.spending * 100) : 0;
  const rec = d.recurring.filter((r) => r.active);
  const tiles = [
    [T("Income per month"), fmt(t.income_per_month), tr`${fmt(t.income)} in total`],
    [T("Spending per month"), fmt(t.spending_per_month), tr`${fmt(t.spending)} in total`],
    [T("Savings rate"), t.savings_rate == null ? "—" : `${t.savings_rate} %`, T("(income − spending) ÷ income")],
    [T("Fixed costs"), `${fixedShare} %`, tr`of spending · ${fmt((d.kinds.fixed || 0) / d.period.months)} per month`],
    [T("Recurring payments"), fmt(rec.reduce((s, r) => s + r.annual, 0)), tr`per year · ${rec.length} active`],
    [T("Small purchases"), fmt(d.small_purchases.per_year), tr`per year under ${fmt(d.small_purchases.threshold)}`],
  ];
  $("#kpis").innerHTML = tiles.map(([k, v, s]) => `
    <div class="tile static"><div class="bank">${k}</div><div class="value">${v}</div><p class="muted">${s}</p></div>`).join("");
}

// ------------------------------------------------------------------ category chart + merchant table
const baseOptions = () => ({
  responsive: true, maintainAspectRatio: false, animation: false,
  plugins: {
    legend: { display: false },
    tooltip: { backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"),
               borderColor: css("--border"), borderWidth: 1, padding: 10 },
  },
  scales: {
    x: { grid: { display: false }, ticks: { color: css("--text-muted") } },
    y: { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--text-muted") } },
  },
});

function renderCategories(d) {
  const cats = d.categories.filter((c) => c.net > 0 && c.kind !== "saving");
  const opts = baseOptions();
  opts.indexAxis = "y";
  opts.scales.x.grid = { color: css("--grid") };
  opts.scales.y.grid = { display: false };
  opts.plugins.tooltip.callbacks = {
    label: (c) => { const x = cats[c.dataIndex]; return tr` ${fmt(x.net)} · ${fmt(x.per_month)}/month · ${x.share ?? "–"} %`; },
  };
  opts.onClick = (_, els) => { if (els.length) { state.detail = cats[els[0].index].key; renderMerchants(); } };
  opts.onHover = (e, els) => (e.native.target.style.cursor = els.length ? "pointer" : "default");
  const col = css("--series-2"), muted = css("--text-muted");
  catChart?.destroy();
  catChart = new Chart($("#catChart"), {
    type: "bar",
    data: { labels: cats.map((c) => T(c.label)),
            datasets: [{ data: cats.map((c) => c.net), borderRadius: 4, maxBarThickness: 22,
                         backgroundColor: cats.map((c) => (c.key === "other" ? muted : col)) }] },
    options: opts,
  });
}

function categorySelect(merchant, current) {
  const opts = state.data.category_defs.filter((c) => c.kind !== "income")
    .map((c) => `<option value="${c.key}" ${c.key === current ? "selected" : ""}>${esc(T(c.label))}</option>`).join("");
  return `<select class="catsel" data-merchant="${esc(merchant)}">${opts}</select>`;
}

function renderMerchants() {
  const d = state.data;
  let rows = d.merchants, note = T("Top 30 merchants by net spending in this period. Change the category if it is wrong.");
  if (state.detail) {
    const c = d.categories.find((x) => x.key === state.detail);
    $("#detailTitle").innerHTML = html`${esc(T(c.label))} · ${fmt(c.net)} <button class="link" id="clearDetail">show all</button>`;
    rows = c.top.map((t) => d.merchants.find((m) => m.merchant === t.merchant) || { merchant: t.merchant, name: t.merchant, net: t.net, count: "", category: c.key, per_month: t.net / d.period.months });
    note = tr`${c.count} payments, ${fmt(c.per_month)} per month${c.refunds ? tr`, refunds ${fmt(c.refunds)} already deducted` : ""}. Top 5 merchants:`;
    if (state.detail === "credit_card") note += T(" The credit card bill is one lump sum per month; the single purchases are only on the card statement.");
  } else $("#detailTitle").textContent = T("Biggest merchants");
  $("#detailNote").textContent = note;
  $("#merchBody").innerHTML = rows.map((m) => `
    <tr><td>${esc(m.name)}</td><td>${categorySelect(m.merchant, m.category)}</td>
      <td class="num">${m.count}</td><td class="num">${fmt(m.per_month)}</td><td class="num">${fmt(m.net)}</td></tr>`).join("");
  $("#clearDetail")?.addEventListener("click", () => { state.detail = null; renderMerchants(); });
}

// ------------------------------------------------------------------ fixed vs variable
function renderKinds(d) {
  const parts = [["fixed", T("Fixed"), "--series-1"], ["variable", T("Variable"), "--series-2"], ["saving", T("Pension & investments"), "--series-3"]]
    .map(([k, l, c]) => ({ l, c: css(c), v: d.kinds[k] || 0 })).filter((p) => p.v > 0);
  const sum = parts.reduce((s, p) => s + p.v, 0) || 1;
  $("#kindBar").innerHTML = parts.map((p) => `<span style="flex:${p.v};background:${p.c}" title="${esc(p.l)}"></span>`).join("");
  $("#kindLegend").innerHTML = parts.map((p) =>
    html`<span><i class="sw" style="background:${p.c}"></i>${esc(p.l)}: <b>${fmt(p.v / d.period.months)}</b>/month · ${Math.round(p.v / sum * 100)} %</span>`).join("");
}

// ------------------------------------------------------------------ monthly stacked chart
function renderMonthly(d) {
  const top = d.categories.filter((c) => c.net > 0 && !["saving", "transfer"].includes(c.kind)).slice(0, 7).map((c) => c.key);
  const spendKeys = d.category_defs.filter((c) => ["fixed", "variable"].includes(c.kind)).map((c) => c.key);
  const series = [...top.map((k, i) => ({ key: k, label: state.labels[k], color: css(`--series-${i + 1}`) })),
                  { key: "_rest", label: T("Rest"), color: css("--text-muted") }];
  const val = (m, k) => k === "_rest"
    ? spendKeys.filter((x) => !top.includes(x)).reduce((s, x) => s + Math.max(m[x] || 0, 0), 0)
    : Math.max(m[k] || 0, 0);
  const opts = baseOptions();
  opts.interaction = { mode: "index", intersect: false };
  opts.scales.x.stacked = opts.scales.y.stacked = true;
  opts.plugins.tooltip.callbacks = { label: (c) => ` ${c.dataset.label}: ${fmt(c.raw)}` };
  $("#monthLegend").innerHTML = series.map((s) => `<span><i class="sw" style="background:${s.color}"></i>${esc(s.label)}</span>`).join("");
  monthChart?.destroy();
  monthChart = new Chart($("#monthChart"), {
    type: "bar",
    data: { labels: d.monthly.map((m) => m.month),
            datasets: series.map((s) => ({ label: s.label, data: d.monthly.map((m) => Math.round(val(m, s.key))),
                                           backgroundColor: s.color, maxBarThickness: 26 })) },
    options: opts,
  });
}

// ------------------------------------------------------------------ recurring, unassigned, small
function renderRecurring(d) {
  const active = d.recurring.filter((r) => r.active);
  $("#recSum").textContent = tr`${active.length} active · ${fmt(active.reduce((s, r) => s + r.annual, 0))} per year`;
  $("#recBody").innerHTML = d.recurring.map((r) => `
    <tr class="${r.active ? "" : "internal"}">
      <td>${esc(r.name)}</td><td>${esc(state.labels[r.category])}</td><td>${T(r.interval)}</td>
      <td class="num">${fmt(r.amount, 2)}</td><td class="num"><b>${fmt(r.annual)}</b></td><td>${r.last}</td>
      <td>${r.active ? T("active") : T("stopped")}${r.price_change ? ` <span class="tag up">+${r.price_change} %</span>` : ""}</td>
    </tr>`).join("") || html`<tr><td colspan="7" class="muted">Nothing found.</td></tr>`;
}

function renderUnassigned(d) {
  const other = d.categories.find((c) => c.key === "other");
  const none = !d.unassigned.length;
  $("#unCard").hidden = none;
  $("#bottomRow").classList.toggle("single", none);
  $("#unSum").textContent = other ? tr`${fmt(other.net)} · ${other.share ?? 0} % of spending` : "";
  $("#unBody").innerHTML = d.unassigned.map((m) => `
    <tr><td>${esc(m.name)}</td><td class="num">${m.count}</td><td class="num">${fmt(m.net)}</td>
      <td>${categorySelect(m.merchant, "other")}</td></tr>`).join("") || html`<tr><td colspan="4" class="muted">All assigned.</td></tr>`;
}

function renderSmall(d) {
  const s = d.small_purchases;
  $("#smallNote").textContent = tr`${s.count} payments under ${fmt(s.threshold)} in everyday categories add up to ${fmt(s.total)} ` +
    tr`in this period, about ${fmt(s.per_year)} per year.`;
  $("#smallBody").innerHTML = s.by_category.map((c) =>
    `<tr><td>${esc(T(c.label))}</td><td class="num">${c.count}</td><td class="num">${fmt(c.total)}</td></tr>`).join("");
}

// ------------------------------------------------------------------ events
document.addEventListener("change", async (e) => {
  if (!e.target.classList.contains("catsel")) return;
  const { merchant } = e.target.dataset;
  try {
    await api("/api/analysis/merchant", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify({ merchant, category: e.target.value }) });
    toast(`“${merchant}” → ${state.labels[e.target.value]}`);
    await load();
  } catch (err) { toast(T("Saving failed: ") + err.message); }
});
$("#fCurrency").addEventListener("change", (e) => { state.currency = e.target.value; state.detail = null; load(); });
document.querySelectorAll(".ranges button").forEach((b) => b.addEventListener("click", () => {
  state.range = b.dataset.range; state.detail = null;
  document.querySelectorAll(".ranges button").forEach((x) => x.classList.toggle("on", x === b));
  load();
}));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => state.data && load());

addEventListener("new-data", () => load().catch(() => {}));
load().catch((e) => toast(T("Loading failed: ") + e.message, 10000));
