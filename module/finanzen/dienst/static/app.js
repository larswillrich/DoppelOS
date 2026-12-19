const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const state = { transfers: false, from: "", to: "", q: "", currency: "", offset: 0, accounts: [], visible: [] };
// Account tiles work as on/off switches. We remember the switched-OFF ids, so new accounts start switched on.
const OFF_KEY = "accountsOff";
const loadOff = () => { try { return new Set(JSON.parse(localStorage.getItem(OFF_KEY) || "[]")); } catch { return new Set(); } };
const saveOff = () => { try { localStorage.setItem(OFF_KEY, JSON.stringify([...state.off])); } catch {} };
state.off = loadOff();
const selectedIds = () => state.visible.filter((a) => !state.off.has(a.id)).map((a) => a.id);
const noneSelected = () => state.visible.length > 0 && selectedIds().length === 0;
// All tiles on -> no account filter at all (also covers hidden zero-balance accounts, as before).
const accountParam = () => (state.off.size && selectedIds().length < state.visible.length ? selectedIds().join(",") : "");
const PAGE = 200;
let monthlyChart, balanceChart;

const fmt = (n, ccy) =>
  n == null ? "—" : new Intl.NumberFormat(ZAHL, { style: "currency", currency: ccy || BASIS }).format(n);
const esc = (s) => (s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const qs = (extra = {}) => {
  const p = new URLSearchParams();
  const all = { account: accountParam(), date_from: state.from, date_to: state.to, q: state.q, ...extra };
  Object.entries(all).forEach(([k, v]) => v !== "" && v != null && p.set(k, v));
  return p.toString();
};
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(await grund(r));
  return r.json();
};

// Colour follows the account (fixed order by id), never its rank in a filtered view.
const accountColor = (id) => {
  const i = state.accounts.findIndex((a) => a.id === id);
  return css(`--series-${(i % 8) + 1}`);
};

function toast(msg, ms = 6000) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), ms);
}

// ------------------------------------------------------------------ data loading
async function loadStatus() {
  const s = await api("/api/status");
  $("#inboxPath").textContent = s.watch_dirs.join(", ");
  if (s.last_sync) {
    const d = new Date(s.last_sync.finished_at);
    $("#lastSync").textContent = tr`Last sync ${d.toLocaleString(ZAHL)}`;
  }
  const active = s.connections.find((c) => c.provider === "enablebanking" && c.valid_until > new Date().toISOString());
  const link = $("#connectBank");
  $("#connectName").textContent = s.enablebanking_bank ? tr`Connect ${s.enablebanking_bank}` : T("Connect bank");
  if (!s.enablebanking_configured) {
    link.title = T("Configure ENABLE_BANKING_APP_ID / _KEY_PATH in .env first");
    link.querySelector("small").textContent = T("Not configured (.env)");
    link.classList.add("disabled");
  } else if (active) {
    link.querySelector("small").textContent = tr`Connected until ${active.valid_until.slice(0, 10)} · click to renew`;
    link.title = T("Click to renew consent");
  }
}

async function loadAccounts() {
  state.accounts = await api("/api/accounts");
  // Hide accounts whose balance is exactly 0 (e.g. unused currency pockets).
  // Accounts without a known balance yet stay visible.
  const visible = state.visible = state.accounts.filter((a) => a.balance == null || Number(a.balance) !== 0);
  const ccys = [...new Set(visible.map((a) => a.currency).filter(Boolean))];
  if (!state.currency || !ccys.includes(state.currency)) state.currency = ccys.includes(BASIS) ? BASIS : ccys[0] || "";
  $("#fCurrency").innerHTML = ccys.map((c) => `<option ${c === state.currency ? "selected" : ""}>${c}</option>`).join("");
  $("#fCurrency").hidden = ccys.length < 2;

  const on = (id) => !state.off.has(id);
  $("#tiles").innerHTML = visible.map((a) => html`
    <div class="tile ${on(a.id) ? "on" : "off"}" data-id="${esc(a.id)}" role="switch" tabindex="0"
         aria-checked="${on(a.id)}" title="${esc(a.iban || a.id)} · click to show/hide">
      <div class="bank"><i class="sw" style="background:${accountColor(a.id)}"></i>${esc(a.bank)} · ${esc(a.name || a.iban || a.id)}</div>
      <div class="value">${fmt(a.balance, a.currency)}</div>
      <p class="muted">${a.balance_date ? T("as of ") + a.balance_date : T("no balance yet")} · ${a.tx_count} transactions</p>
    </div>`).join("");
  const toggle = (el) => {
    const id = el.dataset.id;
    state.off.has(id) ? state.off.delete(id) : state.off.add(id);
    saveOff(); refresh();
  };
  document.querySelectorAll(".tile").forEach((el) => {
    el.addEventListener("click", () => toggle(el));
    el.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(el); } });
  });
  const n = selectedIds().length;
  $("#selCount").textContent = tr`${n} of ${visible.length} accounts shown`;
  $("#selAll").disabled = n === visible.length;
  $("#selNone").disabled = n === 0;
  $("#empty").hidden = state.accounts.length > 0;
}

