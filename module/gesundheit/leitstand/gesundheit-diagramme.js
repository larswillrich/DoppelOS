// Gesundheit: interaktive Diagramme. Jede Funktion zeichnet in ein Element und hört nur dort auf Eingaben.
import { html, zeichne } from "/app.js";
import { TAG, zahl, tag, tMs, iso, median, einheit, striche, buendeln, LUECKE, pfad, wertText, bereichText, gwert } from "./gesundheit-basis.js";
import { T, tr, DATUM, ENGLISCH, ZAHL } from "/sprache.js";

const MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const klemme = (x, a, b) => Math.max(a, Math.min(b, x));

/** Kleine Linie ohne Achsen für Kacheln. */
export function funke(punkte, w = 120, h = 34) {
  if (punkte.length < 2) return "";
  const t0 = punkte[0].t, t1 = punkte.at(-1).t, lo = Math.min(...punkte.map((p) => p.v)), hi = Math.max(...punkte.map((p) => p.v));
  const x = (t) => 3 + ((t - t0) / (t1 - t0 || 1)) * (w - 9), y = (v) => 4 + (1 - (v - lo) / (hi - lo || 1)) * (h - 8), e = punkte.at(-1);
  return html`<svg class="gs-funke" viewBox="0 0 ${w} ${h}" aria-hidden="true"><path d="${pfad(punkte, x, y)}"/><circle cx="${x(e.t).toFixed(1)}" cy="${y(e.v).toFixed(1)}" r="3"/></svg>`;
}

