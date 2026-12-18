// Gesundheit: der Zwilling als Figur, dazu Verlauf, Kalender, Blutdruckbild, Laborskalen, Zeitstrahl und Akte.
// Daten: /api/gesundheit/uebersicht und /reihen (gesundheit.py, eigene lokale Datenbank). Die Seite liest nur.
import { api, html, zeichne, aktuell, datum, dokLink } from "/app.js";
import { TAG, zahl, tag, tMs, median, wertText, bereichText, marke, gwert, einheit, buendeln, BEREICHE, lage, figur } from "./gesundheit-basis.js";
import { gesundheitsplan } from "./gesundheit-plan.js";
import { signalnetz } from "./gesundheit-signale.js";
import { koerperbild } from "./gesundheit-koerper.js";
import { funke, verlaufsforscher, kalender, druckbild, skala, ekg, hoerkurve, zeitstrahl } from "./gesundheit-diagramme.js";
import { T, tr, ZAHL } from "/sprache.js";

const NEBEN = new Set(["hrv", "spo2", "atem", "schlaf_tief", "schlaf_rem", "koerperfett", "magermasse", "temp"]);     // wenig aussagekräftig: eingeklappt
const merke = { bereich: "herz", reihe: "druck" };     // bleibt bis zum Neuladen der Seite