async function loadTransactions(append = false) {
  if (!append) state.offset = 0;
  if (noneSelected()) {
    $("#txBody").innerHTML = html`<tr><td colspan="5" class="muted">No account switched on. Click a tile above or “All on”.</td></tr>`;
    $("#txCount").textContent = T("0 transactions"); $("#moreBtn").hidden = true;
    return;
  }
  const data = await api(`/api/transactions?${qs({ limit: PAGE, offset: state.offset })}`);
  const TAG = { internal: T("own transfer"), family: T("family"), savings: T("saved") };
  const rows = data.items.map((t) => `
    <tr class="${t.category || ""}">
      <td>${t.booking_date}</td>
      <td><span class="acct"><i class="sw" style="background:${accountColor(t.account_id)}"></i>${esc(t.bank)}</span></td>
      <td>${esc(t.counterparty)}${TAG[t.category] ? `<span class="tag">${TAG[t.category]}</span>` : ""}</td>
      <td class="desc">${esc(t.description)}${t.reference ? ` <span class="muted">${esc(t.reference)}</span>` : ""}</td>
      <td class="num ${t.amount < 0 ? "neg" : "pos"}">${fmt(t.amount, t.currency)}</td>
    </tr>`).join("");
  $("#txBody").innerHTML = append ? $("#txBody").innerHTML + rows : rows;
  state.offset += data.items.length;
  $("#txCount").textContent = tr`${data.total.toLocaleString(ZAHL)} transactions`;
  $("#moreBtn").hidden = state.offset >= data.total;
}