// ---------------------------------------------------------------- Verlauf: zoomen, schieben, ablesen
/** q: {titel, einheit, reihen: [{name, punkte: [{t, v, geraet, hinweis}], grenze, grenzname, ref: [min, max]}], roh: Laborwerte ohne Bündelung} */
export function verlaufsforscher(el, { holen, ereignisse, heute }) {
  const z = { key: null, von: 0, bis: 0, stufe: "auto", ereignisse: true, zug: null, zeiger: null };
  let q = null, breite = 0, geo = null;
  zeichne(el, html`<div class="gv-kopf"><div><div class="gv-titel"></div><div class="gv-ablese zahlen" aria-live="polite"></div></div>
      <div class="gv-steuer"><div class="gs-seg" data-s="spanne">${[["3", "3 Mt."], ["12", "1 Jahr"], ["36", "3 Jahre"], ["0", "Alles"]].map(([k, n]) => html`<button type="button" data-spanne="${k}">${n}</button>`)}</div>
      <div class="gs-seg" data-s="stufe">${[["auto", "Auto"], ["tag", "Tag"], ["woche", "Woche"], ["monat", "Monat"]].map(([k, n]) => html`<button type="button" data-stufe="${k}">${n}</button>`)}</div>
      <button type="button" class="gs-schalter" data-ereignisse aria-pressed="true">Ereignisse</button></div></div>
    <div class="gv-haupt" tabindex="0" role="application" aria-label="Verlauf. Pfeiltasten lesen einzelne Punkte ab, Ziehen vergrössert."></div><div class="gv-band"></div>
    <div class="leise-text klein gv-fuss"></div>`);
  const haupt = el.querySelector(".gv-haupt"), band = el.querySelector(".gv-band"), ablese = el.querySelector(".gv-ablese");
  const grenzen = () => { const t = q.reihen.flatMap((r) => r.punkte.map((p) => p.t)); const a = Math.min(...t), b = Math.max(...t); return b - a < 20 * TAG ? [a - 10 * TAG, b + 10 * TAG] : [a, b]; };
  const stufe = () => (q.roh ? "tag" : z.stufe !== "auto" ? z.stufe : z.bis - z.von > 900 * TAG ? "monat" : z.bis - z.von > 190 * TAG ? "woche" : "tag");
  const setze = (a, b) => { const [g0, g1] = grenzen(), min = 14 * TAG; let v = klemme(a, g0, g1), n = klemme(b, g0, g1); if (n - v < min) { const m = (v + n) / 2; v = klemme(m - min / 2, g0, Math.max(g0, g1 - min)); n = Math.min(g1, v + min); } z.von = v; z.bis = n; };

  function malen(neu) {
    breite = haupt.clientWidth || 900;
    const st = stufe(), W = breite, H = 320, l = 46, r = q.reihen.some((x) => x.grenze) && W > 620 ? 104 : 16, o = 16, u = 28;
    const reihen = q.reihen.map((x) => ({ ...x, alle: buendeln(x.punkte, st) })).map((x) => ({ ...x, ps: x.alle.filter((p, i, a) => p.t >= z.von - 20 * TAG && p.t <= z.bis + 20 * TAG) }));
    const sicht = reihen.flatMap((x) => x.ps), ref = q.reihen[0].ref;
    const werte = sicht.flatMap((p) => (st === "tag" ? [p.v] : [p.v, ...(sicht.length < 400 ? [p.min, p.max] : [])])).concat(q.reihen.map((x) => x.grenze).filter(Boolean), ref ? ref.filter((v) => v != null) : []);
    let lo = Math.min(...werte), hi = Math.max(...werte);
    if (!sicht.length) { lo = 0; hi = 1; }
    const luft = (hi - lo || Math.abs(hi) || 1) * 0.08; lo = lo >= 0 ? Math.max(0, lo - luft) : lo - luft; hi += luft;
    const x = (t) => l + ((t - z.von) / (z.bis - z.von)) * (W - l - r), y = (v) => o + (1 - (v - lo) / (hi - lo)) * (H - o - u);
    geo = { x, t: (px) => z.von + ((px - l) / (W - l - r)) * (z.bis - z.von), y, reihen, l, rechts: W - r, oben: o, unten: H - u, st };
    const tage = (z.bis - z.von) / TAG, marken = [], d0 = new Date(z.von), schritt = tage > 3600 ? 24 : tage > 1300 ? 12 : tage > 700 ? 6 : tage > 330 ? 3 : tage > 120 ? 2 : 1;
    if (tage < 75) for (let t = Math.ceil(z.von / TAG) * TAG; t <= z.bis; t += 7 * TAG) marken.push([t, `${new Date(t).getUTCDate()}${ENGLISCH ? "" : "."} ${T(MONATE[new Date(t).getUTCMonth()])}`]);
    else for (let m = 0; ; m++) { const t = Date.UTC(d0.getUTCFullYear(), m, 1), d = new Date(t); if (t > z.bis) break; if (t >= z.von && m % schritt === 0) marken.push([t, d.getUTCMonth() ? `${T(MONATE[d.getUTCMonth()])}${tage > 400 ? ` ${String(d.getUTCFullYear()).slice(2)}` : ""}` : String(d.getUTCFullYear())]); }
    const ev = z.ereignisse ? ereignisse.filter((e) => e.t >= z.von && e.t <= z.bis) : [];
    const refOben = ref && ref[1] != null ? Math.max(o, y(ref[1])) : o, refUnten = ref && ref[0] != null ? Math.min(H - u, y(ref[0])) : H - u;
    zeichne(haupt, html`<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><defs><clipPath id="gv-clip"><rect x="${l}" y="0" width="${W - l - r}" height="${H}"/></clipPath></defs>
      ${ref ? html`<rect class="gs-band" x="${l}" y="${refOben}" width="${W - l - r}" height="${Math.max(0, refUnten - refOben)}"/>` : ""}
      ${striche(lo, hi, 7).map((v) => html`<line class="gs-linie" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/><text class="gs-t" x="${l - 8}" y="${y(v) + 4}" text-anchor="end">${zahl(v)}</text>`)}
      ${marken.map(([t, n]) => html`<text class="gs-t" x="${x(t)}" y="${H - 8}" text-anchor="middle">${n}</text>`)}
      ${q.reihen.filter((s) => s.grenze).map((s) => html`<line class="gs-grenze" x1="${l}" x2="${W - r}" y1="${y(s.grenze)}" y2="${y(s.grenze)}"/>${r > 50 ? html`<text class="gs-t" x="${W - r + 8}" y="${y(s.grenze) + 4}">Richtwert ${s.grenze}</text>` : ""}`)}
      <g clip-path="url(#gv-clip)">${ev.map((e) => html`<g class="gv-ereignis" data-tipp="${tag(e.iso)}: ${e.titel}"><line x1="${x(e.t)}" x2="${x(e.t)}" y1="${o}" y2="${H - u}"/><rect x="${x(e.t) - 7}" y="${o - 8}" width="14" height="${H - u - o + 8}" fill="transparent"/><path d="M${x(e.t) - 5} ${o - 8}h10l-5 8z"/></g>`)}
      ${reihen.map((s) => html`${st !== "tag" ? html`<path class="gv-spanne" d="${flaeche(s.ps, x, y, LUECKE[st])}"/>` : ""}<path class="gs-kurve ${neu ? "neu" : ""}" ${neu ? html`pathLength="1"` : ""} d="${pfad(s.ps, x, y, q.roh ? Infinity : LUECKE[st])}"/>
        ${s.ps.length < 90 || q.roh ? s.ps.map((p) => (p.p.markierung && q.roh ? dreieck(x(p.t), y(p.v), p.p.markierung) : html`<circle class="gs-punkt" cx="${x(p.t)}" cy="${y(p.v)}" r="4"/>`)) : ""}`)}
      ${q.reihen.length > 1 ? reihen.map((s) => { const p = s.ps.filter((a) => a.t >= z.von && a.t <= z.bis)[0]; return p ? html`<text class="gv-name" x="${Math.max(l + 6, x(p.t) + 4)}" y="${y(p.v) - 12}">${s.name}</text>` : ""; }) : ""}</g>
      <g class="gv-zeiger"></g><rect class="gv-auswahl" x="0" y="${o}" width="0" height="${H - o - u}"/></svg>${sicht.length ? "" : html`<p class="leer gv-leer">In diesem Zeitraum gibt es keine Werte.</p>`}`);
    el.querySelector(".gv-titel").textContent = T(q.titel);
    el.querySelector(".gv-fuss").textContent = q.roh ? T("Graues Band: Referenzbereich der letzten Messung. Dreieck: im Befund auffällig. Ziehen im Bild vergrössert, Doppelklick zeigt alles.")
      : tr`${{ tag: "Ein Punkt je Tag oder Messung", woche: "Median je Woche, die helle Fläche zeigt die Spanne", monat: "Median je Monat, die helle Fläche zeigt die Spanne" }[st]}. Ziehen im Bild vergrössert, Doppelklick zeigt alles.`;
    const [g0, g1] = grenzen();
    el.querySelectorAll("[data-spanne]").forEach((b) => { const m = Number(b.dataset.spanne); b.setAttribute("aria-pressed", m ? Math.abs(z.bis - g1) < TAG && Math.abs(z.bis - z.von - m * 30.4 * TAG) < 5 * TAG : z.von - g0 < TAG && g1 - z.bis < TAG); });
    el.querySelectorAll("[data-stufe]").forEach((b) => { b.setAttribute("aria-pressed", b.dataset.stufe === z.stufe); b.disabled = !!q.roh; });
    el.querySelector("[data-ereignisse]").setAttribute("aria-pressed", z.ereignisse);
    bandMalen();
    zusammenfassung();
  }
  const dreieck = (a, b, m) => html`<path class="gs-punkt auf" d="M${a} ${b - (m === "tief" ? -6 : 6)}l6 ${m === "tief" ? -10.5 : 10.5}h-12z"/>`;
  function flaeche(ps, x, y, luecke) {
    let aus = "", stueck = [];
    const zu = () => { if (stueck.length > 1) aus += `M${stueck.map((p) => `${x(p.t).toFixed(1)} ${y(p.max).toFixed(1)}`).join("L")}L${[...stueck].reverse().map((p) => `${x(p.t).toFixed(1)} ${y(p.min).toFixed(1)}`).join("L")}Z`; stueck = []; };
    ps.forEach((p, i) => { if (i && p.t - ps[i - 1].t > luecke) zu(); stueck.push(p); });
    zu();
    return aus;
  }
  function bandMalen() {
    const W = breite, H = 52, [g0, g1] = grenzen(), x = (t) => 46 + ((t - g0) / (g1 - g0)) * (W - 62), ps = buendeln(q.reihen[0].punkte, q.roh ? "tag" : "monat"), lo = Math.min(...ps.map((p) => p.v)), hi = Math.max(...ps.map((p) => p.v));
    const y = (v) => 6 + (1 - (v - lo) / (hi - lo || 1)) * (H - 22), a = x(z.von), b = x(z.bis), jahre = [];
    for (let j = new Date(g0).getUTCFullYear() + 1; j <= new Date(g1).getUTCFullYear(); j++) if (g1 - g0 < 3000 * TAG || j % 2 === 0) jahre.push(j);
    zeichne(band, html`<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><rect class="gv-bg" x="46" y="0" width="${W - 62}" height="${H - 14}" rx="6"/><clipPath id="gv-clip2"><rect x="46" y="0" width="${W - 62}" height="${H}"/></clipPath><path class="gv-mini" clip-path="url(#gv-clip2)" d="${pfad(ps, x, y, q.roh ? Infinity : LUECKE.monat)}"/>
      ${jahre.map((j) => html`<text class="gs-t" x="${x(Date.UTC(j, 0, 1))}" y="${H - 2}" text-anchor="middle">${j}</text>`)}
      <rect class="gv-fenster" data-griff="mitte" x="${a}" y="0" width="${Math.max(6, b - a)}" height="${H - 14}" rx="6"/><rect class="gv-griff" data-griff="von" x="${a - 4}" y="9" width="8" height="20" rx="4"/><rect class="gv-griff" data-griff="bis" x="${b - 4}" y="9" width="8" height="20" rx="4"/></svg>`);
    band.geo = { t: (px) => g0 + ((px - 46) / (W - 62)) * (g1 - g0) };
  }
  function zusammenfassung() {
    zeichne(ablese, html`${q.reihen.map((s) => { const v = s.punkte.filter((p) => p.t >= z.von && p.t <= z.bis).map((p) => p.v); return v.length ? html`<span>${q.reihen.length > 1 ? `${T(s.name)} ` : "Median "}<b>${zahl(median(v))}${einheit(q.einheit)}</b> <span class="leise-text">${zahl(Math.min(...v))} bis ${zahl(Math.max(...v))}, ${v.length.toLocaleString(ZAHL)} ${T(v.length === 1 ? "Wert" : "Werte", "anzahl")}</span></span>` : ""; })}`);
  }
  function zeigen(t) {
    const g = haupt.querySelector(".gv-zeiger");
    if (!g || !geo) return;
    const alle = geo.reihen.map((s) => s.ps.filter((p) => p.t >= z.von && p.t <= z.bis)).filter((s) => s.length);
    if (t == null || !alle.length) { z.zeiger = null; zeichne(g, ""); zusammenfassung(); return; }
    const n = alle.map((s) => s.reduce((a, p) => (Math.abs(p.t - t) < Math.abs(a.t - t) ? p : a))), px = geo.x(n[0].t);
    z.zeiger = n[0].t;
    zeichne(g, html`<line x1="${px}" x2="${px}" y1="${geo.oben}" y2="${geo.unten}"/>${n.map((p) => html`<circle class="gs-punkt" cx="${geo.x(p.t)}" cy="${geo.y(p.v)}" r="6"/>`)}`);
    const wann = geo.st === "tag" ? tag(iso(n[0].t)) : geo.st === "woche" ? tr`Woche um ${tag(iso(n[0].t))}` : `${T(MONATE[new Date(n[0].t).getUTCMonth()])} ${new Date(n[0].t).getUTCFullYear()}`;
    zeichne(ablese, html`<span class="leise-text">${wann}</span> <b>${n.map((p) => (p.p.text || zahl(p.v))).join("/")}${n[0].p.text ? "" : einheit(q.einheit)}</b> <span class="leise-text">${n[0].n > 1 ? tr`${n[0].n} Werte` : ""}${n[0].geraet ? ` ${n[0].geraet}` : ""}${n[0].p.hinweis ? ` ${n[0].p.hinweis}` : ""}</span>`);
  }
  const px = (ev, ziel) => ev.clientX - ziel.getBoundingClientRect().left;
  haupt.addEventListener("pointerdown", (ev) => { if (ev.button) return; z.zug = { art: "zoom", x0: px(ev, haupt) }; haupt.setPointerCapture(ev.pointerId); });
  haupt.addEventListener("pointermove", (ev) => {
    if (!geo) return;
    const x = klemme(px(ev, haupt), geo.l, geo.rechts);
    if (z.zug?.art === "zoom" && Math.abs(x - z.zug.x0) > 4) { const a = haupt.querySelector(".gv-auswahl"); a.setAttribute("x", Math.min(x, z.zug.x0)); a.setAttribute("width", Math.abs(x - z.zug.x0)); }
    zeigen(geo.t(x));
  });
  haupt.addEventListener("pointerup", (ev) => { const zug = z.zug, x = klemme(px(ev, haupt), geo.l, geo.rechts); z.zug = null; if (zug && Math.abs(x - zug.x0) > 12) { const [a, b] = [geo.t(Math.min(x, zug.x0)), geo.t(Math.max(x, zug.x0))]; setze(a, b); malen(); } });
  haupt.addEventListener("pointercancel", () => { z.zug = null; malen(); });
  haupt.addEventListener("pointerleave", () => { if (!z.zug) zeigen(null); });
  haupt.addEventListener("dblclick", () => { setze(...grenzen()); malen(); });
  haupt.addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    ev.preventDefault();
    const ps = geo.reihen[0].ps.filter((p) => p.t >= z.von && p.t <= z.bis);
    if (!ps.length) return;
    const i = z.zeiger == null ? ps.length : ps.findIndex((p) => p.t === z.zeiger);
    zeigen(ps[klemme(i + (ev.key === "ArrowLeft" ? -1 : 1), 0, ps.length - 1)].t);
  });
  band.addEventListener("pointerdown", (ev) => { const g = ev.target.dataset?.griff, t = band.geo.t(px(ev, band)); z.zug = { art: "band", griff: g || "neu", t0: t, von: z.von, bis: z.bis }; band.setPointerCapture(ev.pointerId); });
  band.addEventListener("pointermove", (ev) => {
    if (z.zug?.art !== "band") return;
    const t = band.geo.t(px(ev, band)), { griff, t0, von, bis } = z.zug, [g0, g1] = grenzen();
    if (griff === "mitte") { const s = klemme(t - t0, g0 - von, g1 - bis); z.von = von + s; z.bis = bis + s; }
    else if (griff === "von") setze(Math.min(t, bis - 14 * TAG), bis);
    else if (griff === "bis") setze(von, Math.max(t, von + 14 * TAG));
    else setze(Math.min(t, t0), Math.max(t, t0));
    malen();
  });
  band.addEventListener("pointerup", () => { z.zug = null; });
  band.addEventListener("pointercancel", () => { z.zug = null; });
  const spanne = (m) => { const [g0, g1] = grenzen(); setze(m ? g1 - m * 30.4 * TAG : g0, g1); };
  el.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.spanne) spanne(Number(b.dataset.spanne)); else if (b.dataset.stufe) z.stufe = b.dataset.stufe; else if ("ereignisse" in b.dataset) z.ereignisse = !z.ereignisse; else return;
    malen();
  });
  const beob = new ResizeObserver(() => { if (q && Math.abs(haupt.clientWidth - breite) > 2) malen(); });
  beob.observe(haupt);
  return { zeige(key, monate = 0) { q = holen(key); if (!q) return; z.key = key; spanne(monate); malen(true); }, neu: () => q && malen(), ende: () => beob.disconnect() };
}