export async function seiteGesundheit(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Gesundheitsdaten …</div>`);
  const [d, roh, plan, signale] = await Promise.all([api("gesundheit/uebersicht"), api("gesundheit/reihen"), api("gesundheit/plan"), api("gesundheit/signale").catch(() => null)]);      // ohne Signaldaten: Netz fehlt
  if (!aktuell(t)) return;
  if (!d.verfuegbar) {
    zeichne(main, html`<div class="seite"><div class="seitenkopf"><h1>Gesundheit</h1></div><p class="leer">Auf diesem Mac liegt noch keine Gesundheitsdatenbank. Befunde lädt <code>module/gesundheit/gesundheit.py --einlesen</code>.</p></div>`);
    return;
  }
  const ohneLabor = d.ohne_labor || [d.gruppen[0]];      // Gruppen, die keine Laborwerte sind
  const heute = tMs(d.heute), geraet = Object.fromEntries(d.geraete.map((g) => [g.key, g])), labor = Object.fromEntries(d.messgroessen.map((g) => [g.key, g]));
  const punkte = Object.fromEntries(Object.entries(roh).map(([k, ps]) => [k, ps.map(([z, v, g]) => ({ t: tMs(z), v, geraet: g, zeit: z }))]));
  const quelle = (id, text) => {
    const s = d.quellen[id];
    if (!s) return "";
    const titel = text || s.titel, selbst = s.geprueft === "selbstangabe" ? html` <span class="leise-text">(eigene Angabe)</span>` : "";
    if (s.lokal) return /\.\w+$/.test(s.lokal) ? html`<a href="/modul-datei/gesundheit?name=${encodeURIComponent(s.lokal)}" target="_blank" rel="noopener noreferrer">${titel} ↗</a>` : html`<span class="leise-text">${titel}</span>`;
    if (!s.url && !s.pfad && s.geprueft === "selbstangabe") return html`<span class="leise-text">${titel}</span>`;      // über den MCP-Server erfasst
    if (!s.url && !s.pfad) return html`<span class="leise-text">${titel}, Export vom ${tag(s.datum)}</span>`;
    return html`${s.url ? html`<a href="${s.url}" target="_blank" rel="noopener noreferrer">${titel} ↗</a>` : dokLink(s.pfad, titel)}${selbst}`;
  };
  const von = (e) => (e.von ? `${datum(e.von)}${e.bis && e.bis !== e.von ? `–${datum(e.bis)}` : ""}` : e.bis ? tr`bis ${datum(e.bis)}` : "ohne Datum");
  const eintrag = (e) => (html`<div class="gs-eintrag"><div class="zahlen leise-text">${von(e)}</div><div><div><b>${e.titel}</b>${e.status ? html` <span class="leise-text">· ${e.status}</span>` : ""}</div>
      ${e.gueltig_bis ? html`<div class="klein ${e.abgelaufen ? "krit-schrift" : ""}">${e.abgelaufen ? "▲ Rezept abgelaufen am" : "Rezept gültig bis"} ${datum(e.gueltig_bis)}</div>` : ""}${e.details ? html`<div class="klein">${e.details}</div>` : ""}<div class="meta">${quelle(e.quelle)}</div></div></div>`);

  // Reihen für den Verlauf: «druck» sind zwei Linien, «l:…» kommt aus Befunden, alles andere vom Gerät.
  const holen = (key) => {
    if (key === "druck") return punkte.rr_sys && { titel: "Blutdruck zu Hause", einheit: "mmHg", reihen: [["rr_sys", "systolisch"], ["rr_dia", "diastolisch"]].map(([k, name]) => ({ name, punkte: punkte[k], grenze: geraet[k].grenze })) };
    if (key.startsWith("l:")) {
      const g = labor[key.slice(2)], ps = g?.werte.filter((w) => w.wert != null).map((w) => ({ t: tMs(w.zeit), v: w.wert, markierung: w.markierung, text: wertText(w), hinweis: `${w.markierung ? `${T(w.markierung)}, ` : ""}${bereichText(w) ? tr`Referenz ${bereichText(w)}` : T("ohne Referenz")}. ${d.quellen[w.quelle].titel}` }));
      return ps?.length ? { titel: tr`${g.name} (Befunde)`, einheit: g.einheit, roh: true, reihen: [{ name: g.name, punkte: ps, ref: g.letzter.ref_min != null || g.letzter.ref_max != null ? [g.letzter.ref_min, g.letzter.ref_max] : null }] } : null;
    }
    return punkte[key] && { titel: geraet[key].name, einheit: geraet[key].einheit, reihen: [{ name: geraet[key].name, punkte: punkte[key], grenze: geraet[key].grenze }] };
  };
  const laborReihen = d.messgroessen.filter((g) => new Set(g.werte.filter((w) => w.wert != null).map((w) => w.zeit.slice(0, 10))).size > 1);
  const ereignisse = ["medikament", "eingriff", "diagnose"].flatMap((a) => (d.eintraege[a] || []).filter((e) => /^\d{4}-\d\d-\d\d$/.test(e.von || "")).map((e) => ({ t: tMs(e.von), iso: e.von, titel: e.titel })));

  // Kacheln: letzte 90 Tage, sonst der letzte Monat mit Daten; Vergleich mit demselben Zeitraum ein Jahr davor
  const kachel = (key, titel, farbe, k2) => {
    const g = geraet[key], ps = punkte[key];
    if (!g) return "";
    const ende = g.letzte_90 ? heute : tMs(g.letzte), im = (a, b, xs = ps) => xs.filter((p) => p.t > a && p.t <= b).map((p) => p.v), spanne = 90 * TAG;
    const jetzt = im(ende - spanne, ende), frueher = im(ende - 365 * TAG - spanne, ende - 365 * TAG), m = median(jetzt), alt = frueher.length >= 5 ? median(frueher) : null;
    const altText = alt == null ? "" : key === "schritte" ? Math.round(alt).toLocaleString(ZAHL) : k2 ? `${zahl(alt)}/${zahl(median(im(ende - 365 * TAG - spanne, ende - 365 * TAG, punkte[k2])))}` : zahl(alt);
    const wert = key === "schritte" ? Math.round(m).toLocaleString(ZAHL) : k2 ? `${zahl(m)}/${zahl(median(im(ende - spanne, ende, punkte[k2])))}` : zahl(m);
    return html`<button type="button" class="kachel gs-kachel" style="--k:${farbe}" data-reihe="${k2 ? "druck" : key}"><span class="titel">${titel}</span><span class="wert">${wert}<small>${einheit(g.einheit)}</small></span>
      <span class="fuss">${g.letzte_90 ? "letzte 90 Tage" : tr`bis ${tag(g.letzte)}`}${altText ? tr`, ein Jahr davor ${altText}` : ""}</span>${funke(buendeln(ps.filter((p) => p.t > ende - 730 * TAG), "monat"))}</button>`;
  };

  zeichne(main, html`<div class="seite gs">
    <div class="seitenkopf"><h1>Gesundheit</h1>
      <span class="leise-text">${(d.anzahl.messwerte + d.anzahl.geraetewerte).toLocaleString(ZAHL)} Werte aus Befunden und Geräten, letztes Labor am ${datum(d.letztes_labor)}. Die Datenbank liegt nur auf diesem Mac, ihre Sicherung im Drive ist verschlüsselt.</span></div>
    <button type="button" class="gp-naechstes" id="gp-naechstes" hidden></button>
    <section class="panel gs-zwilling"><div id="gs-figur"></div><div id="gs-bereich" aria-live="polite"></div></section>
    <section class="panel" id="gs-koerper"></section>
    <section class="panel" id="gs-plan"></section>
    <section class="panel" id="gs-signale"></section>
    <div class="kacheln gs-kacheln">${kachel("rr_sys", "Blutdruck", "#ff2d55", "rr_dia")}${kachel("puls", "Puls", "#ff375f")}${kachel("schritte", "Schritte pro Tag", "#34c759")}${kachel("schlaf", "Schlaf", "#5856d6")}${kachel("gewicht", "Gewicht", "#ff9500")}${kachel("vo2max", "Ausdauer (VO₂max)", "#30b0c7")}</div>
    <div class="gp-fehlt" id="gp-fehlt"></div>
    <section class="panel" id="gs-verlauf"><div class="panelkopf"><h2>Verlauf</h2><label class="gs-wahl"><span class="klein leise-text">Anderer Wert</span><select id="gs-reihe" aria-label="Wert für den Verlauf">
        <optgroup label="Von deinen Geräten">${punkte.rr_sys ? html`<option value="druck">Blutdruck zu Hause</option>` : ""}${d.geraete.filter((g) => !g.key.startsWith("rr_") && !NEBEN.has(g.key)).map((g) => html`<option value="${g.key}">${g.name}</option>`)}</optgroup>
        ${d.gruppen.map((n) => { const gs = laborReihen.filter((g) => g.gruppe === n); return gs.length ? html`<optgroup label="${n}">${gs.map((g) => html`<option value="l:${g.key}">${g.name}</option>`)}</optgroup>` : ""; })}<optgroup label="Wenig aussagekräftig">${d.geraete.filter((g) => NEBEN.has(g.key)).map((g) => html`<option value="${g.key}">${g.name}</option>`)}</optgroup></select></label></div><div id="gs-forscher"></div></section>
    <section class="panel" id="gs-kalender"></section>
    <div class="gs-zwei"><section class="panel" id="gs-druck"></section>
      <section class="panel" id="gs-labor"><div class="panelkopf"><h2>Labor auf einen Blick</h2><span class="leise-text klein">letzte Messung je Wert, Klick zeigt den Verlauf</span></div>
        <div class="gl-steuer"><input type="search" id="gl-suche" placeholder="Wert suchen, z.B. Ferritin" aria-label="Laborwert suchen"><select id="gl-gruppe" aria-label="Gruppe"><option value="auf">Zuletzt auffällig</option><option value="">Alle Werte</option>${d.gruppen.filter((n) => !ohneLabor.includes(n)).map((n) => html`<option value="${n}">${n}</option>`)}</select></div>
        <div class="gl-liste" id="gl-liste"></div></section></div>
    <section class="panel" id="gs-strahl"></section>
    <section class="panel" id="gs-akte"></section>
    <p class="leise-text klein">Die Seite zeigt, was in deinen Unterlagen und Geräten steht. Sie stellt keine Diagnosen und ersetzt keine ärztliche Beurteilung. «Unauffällig» heisst nur: In den Daten steht nichts Auffälliges. Referenzbereiche unterscheiden sich je nach Labor.</p>
  </div>`);
  const $ = (s) => main.querySelector(s);

  // ---- Figur und Bereich
  const kurve = (g) => html`<button type="button" class="gb-kurve" data-reihe="${g.key === "rr_sys" ? "druck" : g.key}"><span class="klein">${g.key === "rr_sys" ? "Blutdruck zu Hause" : g.name}</span><b class="zahlen">${g.key === "rr_sys" ? `${zahl((g.letzte_90 || g.monate.at(-1)).median ?? g.monate.at(-1).wert)}/${zahl((geraet.rr_dia.letzte_90 || {}).median ?? geraet.rr_dia.monate.at(-1).wert)} mmHg` : gwert(g, g.letzte_90 ? g.letzte_90.median : g.monate.at(-1).wert)}</b><span class="leise-text klein">${g.letzte_90 ? "letzte 90 Tage" : tr`bis ${tag(g.letzte)}`}</span>${funke(g.monate.map((m) => ({ t: tMs(m.monat), v: m.wert })), 150, 36)}</button>`;
  const bereichZeigen = () => {
    const l = lage(merke.bereich, d), { b } = l, kurven = l.geraete.filter((g) => g.key !== "rr_dia" && !NEBEN.has(g.key)), neben = l.geraete.filter((g) => NEBEN.has(g.key)), bilder = l.eintraege.filter((e) => e.daten);
    const werte = [...l.werte].sort((x, y) => Boolean(y.letzter.markierung) - Boolean(x.letzter.markierung)), offen = l.eintraege.filter((e) => e.art !== "offen").sort((x, y) => (y.von || y.bis || "").localeCompare(x.von || x.bis || ""));
    zeichne($("#gs-figur"), figur(d, merke.bereich));
    const el = $("#gs-bereich");
    zeichne(el, html`<div class="gb-kopf"><div><h2>${b.name}</h2><span class="leise-text">${l.zuletzt ? tr`Jüngste Angabe ${tag(l.zuletzt)}` : "Noch keine Daten"}</span></div><span class="gb-stufe ${l.stufe}">${{ acht: "!", gut: "✓", alt: "○", leer: "–" }[l.stufe]} ${l.text}</span></div>
      ${l.hinweise.length || l.auffaellig.length ? html`<ul class="gb-hinweise">${l.hinweise.map((h) => html`<li><b>${h.titel}</b>${h.wert ? html` <span class="zahlen">${wertText(h.wert)}, ${tag(h.seit)}</span>` : h.seit ? html` <span class="leise-text zahlen">${datum(h.seit)}</span>` : ""}${h.text ? html`<div class="klein">${h.text}</div>` : ""}</li>`)}${l.auffaellig.map((e) => html`<li><b>${e.titel}</b>: ${e.status}</li>`)}</ul>` : ""}
      ${kurven.length ? html`<div class="gb-kurven">${kurven.map(kurve)}</div>` : ""}
      ${neben.length ? html`<details class="gs-zu"><summary>Wenig aussagekräftige Gerätewerte (${neben.length})</summary><p class="klein leise-text">Schätzungen, die stark schwanken oder je nach Marke anders gerechnet sind. Höchstens als eigener Trend lesen.</p><div class="gb-kurven">${neben.map(kurve)}</div></details>` : ""}
      ${bilder.some((e) => e.daten.art === "ekg") ? html`<div class="ge" id="gs-ekg"></div>` : ""}${bilder.filter((e) => e.daten.art === "hoertest").map((e) => html`${hoerkurve(e.daten)}`)}
      ${werte.length ? html`<h3>Werte aus Befunden</h3><div class="gl-liste">${werte.slice(0, 6).map(laborZeile)}</div>${werte.length > 6 ? html`<details class="gs-zu"><summary>${werte.length - 6} weitere Werte</summary><div class="gl-liste">${werte.slice(6).map(laborZeile)}</div></details>` : ""}` : ""}
      ${offen.length ? html`<h3>Aus deiner Akte</h3><div class="liste">${offen.slice(0, 3).map(eintrag)}</div>${offen.length > 3 ? html`<details class="gs-zu"><summary>${offen.length - 3} weitere Einträge</summary>${offen.slice(3).map(eintrag)}</details>` : ""}` : ""}`);
    el.scrollTop = 0;
    if ($("#gs-ekg")) ekg($("#gs-ekg"), bilder.filter((e) => e.daten.art === "ekg"));
  };
  const laborZeile = (g) => {
    const mehr = laborReihen.includes(g), w = g.letzter;
    const innen = html`<span class="gl-name">${g.name}</span>${skala(g)}<span class="gl-zahl zahlen">${wertText(w)} ${marke(w.markierung)}</span><span class="gl-jahr leise-text klein zahlen">${w.zeit.slice(0, 4)}</span>`;
    return mehr ? html`<button type="button" class="gl-zeile" data-reihe="l:${g.key}">${innen}</button>` : html`<div class="gl-zeile">${innen}</div>`;
  };
  const bereichWahl = (k) => { if (!BEREICHE[k]) return; merke.bereich = k; bereichZeigen(); };
  $("#gs-figur").addEventListener("click", (ev) => { const g = ev.target.closest("[data-bereich]"); if (g) bereichWahl(g.dataset.bereich); });
  $("#gs-figur").addEventListener("keydown", (ev) => { const g = ev.target.closest("[data-bereich]"); if (g && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); bereichWahl(g.dataset.bereich); $(`[data-bereich="${merke.bereich}"]`).focus({ preventScroll: true }); } });
  bereichZeigen();

  // ---- Körpermasse
  const bild = koerperbild(d, quelle);
  if (bild) zeichne($("#gs-koerper"), bild); else $("#gs-koerper").remove();

  // ---- Plan
  gesundheitsplan({ el: $("#gs-plan"), kopf: $("#gp-naechstes"), fehlt: $("#gp-fehlt") }, plan, { geraete: geraet, reihen: roh, heute });

  // ---- Signale
  const netz = signalnetz($("#gs-signale"), signale, d, plan);

  // ---- Verlauf
  const forscher = verlaufsforscher($("#gs-forscher"), { holen, ereignisse });
  const reiheWahl = (key, hin) => {
    if (!holen(key)) return;
    merke.reihe = key;
    $("#gs-reihe").value = key;
    main.querySelectorAll(".gs-kachel").forEach((k) => k.setAttribute("aria-pressed", k.dataset.reihe === key));
    forscher.zeige(key);
    if (hin) $("#gs-verlauf").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  };
  $("#gs-reihe").addEventListener("change", (ev) => reiheWahl(ev.target.value));
  $(".gs").addEventListener("click", (ev) => { const b = ev.target.closest("[data-reihe]"); if (b) reiheWahl(b.dataset.reihe, true); });
  reiheWahl(holen(merke.reihe) ? merke.reihe : d.geraete[0]?.key || `l:${laborReihen[0]?.key}`);

  // ---- Kalender und Blutdruckbild
  if (roh.schritte || roh.schlaf) kalender($("#gs-kalender"), { reihen: roh, geraete: d.geraete, ereignisse }); else $("#gs-kalender").remove();
  if (roh.rr_sys) druckbild($("#gs-druck"), roh); else $("#gs-druck").remove();

  // ---- Labor
  const laborMalen = () => {
    const s = $("#gl-suche").value.trim().toLowerCase(), n = $("#gl-gruppe").value;
    const gs = d.messgroessen.filter((g) => !ohneLabor.includes(g.gruppe) && (s ? `${g.name} ${T(g.name)}`.toLowerCase().includes(s) : n === "auf" ? g.letzter.markierung : !n || g.gruppe === n));
    zeichne($("#gl-liste"), gs.length ? gs.map(laborZeile) : html`<p class="leer">Kein passender Wert.</p>`);
  };
  $("#gl-suche").addEventListener("input", laborMalen);
  $("#gl-gruppe").addEventListener("change", () => { $("#gl-suche").value = ""; laborMalen(); });
  laborMalen();

  // ---- Zeitstrahl
  const proben = new Map();
  d.messgroessen.filter((g) => !ohneLabor.includes(g.gruppe)).forEach((g) => g.werte.forEach((w) => { const k = `${w.zeit.slice(0, 10)}|${w.quelle}`; (proben.get(k) || proben.set(k, []).get(k)).push({ g, w }); }));
  const laborEreignisse = [...proben].map(([k, ws]) => { const auf = ws.filter((x) => x.w.markierung); return { art: "labor", von: k.split("|")[0], titel: tr`Labor mit ${ws.length} Werten`, status: auf.length ? tr`${auf.length} auffällig` : "nichts markiert", details: auf.map((x) => `${T(x.g.name)} ${wertText(x.w)} (${T(x.w.markierung)})`).join(", "), quelle: ws[0].w.quelle }; });
  const strahl = zeitstrahl($("#gs-strahl"), { eintraege: d.eintraege, labor: laborEreignisse, heute: d.heute, quelle });

  // ---- Akte: alles als Text, auch die Werte als Tabelle
  const offen = d.hinweise.filter((h) => h.art !== "wert");
  const REITER = [["offen", "Offen", offen.length], ["medikament", "Medikamente"], ["diagnose", "Diagnosen"], ["untersuchung", "Untersuchungen"], ["eingriff", "Eingriffe"], ["impfung", "Impfungen"], ["tabelle", "Alle Werte"]].map(([k, n, z]) => [k, n, z ?? (k === "tabelle" ? d.anzahl.messwerte : (d.eintraege[k] || []).length)]);
  let reiter = "offen";
  const akteMalen = () => zeichne($("#gs-akte"), html`<div class="panelkopf"><h2>Akte</h2></div><div class="chips" role="tablist">${REITER.map(([k, n, z]) => html`<button type="button" class="chip" role="tab" data-reiter="${k}" aria-selected="${String(k === reiter)}" aria-pressed="${String(k === reiter)}"><span>${n} ${z}</span></button>`)}</div>
    ${reiter === "offen" ? html`<div class="liste">${offen.map((h) => html`<div class="gs-eintrag"><div class="zahlen leise-text">${datum(h.seit)}</div><div><b>${h.titel}</b>${h.text ? html`<div class="klein">${h.text}</div>` : ""}<div class="meta">${quelle(h.quelle)}</div></div></div>`)}${offen.length ? "" : html`<p class="leer">Nichts offen.</p>`}</div>`
      : reiter === "tabelle" ? html`<div class="gs-rahmen gs-hoch"><table><thead><tr><th>Wert</th><th>Datum</th><th class="rechts">Messung</th><th>Referenz</th><th>Quelle</th></tr></thead><tbody>${d.messgroessen.map((g) => [...g.werte].reverse().map((w, i) => html`<tr><td>${i ? "" : g.name}</td><td class="zahlen gs-fest">${tag(w.zeit)}</td><td class="rechts zahlen">${wertText(w)} ${marke(w.markierung)}</td><td class="zahlen gs-fest">${bereichText(w) || "–"}</td><td>${quelle(w.quelle)}${w.notiz ? html`<div class="klein leise-text">${w.notiz}</div>` : ""}</td></tr>`))}</tbody></table></div>`
      : html`<div class="liste gs-hoch">${(d.eintraege[reiter] || []).map(eintrag)}${(d.eintraege[reiter] || []).length ? "" : html`<p class="leer">${reiter === "impfung" ? "Kein Impfnachweis erfasst." : "Nichts erfasst."}</p>`}</div>`}`);
  $("#gs-akte").addEventListener("click", (ev) => { const b = ev.target.closest("[data-reiter]"); if (b) { reiter = b.dataset.reiter; akteMalen(); } });
  akteMalen();

  return () => { netz.ende(); forscher.ende(); strahl.ende(); };
}

export default seiteGesundheit;      // Einstieg für den Leitstand (wissen/module.py → leitstand.seiten)