// ------------------------------------------------------------------ charts
const baseOptions = () => ({
  responsive: true, maintainAspectRatio: false, animation: false,
  interaction: { mode: "index", intersect: false },
  plugins: {
    legend: { display: false },
    tooltip: {
      backgroundColor: css("--surface-1"), titleColor: css("--text-primary"), bodyColor: css("--text-secondary"),
      borderColor: css("--border"), borderWidth: 1, padding: 10,
    },
  },
  scales: {
    x: { grid: { display: false }, ticks: { color: css("--text-muted"), maxRotation: 0, autoSkip: true } },
    y: { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--text-muted") } },
  },
});

async function loadMonthly() {
  const rows = noneSelected() ? [] : (await api(`/api/summary/monthly?${qs(state.transfers ? { transfers: true } : {})}`)).filter((r) => r.currency === state.currency);
  $("#monthlyCcy").textContent = state.currency ? `(${state.currency})` : "";
  const opts = baseOptions();
  opts.plugins.tooltip.callbacks = { label: (c) => ` ${c.dataset.label}: ${fmt(c.raw, state.currency)}` };
  monthlyChart?.destroy();
  monthlyChart = new Chart($("#monthlyChart"), {
    type: "bar",
    data: {
      labels: rows.map((r) => r.month),
      datasets: [
        { label: T("In"), data: rows.map((r) => r.income), backgroundColor: css("--series-1"),
          borderRadius: 4, borderSkipped: "start", maxBarThickness: 18 },
        { label: T("Out"), data: rows.map((r) => r.expenses), backgroundColor: css("--series-2"),
          borderRadius: 4, borderSkipped: "start", maxBarThickness: 18 },
        { label: T("Saved"), data: rows.map((r) => r.saved || null), backgroundColor: css("--series-3"),
          borderRadius: 4, borderSkipped: "start", maxBarThickness: 18 },
      ],
    },
    options: opts,
  });
}

async function loadBalances() {
  const acct = accountParam();
  const all = noneSelected() ? [] : await api(`/api/balances/history${acct ? "?account=" + encodeURIComponent(acct) : ""}`);
  // One currency at a time (same selector as the monthly chart): a total across CHF and EUR would be meaningless.
  const rows = all.filter((r) => r.currency === state.currency);
  const dates = [...new Set(rows.map((r) => r.date))].sort();
  const byAcc = {};
  rows.forEach((r) => ((byAcc[r.account_id] ??= {})[r.date] = r.amount));
  // Carry each account's last known balance forward, so the total is defined on every date.
  const series = Object.entries(byAcc).map(([id, pts]) => {
    let last = null;
    return { id, values: dates.map((d) => (last = pts[d] ?? last)) };
  });
  const keep = dates.map((d) => (!state.from || d >= state.from) && (!state.to || d <= state.to));
  const labels = dates.filter((_, i) => keep[i]);
  const cut = (vals) => vals.filter((_, i) => keep[i]);
  const total = dates.map((_, i) => series.reduce((sum, s) => sum + (s.values[i] ?? 0), 0));
  const acc = (id) => state.accounts.find((a) => a.id === id) || {};
  const line = (label, data, color, width) => ({
    label, data, spanGaps: true, borderColor: color, backgroundColor: color, borderWidth: width,
    pointRadius: 0, pointHoverRadius: 4, tension: 0, stepped: true,
  });
  const datasets = series.map((s) => line(`${acc(s.id).bank} · ${acc(s.id).name || s.id}`,
                                          cut(s.values).map((v) => (v == null ? null : Math.round(v * 100) / 100)),
                                          accountColor(s.id), 1.5));
  if (series.length > 1) datasets.unshift(line(T("Total"), cut(total).map((v) => Math.round(v * 100) / 100), css("--text-primary"), 2.5));
  $("#balanceCcy").textContent = state.currency ? `(${state.currency})` : "";
  $("#balanceLegend").innerHTML = datasets.length > 1
    ? datasets.map((d) => `<span><i class="sw" style="background:${d.borderColor}"></i>${esc(d.label)}</span>`).join("")
    : "";
  const opts = baseOptions();
  opts.plugins.tooltip.callbacks = { label: (c) => ` ${c.dataset.label}: ${fmt(c.raw, state.currency)}` };
  opts.plugins.tooltip.filter = (c) => c.raw != null;
  balanceChart?.destroy();
  balanceChart = new Chart($("#balanceChart"), { type: "line", data: { labels, datasets }, options: opts });
}

async function refresh() {
  await loadAccounts();
  await Promise.all([loadTransactions(), loadMonthly(), loadBalances()]);
}

// ------------------------------------------------------------------ actions
function summarize(res) {
  const lines = [tr`${res.new_transactions} new transactions`];
  (res.files || []).forEach((f) => lines.push(`• ${f.file.split("/").pop()}: ${T(f.status)}${f.new_transactions != null ? ` (+${f.new_transactions})` : ""}`));
  (res.apis || []).forEach((a) => lines.push(`• ${a.bank || a.source}: ${T(a.status)}${a.new_transactions != null ? ` (+${a.new_transactions})` : ""}`));
  return lines.join("\n");
}

$("#syncBtn").addEventListener("click", async () => {
  const b = $("#syncBtn");
  const label = b.lastChild;  // text after the icon
  b.disabled = true; b.classList.add("busy"); label.textContent = T("Syncing…");
  try {
    toast(summarize(await api("/api/sync", { method: "POST" })), 9000);
    await Promise.all([refresh(), loadStatus()]);
  } catch (e) { toast(T("Sync failed: ") + e.message); }
  finally { b.disabled = false; b.classList.remove("busy"); label.textContent = T("Sync all"); }
});

$("#fileInput").addEventListener("change", async (e) => {
  const fd = new FormData();
  [...e.target.files].forEach((f) => fd.append("files", f));
  try {
    toast(summarize(await api("/api/upload", { method: "POST", body: fd })), 9000);
    await refresh();
  } catch (err) { toast(T("Import failed: ") + err.message); }
  e.target.value = "";
});

// Bank login in a new tab; the bank may redirect to an https address this server can't answer,
// so the user pastes that address here and we finish the consent with the code in it.
$("#connectBank").addEventListener("click", (e) => {
  if (e.currentTarget.classList.contains("disabled")) return;
  e.preventDefault();
  window.open("/api/connect/enablebanking/start", "_blank");
  $("#connectBox").hidden = false;
  $("#connectUrl").value = "";
  $("#connectUrl").focus();
});
$("#connectCancel").addEventListener("click", () => ($("#connectBox").hidden = true));
$("#connectSend").addEventListener("click", async () => {
  const b = $("#connectSend");
  b.disabled = true;
  try {
    await api("/api/connect/enablebanking/code", { method: "POST", headers: { "Content-Type": "application/json" },
                                                    body: JSON.stringify({ url: $("#connectUrl").value }) });
    $("#connectBox").hidden = true;
    toast(T("Bank connected. Loading your full transaction history in the background, this takes a minute or two…"), 15000);
    setTimeout(() => { refresh(); loadStatus(); }, 60000);
    setTimeout(() => { refresh(); loadStatus(); }, 150000);
  } catch (err) { toast(err.message.replace(/^\d+ /, ""), 12000); }
  finally { b.disabled = false; }
});

$("#selAll").addEventListener("click", () => { state.off.clear(); saveOff(); refresh(); });
$("#selNone").addEventListener("click", () => { state.visible.forEach((a) => state.off.add(a.id)); saveOff(); refresh(); });
$("#fTransfers").addEventListener("change", (e) => { state.transfers = e.target.checked; loadMonthly(); });
$("#fCurrency").addEventListener("change", (e) => { state.currency = e.target.value; loadMonthly(); loadBalances(); });
$("#fFrom").addEventListener("change", (e) => { state.from = e.target.value; setRange(null); refresh(); });
$("#fTo").addEventListener("change", (e) => { state.to = e.target.value; setRange(null); refresh(); });
let searchT;
$("#fSearch").addEventListener("input", (e) => {
  clearTimeout(searchT);
  searchT = setTimeout(() => { state.q = e.target.value.trim(); loadTransactions(); loadMonthly(); }, 250);
});
$("#moreBtn").addEventListener("click", () => loadTransactions(true));

function setRange(r) {
  document.querySelectorAll(".ranges button").forEach((b) => b.classList.toggle("on", b.dataset.range === r));
}
document.querySelectorAll(".ranges button").forEach((b) =>
  b.addEventListener("click", () => {
    const r = b.dataset.range, now = new Date(), iso = (d) => d.toISOString().slice(0, 10);
    if (r === "all") state.from = "";
    else if (r === "ytd") state.from = `${now.getFullYear()}-01-01`;
    else { const d = new Date(now); d.setMonth(d.getMonth() - Number(r)); state.from = iso(d); }
    state.to = "";
    $("#fFrom").value = state.from; $("#fTo").value = "";
    setRange(r); refresh();
  }));

matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { loadMonthly(); loadBalances(); });

const params = new URLSearchParams(location.search);
if (params.get("connected")) {
  toast(T("Bank connected. Loading your full transaction history in the background, this takes a minute or two…"), 15000);
  setTimeout(() => { refresh(); loadStatus(); }, 60000);
  setTimeout(() => { refresh(); loadStatus(); }, 150000);
}
if (params.get("connect_error")) toast(T("Bank connection failed: ") + params.get("connect_error"));
if (params.size) history.replaceState(null, "", "/");

addEventListener("new-data", () => { refresh(); loadStatus(); });
loadStatus();
refresh();