// ---------------------------------------------------------------- Kalender: jeder Tag ein Feld
export function kalender(el, { reihen, geraete, ereignisse }) {
  const arten = ["schritte", "schlaf", "schlafpuls", "ruhepuls"].filter((k) => reihen[k]);
  if (!arten.length) return;
  const z = { art: arten[0], jahr: null, tag: null }, g = (k) => geraete.find((x) => x.key === k), je = {};
  for (const [k, ps] of Object.entries(reihen)) je[k] = new Map(ps.map((p) => [p[0].slice(0, 10), p]));
  const druck = new Map();
  (reihen.rr_sys || []).forEach((p, i) => { const t = p[0].slice(0, 10); (druck.get(t) || druck.set(t, []).get(t)).push(tr`${p[0].slice(11)} Uhr: ${zahl(p[1])}/${zahl(reihen.rr_dia[i][1])}`); });
  const jahre = (k) => [...new Set(reihen[k].map((p) => p[0].slice(0, 4)))];
  function malen() {
    const js = jahre(z.art);
    if (!js.includes(z.jahr)) z.jahr = js.at(-1);
    const alle = reihen[z.art].map((p) => p[1]).sort((a, b) => a - b), q = [0.2, 0.4, 0.6, 0.8].map((f) => alle[Math.floor(alle.length * f)]), stufe = (v) => q.filter((x) => v >= x).length;
    const j = Number(z.jahr), start = Date.UTC(j, 0, 1), ende = Date.UTC(j, 11, 31), vor = (new Date(start).getUTCDay() + 6) % 7, felder = [], G = g(z.art), im = reihen[z.art].filter((p) => p[0].startsWith(z.jahr));
    for (let t = start, i = vor; t <= ende; t += TAG, i++) { const d = iso(t), w = je[z.art].get(d); felder.push(html`<rect class="gk-feld ${w ? `s${stufe(w[1])}` : "leer"} ${d === z.tag ? "an" : ""}" data-tag="${d}" x="${30 + Math.floor(i / 7) * 18}" y="${20 + (i % 7) * 18}" width="15" height="15" rx="3.5" data-tipp="${tag(d)}: ${w ? gwert(G, w[1]) : "keine Daten"}"/>`); }
    const best = im.reduce((a, p) => (!a || p[1] > a[1] ? p : a), null);
    zeichne(el, html`<div class="panelkopf"><h2>Tag für Tag</h2><div class="gs-seg">${arten.map((k) => html`<button type="button" data-art="${k}" aria-pressed="${String(k === z.art)}">${{ schritte: "Schritte", schlaf: "Schlaf", schlafpuls: "Puls im Schlaf", ruhepuls: "Ruhepuls", hrv: "Variabilität" }[k]}</button>`)}</div></div>
      <div class="gk-jahre">${js.map((x) => html`<button type="button" class="gk-jahr" data-jahr="${x}" aria-pressed="${String(x === z.jahr)}">${x}</button>`)}</div>
      <div class="gs-rahmen"><svg class="gk" viewBox="0 0 990 150" role="img" aria-label="${G.name} ${z.jahr}, ein Feld je Tag">${MONATE.map((m, i) => html`<text class="gs-t" x="${30 + Math.floor(((Date.UTC(j, i, 1) - start) / TAG + vor) / 7 + 0.99) * 18}" y="12">${m}</text>`)}${["Mo", "Mi", "Fr"].map((n, i) => html`<text class="gs-t" x="24" y="${32 + i * 36}" text-anchor="end">${n}</text>`)}${felder}</svg></div>
      <div class="gk-fuss"><span class="gk-leg leise-text klein">weniger ${[0, 1, 2, 3, 4].map((s) => html`<i class="gk-k s${s}"></i>`)} mehr</span>
        <span class="klein">${z.jahr}: Median <b class="zahlen">${gwert(G, median(im.map((p) => p[1])))}</b> an ${im.length} Tagen${best ? html`, Höchstwert <button type="button" class="linkknopf" data-tag="${best[0].slice(0, 10)}">${gwert(G, best[1])} am ${tag(best[0])}</button>` : ""}</span></div>
      <div class="gk-tag" aria-live="polite">${z.tag ? tageskarte() : html`<span class="leise-text klein">Klick auf einen Tag zeigt alles, was an ihm gemessen wurde.</span>`}</div>`);
  }
  function tageskarte() {
    const w = Object.keys(je).filter((k) => !["rr_sys", "rr_dia", "puls"].includes(k) && je[k].has(z.tag)), ev = ereignisse.filter((e) => e.iso === z.tag), d = druck.get(z.tag);
    return html`<b>${new Date(tMs(z.tag)).toLocaleDateString(DATUM, { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}</b>
      <div class="gk-werte">${w.map((k) => html`<div><span class="leise-text klein">${g(k).name}</span><b class="zahlen">${gwert(g(k), je[k].get(z.tag)[1])}</b><span class="leise-text klein">${je[k].get(z.tag)[2]}</span></div>`)}${d ? html`<div><span class="leise-text klein">Blutdruck</span><b class="zahlen">${d.length === 1 ? d[0] : tr`${d.length} Messungen`}</b>${d.length > 1 ? html`<span class="leise-text klein">${d.slice(0, 6).join(", ")}</span>` : ""}</div>` : ""}
      ${ev.map((e) => html`<div><span class="leise-text klein">Ereignis</span><b>${e.titel}</b></div>`)}${!w.length && !d && !ev.length ? html`<span class="leise-text">An diesem Tag wurde nichts aufgezeichnet.</span>` : ""}</div>`;
  }
  el.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tag], [data-art], [data-jahr]");
    if (!b) return;
    if (b.dataset.tag) z.tag = z.tag === b.dataset.tag && b.tagName !== "BUTTON" ? null : b.dataset.tag;
    if (b.dataset.art) z.art = b.dataset.art;
    if (b.dataset.jahr) { z.jahr = b.dataset.jahr; z.tag = null; }
    malen();
  });
  malen();
}

