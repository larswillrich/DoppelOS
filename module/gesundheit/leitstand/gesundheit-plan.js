// Gesundheitsplan: Zielringe, Monatskalender, To-do-Karten und Jahresübersicht.
// Inhalte kommen aus /api/gesundheit/plan (gesundheitsplan.py); Klicks speichern dort.
import { html, zeichne, post, melde } from "/app.js";
import { TAG, tag, iso, tMs } from "./gesundheit-basis.js";
import { T, tr, ZAHL } from "/sprache.js";

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const ARTEN = { arzt: ["Arzt", "M8 3v10M3 8h10"], messen: ["Messen", "M2 8.5h3l1.5-4 3 7 1.5-3h3"], geraet: ["Geräte", "M5.5 4.5h5v7h-5zM6.5 4.5l.5-3h2l.5 3M6.5 11.5l.5 3h2l.5-3"], daten: ["Daten", "M8 11V2.5M4.8 5.5L8 2.5l3.2 3M3 10.5v3h10v-3"] };
const zeichen = (art) => html`<i class="gp-z ${art}" aria-hidden="true"><svg viewBox="0 0 16 16"><path d="${ARTEN[art][1]}"/></svg></i>`;
const rhythmus = (i) => { if (!i) return "einmalig"; const n = parseInt(i, 10); return i.endsWith("t") ? (n === 7 ? "jede Woche" : tr`alle ${n} Tage`) : n === 12 ? "jedes Jahr" : tr`alle ${n} Monate`; };

function ring(anteil, mitte, klasse = "") {
  const u = 2 * Math.PI * 42, a = Math.max(0, Math.min(1, anteil));
  return html`<svg class="gp-ring ${klasse}" viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="42"/>${a > 0 ? html`<circle class="voll" cx="50" cy="50" r="42" stroke-dasharray="${(u * a).toFixed(1)} ${u.toFixed(1)}" transform="rotate(-90 50 50)"/>` : ""}<text x="50" y="56" text-anchor="middle">${mitte}</text></svg>`;
}

export function gesundheitsplan({ el, kopf, fehlt }, plan, { geraete, reihen, heute }) {
  if (!plan.punkte.length) { el.remove(); kopf.remove(); fehlt.remove(); return; }
  const h = new Date(heute), z = { jahr: h.getUTCFullYear(), monat: h.getUTCMonth(), tag: null, offen: null, art: null };
  const punkt = (k) => plan.punkte.find((p) => p.schluessel === k), tageBis = (d) => Math.round((tMs(d) - heute) / TAG);
  const wann = (p) => {
    if (p.stand === "erledigt") return tr`erledigt am ${tag(p.erledigt)}`;
    if (p.stand === "ueberfaellig") return tr`fällig seit ${tag(p.ende)}`;
    if (p.stand === "jetzt") return p.dauer > 1 ? tr`läuft bis ${tag(p.ende)}` : "heute";
    const n = tageBis(p.faellig), d = p.dauer > 1 ? tr`${tag(p.faellig)} bis ${tag(p.ende)}` : `${p.intervall || p.fest ? "" : T("bis ", "plan")}${tag(p.faellig)}`;
    return n === 1 ? tr`morgen, ${d}` : n < 32 ? tr`${d}, in ${n} Tagen` : d;
  };
  // Alle Vorkommen mit Start und Ende; spätere Wiederholungen sind Vorschau
  const vorkommen = () => plan.punkte.filter((p) => p.stand !== "erledigt" && (!z.art || p.art === z.art)).flatMap((p) => [[p.faellig, false], ...p.spaeter.map((s) => [s, true])].map(([d, vorschau]) => ({ p, vorschau, a: tMs(d), b: tMs(d) + (p.dauer - 1) * TAG })));

  async function senden(daten, meldung, zurueck) {
    try {
      const fokus = document.activeElement?.dataset?.fokus;
      plan = await post("gesundheit/plan", daten);
      malen();
      if (fokus) el.querySelector(`[data-fokus="${CSS.escape(fokus)}"]`)?.focus({ preventScroll: true });
      if (meldung) melde(meldung, zurueck);
    } catch (e) { melde(tr`Nicht gespeichert: ${e.message}`); }
  }

  const karte = (p) => {
    const n = p.schritte.length, fertig = p.schritte.filter((s) => s.an).length, auf = z.offen === p.schluessel, zu = p.stand === "erledigt";
    return html`<article class="gp-karte ${p.stand} ${auf ? "auf" : ""}" data-punkt="${p.schluessel}">
      <div class="gp-zeile"><button type="button" class="gp-haken" data-fokus="h-${p.schluessel}" data-erledigt="${p.schluessel}" aria-label="${zu ? "Wieder öffnen" : "Als erledigt abhaken"}: ${p.titel}" data-tipp="${zu ? "Wieder öffnen" : "Erledigt"}">${zu ? "✓" : ""}</button>
        <button type="button" class="gp-titel" data-fokus="t-${p.schluessel}" data-auf="${p.schluessel}" aria-expanded="${String(auf)}">${zeichen(p.art)}<span><b>${p.titel}</b><span class="klein gp-wann">${p.stand === "ueberfaellig" ? "▲ " : ""}${wann(p)}</span></span>
          <span class="gp-rechts klein leise-text">${n ? html`<span class="zahlen">${fertig}/${n}</span>` : ""}<span>${rhythmus(p.intervall)}</span></span></button></div>
      ${n && fertig && !zu ? html`<div class="gp-balken"><i style="width:${(100 * fertig) / n}%"></i></div>` : ""}
      ${auf ? html`<div class="gp-innen"><p>${p.warum}</p>${p.soll ? html`<p class="klein"><b class="zahlen">${p.gemessen} von ${p.soll}</b> Messungen in dieser Woche eingelesen.</p>` : ""}
        ${p.schritte.map((s, i) => html`<label class="gp-schritt"><input type="checkbox" data-fokus="s-${p.schluessel}-${i}" data-schritt="${i}" ${s.an ? "checked" : ""} ${zu ? "disabled" : ""}><span>${s.text}</span></label>`)}
        ${zu ? "" : html`<label class="gp-termin klein">${p.fest ? "Dein Termin" : "Vorschlag, eigenen Termin setzen"} <input type="date" data-fokus="d-${p.schluessel}" data-termin value="${p.faellig}"></label>`}
        ${p.verlauf.length ? html`<p class="klein leise-text">Zuletzt erledigt: ${p.verlauf.map((v) => tag(v)).join(", ")}</p>` : ""}</div>` : ""}</article>`;
  };

  function ziele() {
    const s = geraete.schritte?.letzte_90?.median, bw = plan.punkte.find((p) => p.messung === "blutdruck"), schlaf = reihen.schlaf || [], naechte = schlaf.filter((p) => tMs(p[0]) > heute - 7 * TAG).length;
    return html`<div class="gp-ziele">
      ${s ? html`<div>${ring(s / 7000, `${Math.round((100 * s) / 7000)}%`)}<span><b>Schritte</b><span class="zahlen">${Math.round(s).toLocaleString(ZAHL)} von 7'000 am Tag</span><span class="klein leise-text">Median der letzten 90 Tage</span></span></div>` : ""}
      ${bw ? html`<div>${ring(bw.gemessen / bw.soll, bw.gemessen)}<span><b>Blutdruckwoche</b><span class="zahlen">${bw.gemessen} von ${bw.soll} Messungen</span><span class="klein leise-text">${wann(bw)}</span></span></div>` : ""}
      <div>${ring(naechte / 5, naechte)}<span><b>Schlafnächte</b><span class="zahlen">${naechte} von 5 in den letzten 7 Tagen</span><span class="klein leise-text">${schlaf.length ? tr`letzte Nacht mit Daten: ${tag(schlaf.at(-1)[0])}` : "noch keine Daten"}</span></span></div></div>`;
  }

  function kalender(vs) {
    const start = Date.UTC(z.jahr, z.monat, 1), vor = (new Date(start).getUTCDay() + 6) % 7, tage = new Date(Date.UTC(z.jahr, z.monat + 1, 0)).getUTCDate(), felder = [];
    for (let i = 0; i < Math.ceil((vor + tage) / 7) * 7; i++) {
      const t = start + (i - vor) * TAG, im = i >= vor && i < vor + tage, ds = vs.filter((v) => v.a <= t && v.b >= t);
      felder.push(im ? html`<button type="button" class="gp-tag ${t === heute ? "heute" : ""} ${z.tag === t ? "an" : ""}" data-tag="${t}" data-fokus="k-${t}" aria-pressed="${String(z.tag === t)}" aria-label="${tag(iso(t))}${ds.length ? `: ${ds.map((v) => v.p.titel).join(", ")}` : ""}"><span class="zahlen">${new Date(t).getUTCDate()}</span>
        <span class="gp-marken">${ds.filter((v) => v.p.dauer === 1).slice(0, 3).map((v) => html`<span class="${v.vorschau ? "vorschau" : ""}" data-tipp="${v.p.titel}">${zeichen(v.p.art)}</span>`)}</span>
        ${ds.filter((v) => v.p.dauer > 1).map((v) => html`<i class="gp-woche ${v.p.art} ${v.a === t || i % 7 === 0 ? "links" : ""} ${v.b === t || i % 7 === 6 ? "rechts" : ""} ${v.vorschau ? "vorschau" : ""}" data-tipp="${v.p.titel}">${v.a === t || (i % 7 === 0 && v.a < t) ? v.p.titel : ""}</i>`)}</button>` : html`<span></span>`);
    }
    const gew = z.tag == null ? [] : vs.filter((v) => v.a <= z.tag && v.b >= z.tag);
    return html`<div class="gp-kal"><div class="gp-kopf"><b>${MONATE[z.monat]} ${z.jahr}</b><span><button type="button" class="knopf mini leise" data-blaettern="0" data-fokus="b0">Heute</button><button type="button" class="knopf mini leise" data-blaettern="-1" data-fokus="b-" aria-label="Monat zurück">‹</button><button type="button" class="knopf mini leise" data-blaettern="1" data-fokus="b+" aria-label="Monat vor">›</button></span></div>
      <div class="gp-gitter gp-wt klein leise-text" aria-hidden="true">${["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((w) => html`<span>${w}</span>`)}</div><div class="gp-gitter">${felder}</div>
      <div class="gp-dann" aria-live="polite">${z.tag == null ? html`<span class="klein leise-text">Klick auf einen Tag zeigt, was ansteht. Blasse Zeichen sind spätere Wiederholungen.</span>` : html`<b class="klein">${tag(iso(z.tag))}</b>${gew.length ? gew.map((v) => html`<button type="button" class="linkknopf" data-auf="${v.p.schluessel}">${zeichen(v.p.art)} ${v.p.titel}</button>`) : html`<span class="klein leise-text">Nichts geplant.</span>`}`}</div></div>`;
  }

  function jahr(vs) {
    return html`<div class="gp-jahr">${Array.from({ length: 12 }, (_, i) => {
      const m = h.getUTCMonth() + i, a = Date.UTC(h.getUTCFullYear(), m, 1), b = Date.UTC(h.getUTCFullYear(), m + 1, 1), d = new Date(a), an = d.getUTCFullYear() === z.jahr && d.getUTCMonth() === z.monat;
      const im = vs.filter((v) => v.p.intervall !== "7t" && v.a >= a && v.a < b);
      return html`<button type="button" class="gp-monat ${an ? "an" : ""}" data-monat="${a}" data-fokus="m-${a}" aria-pressed="${String(an)}" aria-label="${MONATE[d.getUTCMonth()]} ${d.getUTCFullYear()}: ${im.map((v) => v.p.titel).join(", ") || "nichts geplant"}"><span class="klein">${T(MONATE[d.getUTCMonth()].slice(0, 3))}${d.getUTCMonth() === 0 ? ` ${d.getUTCFullYear()}` : ""}</span><span>${im.map((v) => html`<span class="${v.vorschau ? "vorschau" : ""}" data-tipp="${tag(iso(v.a))}: ${v.p.titel}">${zeichen(v.p.art)}</span>`)}</span></button>`; })}</div>`;
  }

  function malen() {
    const vs = vorkommen(), sicht = plan.punkte.filter((p) => !z.art || p.art === z.art), gruppe = (...s) => sicht.filter((p) => s.includes(p.stand));
    const naechst = gruppe("jetzt", "bald"), ueber = gruppe("ueberfaellig"), spaet = gruppe("spaeter"), fertig = gruppe("erledigt");
    zeichne(el, html`<div class="panelkopf"><h2>Dein Plan</h2><div class="gs-seg">${[[null, "Alles"], ...Object.entries(ARTEN).map(([k, [n]]) => [k, n])].map(([k, n]) => html`<button type="button" data-art="${k || ""}" data-fokus="a-${k}" aria-pressed="${String(z.art === k)}">${n}</button>`)}</div></div>
      ${ziele()}
      <div class="gp-zwei">${kalender(vs)}<div class="gp-liste">
        ${ueber.length ? html`<h3 class="krit-schrift">Überfällig</h3>${ueber.map(karte)}` : ""}${naechst.length ? html`<h3>Als Nächstes</h3>${naechst.map(karte)}` : ""}${spaet.length ? html`<h3>Später</h3>${spaet.map(karte)}` : ""}
        ${fertig.length ? html`<h3>Erledigt</h3>${fertig.map(karte)}` : ""}${sicht.length ? "" : html`<p class="leer">Nichts geplant.</p>`}</div></div>
      <div><h3>Die nächsten 12 Monate</h3>${jahr(vs)}</div>`);
    const offen = plan.punkte.filter((p) => p.stand !== "erledigt"), n = offen.find((p) => p.stand === "jetzt") || offen.find((p) => p.stand === "bald") || offen[0], u = offen.filter((p) => p.stand === "ueberfaellig").length;
    kopf.hidden = !n;
    if (n) { kopf.dataset.auf = n.schluessel; zeichne(kopf, html`${zeichen(n.art)}<span><span class="klein leise-text">Als Nächstes</span><b>${n.titel}</b></span><span class="gp-wann">${wann(n)}</span>${u ? html`<span class="gp-ueber">▲ ${u} überfällig</span>` : ""}<span class="gp-pfeil" aria-hidden="true">Zum Plan</span>`); }
    const lueck = offen.flatMap((p) => p.fehlt.map((f) => ({ ...f, p })));
    zeichne(fehlt, lueck.map((f) => html`<button type="button" data-auf="${f.p.schluessel}"><b>${f.titel}</b><span class="klein">${f.text}</span><span class="klein leise-text">Geplant: ${f.p.titel}, ${tag(f.p.faellig)}</span></button>`));
  }

  function aufklappen(k, hin) {
    z.offen = z.offen === k && !hin ? null : k;
    if (hin) z.art = null;
    malen();
    const ziel = el.querySelector(`[data-punkt="${CSS.escape(k)}"]`);
    if (hin && ziel) { ziel.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" }); ziel.querySelector(".gp-titel").focus({ preventScroll: true }); }
    else el.querySelector(`[data-fokus="t-${CSS.escape(k)}"]`)?.focus({ preventScroll: true });
  }
  kopf.addEventListener("click", () => aufklappen(kopf.dataset.auf, true));
  fehlt.addEventListener("click", (ev) => { const b = ev.target.closest("[data-auf]"); if (b) aufklappen(b.dataset.auf, true); });
  el.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const s = b.dataset;
    if (s.auf) return aufklappen(s.auf, !b.classList.contains("gp-titel"));
    if (s.erledigt) {
      const p = punkt(s.erledigt), zurueck = () => senden({ schluessel: p.schluessel, was: "zurueck" }, "Wieder offen.");
      if (p.stand === "erledigt") return zurueck();
      return senden({ schluessel: p.schluessel, was: "erledigt" }, null).then(() => { const q = punkt(p.schluessel); melde(p.intervall ? tr`Erledigt. Nächstes Mal am ${tag(q.faellig)}.` : "Erledigt.", zurueck); });
    }
    if (s.tag) z.tag = z.tag === Number(s.tag) ? null : Number(s.tag);
    else if ("art" in s) z.art = s.art || null;
    else if (s.monat) { const d = new Date(Number(s.monat)); z.jahr = d.getUTCFullYear(); z.monat = d.getUTCMonth(); z.tag = null; }
    else if (s.blaettern) { const n = Number(s.blaettern), d = n ? new Date(Date.UTC(z.jahr, z.monat + n, 1)) : h; z.jahr = d.getUTCFullYear(); z.monat = d.getUTCMonth(); z.tag = n ? null : heute; }
    else return;
    const f = s.fokus;
    malen();
    if (f) el.querySelector(`[data-fokus="${CSS.escape(f)}"]`)?.focus({ preventScroll: true });
  });
  el.addEventListener("change", (ev) => {
    const k = ev.target.closest("[data-punkt]")?.dataset.punkt;
    if (!k) return;
    if ("schritt" in ev.target.dataset) senden({ schluessel: k, was: "schritt", schritt: punkt(k).schritte[Number(ev.target.dataset.schritt)].text, an: ev.target.checked });
    else if ("termin" in ev.target.dataset && ev.target.value >= "2020" && ev.target.value.length === 10) senden({ schluessel: k, was: "termin", datum: ev.target.value }, tr`Termin gesetzt: ${tag(ev.target.value)}.`);
  });
  malen();
}