// ---------------------------------------------------------------- Blutdruckbild: jede Messung ein Punkt
export function druckbild(el, reihen) {
  const ms = reihen.rr_sys.map((p, i) => ({ z: p[0], s: p[1], d: reihen.rr_dia[i][1], h: Number(p[0].slice(11, 13)) })), jahre = [...new Set(ms.map((m) => m.z.slice(0, 4)))];
  const ZEITEN = [["alle", "Ganzer Tag", () => true], ["morgen", "Morgens", (h) => h >= 4 && h < 11], ["tag", "Tagsüber", (h) => h >= 11 && h < 18], ["abend", "Abends", (h) => h >= 18 || h < 4]];
  const w = { jahr: "alle", zeit: "alle" }, x = (d) => 44 + ((d - 50) / 55) * 400, y = (s) => 14 + (1 - (s - 80) / 100) * 300;
  function malen() {
    const passt = ms.filter((m) => (w.jahr === "alle" || m.z.startsWith(w.jahr)) && ZEITEN.find((t) => t[0] === w.zeit)[2](m.h)), ueber = passt.filter((m) => m.s >= 135 || m.d >= 85).length;
    const ms_ = passt.length ? [median(passt.map((m) => m.s)), median(passt.map((m) => m.d))] : null;
    el.querySelectorAll("[data-jahr]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.jahr === w.jahr));
    el.querySelectorAll("[data-zeit]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.zeit === w.zeit));
    el.querySelectorAll(".gd-p").forEach((p, i) => p.classList.toggle("aus", !passt.includes(ms[i])));
    const k = el.querySelector(".gd-mitte");
    k.style.opacity = ms_ ? 1 : 0;
    if (ms_) k.style.transform = `translate(${x(ms_[1])}px, ${y(ms_[0])}px)`;
    zeichne(el.querySelector(".gd-text"), passt.length ? html`<b class="gd-gross zahlen">${zahl(ms_[0])}/${zahl(ms_[1])}</b><span>Median aus ${passt.length} ${T(passt.length === 1 ? "Messung" : "Messungen", "anzahl")}</span>
      <div class="gd-balken" role="img" aria-label="${ueber} von ${passt.length} über dem Richtwert"><i style="width:${(100 * (passt.length - ueber)) / passt.length}%"></i></div><span class="klein">${passt.length - ueber} unter 135/85, <b>${ueber} darüber</b> (${Math.round((100 * ueber) / passt.length)} %)</span>
      ${passt.length < 12 ? html`<span class="klein leise-text">Wenige Messungen, also nur ein grober Eindruck.</span>` : ""}` : html`<span class="leise-text">Keine Messung in dieser Auswahl.</span>`);
  }
  zeichne(el, html`<div class="panelkopf"><h2>Blutdruckbild</h2><span class="leise-text klein">jede Messung zu Hause ein Punkt</span></div>
    <div class="gs-seg">${[["alle", "Alle Jahre"], ...jahre.map((j) => [j, j])].map(([k, n]) => html`<button type="button" data-jahr="${k}">${n}</button>`)}</div><div class="gs-seg">${ZEITEN.map(([k, n]) => html`<button type="button" data-zeit="${k}">${n}</button>`)}</div>
    <div class="gd"><svg viewBox="0 0 460 350" role="img" aria-label="Streubild der Blutdruckmessungen, Richtwert 135 zu 85">
      <rect class="gd-zone" x="44" y="${y(135)}" width="${x(85) - 44}" height="${314 - y(135)}" rx="4"/><text class="gs-t" x="50" y="308">unter 135/85</text>
      ${[80, 100, 120, 140, 160, 180].map((v) => html`<line class="gs-linie" x1="44" x2="444" y1="${y(v)}" y2="${y(v)}"/><text class="gs-t" x="38" y="${y(v) + 4}" text-anchor="end">${v}</text>`)}${[50, 60, 70, 80, 90, 100].map((v) => html`<text class="gs-t" x="${x(v)}" y="330" text-anchor="middle">${v}</text>`)}
      <text class="gs-t" x="444" y="346" text-anchor="end">diastolisch, mmHg</text><text class="gs-t" x="44" y="9">systolisch, mmHg</text>
      ${ms.map((m) => html`<circle class="gd-p ${m.s >= 135 || m.d >= 85 ? "ueber" : ""}" cx="${x(m.d)}" cy="${y(m.s)}" r="4.5" data-tipp="${tag(m.z)}, ${m.z.slice(11)} Uhr: ${zahl(m.s)}/${zahl(m.d)} mmHg"/>`)}
      <g class="gd-mitte"><circle r="11"/><path d="M-5 0H5M0 -5V5"/></g></svg><div class="gd-text" aria-live="polite"></div></div>`);
  el.addEventListener("click", (ev) => { const b = ev.target.closest("button"); if (!b) return; if (b.dataset.jahr) w.jahr = b.dataset.jahr; if (b.dataset.zeit) w.zeit = b.dataset.zeit; malen(); });
  malen();
}

// ---------------------------------------------------------------- Laborskala: Wert auf seinem Referenzbereich
export function skala(g) {
  const w = g.letzter, lo = w.ref_min, hi = w.ref_max;
  if (w.wert == null || (lo == null && hi == null)) return html`<div class="gl-skala ohne"><span class="leise-text klein">ohne Referenzbereich</span></div>`;
  const von = lo == null ? 0 : lo, bis = hi == null ? Math.max(lo * 2, w.wert * 1.1) : hi, breit = bis - von || 1;
  const a = lo == null ? 0 : 25, b = hi == null ? 100 : 75, ort = klemme(a + ((w.wert - von) / breit) * (b - a), 2, 98);
  return html`<div class="gl-skala" data-tipp="${g.name}: ${wertText(w)}, Referenz ${bereichText(w)}, ${tag(w.zeit)}"><i class="gl-zone" style="left:${a}%;width:${b - a}%"></i><i class="gl-wert ${w.markierung ? "auf" : ""}" style="left:${ort}%"></i></div>`;
}

// ---------------------------------------------------------------- EKG: laufende Kurve auf Millimeterpapier
export function ekg(el, aufnahmen) {
  let i = 0, rahmen = 0, letzte = 0;
  const PX = 110, H = 190, MV = 62;
  function malen() {
    const { daten: d, von } = aufnahmen[i], s = d.uv.length / d.hz, W = Math.round(s * PX), m = median(d.uv);
    const p = d.uv.map((v, n) => `${n ? "L" : "M"}${((n / d.hz) * PX).toFixed(1)} ${klemme(H * 0.6 - ((v - m) / 1000) * MV, 3, H - 3).toFixed(1)}`).join("");
    zeichne(el, html`<div class="ge-kopf"><b>EKG vom ${tag(von)}</b>${aufnahmen.length > 1 ? html`<div class="gs-seg">${aufnahmen.map((_, n) => html`<button type="button" data-nr="${n}" aria-pressed="${String(n === i)}">Aufnahme ${n + 1}</button>`)}</div>` : ""}<button type="button" class="knopf mini ge-start">▶ Abspielen</button></div>
      <div class="ge-rolle" tabindex="0" aria-label="EKG-Kurve, seitlich verschiebbar"><svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="EKG-Kurve, ${Math.round(s)} Sekunden"><defs><pattern id="ge-k" width="${PX / 25}" height="${MV / 10}" patternUnits="userSpaceOnUse"><path d="M${PX / 25} 0H0V${MV / 10}" class="ge-fein"/></pattern><pattern id="ge-g" width="${PX / 5}" height="${MV / 2}" patternUnits="userSpaceOnUse"><path d="M${PX / 5} 0H0V${MV / 2}" class="ge-grob"/></pattern></defs>
        <rect width="${W}" height="${H}" fill="url(#ge-k)"/><rect width="${W}" height="${H}" fill="url(#ge-g)"/><path class="ge-kurve" d="${p}"/>${Array.from({ length: Math.floor(s / 5) }, (_, n) => html`<text class="gs-t" x="${(n + 1) * 5 * PX + 3}" y="${H - 5}">${(n + 1) * 5} s</text>`)}</svg></div>
      <div class="klein leise-text">${aufnahmen[i].status}, laut Apple Watch. Eine Ableitung, kein ärztliches EKG. Ein grosses Kästchen entspricht 0,2 Sekunden und 0,5 Millivolt.</div>`);
  }
  const halt = () => { cancelAnimationFrame(rahmen); rahmen = 0; const b = el.querySelector(".ge-start"); if (b) b.textContent = T("▶ Abspielen"); };
  const klick = (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.nr) { halt(); i = Number(b.dataset.nr); malen(); return; }
    if (!b.classList.contains("ge-start")) return;
    if (rahmen) { halt(); return; }
    const r = el.querySelector(".ge-rolle");
    let ort = r.scrollLeft >= r.scrollWidth - r.clientWidth - 2 ? 0 : r.scrollLeft;
    b.textContent = T("❚❚ Anhalten"); letzte = performance.now();
    const lauf = (t) => { if (!r.isConnected) return; ort += ((t - letzte) / 1000) * PX; letzte = t; r.scrollLeft = ort; if (ort >= r.scrollWidth - r.clientWidth) halt(); else rahmen = requestAnimationFrame(lauf); };
    rahmen = requestAnimationFrame(lauf);
  };
  el.addEventListener("click", klick);
  malen();
}

// ---------------------------------------------------------------- Hörkurve (üblich: links ×, rechts ○, unten = schlechter)
export function hoerkurve(d) {
  const ps = d.punkte, x = (f) => 46 + (Math.log2(f / 250) / 5) * 380, y = (v) => 24 + ((v + 10) / 80) * 220, linie = (n) => ps.filter((p) => p[n] != null).map((p, i) => `${i ? "L" : "M"}${x(p[0])} ${y(p[n])}`).join("");
  return html`<div class="gh"><div class="gs-leg"><span><i class="gh-l">×</i> links</span><span><i class="gh-r">○</i> rechts</span><span class="leise-text">helles Band: bis 25 dB</span></div><svg viewBox="0 0 440 272" role="img" aria-label="Hörkurve: ${ps.map((p) => tr`${p[0]} Hertz links ${p[1]}, rechts ${p[2]} Dezibel`).join("; ")}">
    <rect class="gd-zone" x="46" y="${y(-10)}" width="380" height="${y(25) - y(-10)}"/>${[0, 20, 40, 60].map((v) => html`<line class="gs-linie" x1="46" x2="426" y1="${y(v)}" y2="${y(v)}"/><text class="gs-t" x="40" y="${y(v) + 4}" text-anchor="end">${v}</text>`)}<text class="gs-t" x="46" y="14">dB, weiter unten = lauter nötig</text>
    ${[250, 500, 1000, 2000, 4000, 8000].map((f) => html`<text class="gs-t" x="${x(f)}" y="264" text-anchor="middle">${f >= 1000 ? `${f / 1000} kHz` : `${f} Hz`}</text>`)}<path class="gh-kl" d="${linie(1)}"/><path class="gh-kr" d="${linie(2)}"/>
    ${ps.map((p) => html`<g data-tipp="${p[0]} Hz: links ${p[1]} dB, rechts ${p[2]} dB"><rect x="${x(p[0]) - 12}" y="24" width="24" height="220" fill="transparent"/><path class="gh-x" d="M${x(p[0]) - 5} ${y(p[1]) - 5}l10 10m0 -10l-10 10"/><circle class="gh-o" cx="${x(p[0])}" cy="${y(p[2])}" r="5.5"/></g>`)}</svg></div>`;
}

// ---------------------------------------------------------------- Zeitstrahl aller Ereignisse
const SPUREN = [["diagnose", "Diagnosen"], ["medikament", "Medikamente"], ["eingriff", "Eingriffe"], ["untersuchung", "Untersuchungen"], ["impfung", "Impfungen"], ["labor", "Labor"]];
export function zeitstrahl(el, { eintraege, labor, heute, quelle }) {
  const alle = SPUREN.flatMap(([a]) => (a === "labor" ? labor : (eintraege[a] || []).map((e) => ({ ...e, art: a })))).filter((e) => e.von || e.bis);
  const ende = tMs(heute) + 60 * TAG, start = Math.min(...alle.map((e) => tMs(e.von || e.bis))) - 120 * TAG;
  let wahl = null;
  function malen() {
    const W = Math.max(el.clientWidth - 44, 320), l = W > 640 ? 118 : 12, x = (t) => l + ((t - start) / (ende - start)) * (W - l - 14), lauf = e => ["dauerhaft", "in Behandlung", "aktuell", "Kontrolle fehlt", "Stand offen"].includes(e.status);
    let y = 26; const teile = [];
    for (const [a, name] of SPUREN) {
      const es = alle.filter((e) => e.art === a).sort((p, q) => tMs(p.von || p.bis) - tMs(q.von || q.bis)), zeilen = [];
      const form = es.map((e) => { const p = x(tMs(e.von || e.bis)), q = e.bis && e.von ? x(tMs(e.bis)) : lauf(e) ? x(tMs(heute)) : p; let z = zeilen.findIndex((r) => p > r + 15); if (z < 0) { z = zeilen.length; zeilen.push(0); } zeilen[z] = Math.max(q, p); return { e, p, q, z }; });
      const h = Math.max(1, zeilen.length) * 19 + 14;
      teile.push(html`<rect class="gz-spur" x="0" y="${y}" width="${W}" height="${h - 4}" rx="8"/>${l > 50 ? html`<text class="gz-name" x="10" y="${y + (h - 4) / 2 + 4}">${name}</text>` : ""}${form.map(({ e, p, q, z }) => {
        const mitte = y + 15 + z * 19, titel = e.titel, n = alle.indexOf(e);
        return html`<g class="gz-e ${wahl === n ? "an" : ""}" role="button" tabindex="0" data-n="${n}" aria-label="${tag(e.von || e.bis)}: ${titel}" data-tipp="${tag(e.von || e.bis)}${e.bis && e.von && e.bis !== e.von ? `–${tag(e.bis)}` : ""}: ${titel}">${q - p > 8 ? html`<rect class="gz-balken ${lauf(e) ? "offen" : ""}" x="${p}" y="${mitte - 5}" width="${q - p}" height="10" rx="5"/>` : ""}<circle cx="${p}" cy="${mitte}" r="6"/><circle cx="${p}" cy="${mitte}" r="12" fill="transparent"/></g>`; })}`);
      y += h;
    }
    const jahre = []; for (let j = new Date(start).getUTCFullYear() + 1; j <= new Date(ende).getUTCFullYear(); j++) jahre.push(j);
    const e = wahl == null ? null : alle[wahl];
    zeichne(el, html`<div class="panelkopf"><h2>Deine Geschichte</h2><span class="leise-text klein">Klick auf einen Punkt zeigt Einzelheiten und Quelle</span></div>
      <svg width="${W}" height="${y + 4}" viewBox="0 0 ${W} ${y + 4}" role="group" aria-label="Zeitstrahl">${jahre.map((j, i) => html`<line class="gs-linie" x1="${x(Date.UTC(j, 0, 1))}" x2="${x(Date.UTC(j, 0, 1))}" y1="20" y2="${y}"/>${W > 900 || i % 3 === 0 ? html`<text class="gs-t" x="${x(Date.UTC(j, 0, 1))}" y="13" text-anchor="middle">${j}</text>` : ""}`)}${teile}</svg>
      <div class="gz-detail" aria-live="polite">${!e ? html`<span class="leise-text klein">Kräftige Balken sind abgeschlossen, helle dauern an.</span>`
        : html`<div class="leise-text zahlen">${tag(e.von || e.bis)}${e.bis && e.von && e.bis !== e.von ? `–${tag(e.bis)}` : ""}</div><div><b>${e.titel}</b>${e.status ? html` <span class="leise-text">· ${e.status}</span>` : ""}${e.details ? html`<div class="klein">${e.details}</div>` : ""}<div class="meta">${quelle(e.quelle)}</div></div>`}</div>`);
  }
  const waehle = (ev) => { const g = ev.target.closest("[data-n]"); if (!g) return; const n = Number(g.dataset.n); wahl = wahl === n ? null : n; malen(); el.querySelector(`[data-n="${n}"]`)?.focus({ preventScroll: true }); };
  el.addEventListener("click", waehle);
  el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { if (ev.target.closest("[data-n]")) { ev.preventDefault(); waehle(ev); } } });
  let b = 0; const beob = new ResizeObserver(() => { if (Math.abs(el.clientWidth - b) > 2) { b = el.clientWidth; malen(); } });
  beob.observe(el);
  return { neu: malen, ende: () => beob.disconnect() };
}
