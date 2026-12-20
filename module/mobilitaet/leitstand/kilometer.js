// Mobilität: Kilometer-Kontingent geleaster Fahrzeuge (module/mobilitaet/kilometer.py). Zwei Diagramme: je Monat (Budget gegen gefahren)
// und kumuliert (erlaubt, gefahren, Prognose). Schreibt nur Kilometerstände und den Sommer-Abschlag (POST /api/mobilitaet/kilometer).
import { api, post, html, zeichne, datum, entLink } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";

const MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const km = (x) => Math.round(x).toLocaleString(ZAHL);
const vz = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + km(Math.abs(x));
const mname = (m, jahr) => T(MONATE[Number(m.slice(5)) - 1]) + (jahr ? " " + m.slice(2, 4) : "");
const tag = (iso) => datum(iso.slice(0, 10));

function monatsDiagramm(p) {
  const w = 1300, h = 230, l = 52, o = 12, u = 26, n = p.monate.length, bw = (w - l) / n, heute = p.heute.slice(0, 7);
  const max = Math.max(...p.monate.map((m) => Math.max(m.budget, m.gefahren || 0))) * 1.08;
  const y = (v) => (v / max) * (h - o - u), stufen = [0, 500, 1000, 1500, 2000, 3000].filter((v) => v <= max);
  return html`<svg class="mo-km-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${T("Kilometer je Monat")}">
    ${stufen.map((v) => html`<line class="mo-raster" x1="${l}" x2="${w}" y1="${h - u - y(v)}" y2="${h - u - y(v)}"/><text class="mo-t" x="${l - 8}" y="${h - u - y(v) + 4}" text-anchor="end">${km(v)}</text>`)}
    ${p.monate.map((m, i) => {
      const x = l + i * bw, ist = m.gefahren != null, ueber = ist && m.gefahren > m.budget;
      const tipp = mname(m.monat, true) + ": " + T("Budget") + " " + km(m.budget) + " km" + (ist ? " · " + T("gefahren") + " " + km(m.gefahren) + " km" + (m.laufend ? " (" + T("bisher") + ")" : "") : "");
      return html`<g data-tipp="${tipp}" class="${m.monat === heute ? "jetzt" : ""}"><rect class="mo-treffer" x="${x}" y="0" width="${bw}" height="${h}"/>
        <rect class="mo-km-budget" x="${x + bw * 0.12}" y="${h - u - y(m.budget)}" width="${bw * 0.76}" height="${y(m.budget)}" rx="2"/>
        ${ist ? html`<rect class="mo-km-ist ${ueber ? "ueber" : ""}" x="${x + bw * 0.24}" y="${h - u - y(m.gefahren)}" width="${bw * 0.52}" height="${Math.max(1.5, y(m.gefahren))}" rx="2"/>` : ""}
        ${m.monat.endsWith("-01") || m.monat.endsWith("-07") ? html`<text class="mo-t" x="${x + bw / 2}" y="${h - 7}" text-anchor="middle">${mname(m.monat, m.monat.endsWith("-01"))}</text>` : ""}</g>`;
    })}</svg>`;
}

function kumuliert(p) {
  const w = 1300, h = 260, l = 60, o = 14, u = 26, k = p.kurve;
  const t0 = Date.parse(p.beginn), t1 = Date.parse(p.ende), jetzt = Date.parse(p.heute);
  const letzter = p.stand ? Date.parse(p.stand.zeit) : null;
  const max = Math.max(p.kontingent, p.prognose_ende || 0, ...k.map((x) => x.gefahren || 0)) * 1.06;
  const x = (d) => l + ((Date.parse(d) - t0) / (t1 - t0)) * (w - l - 10), y = (v) => h - u - (v / max) * (h - o - u);
  const linie = (pts) => pts.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + " " + q[1].toFixed(1)).join("");
  const erlaubt = k.map((q) => [x(q.datum), y(q.erlaubt)]);
  const ist = (p.punkte || []).map((q) => [x(q.datum), y(q.gefahren)]);
  let prog = [];
  if (p.prognose_ende != null && letzter) {           // Prognose folgt der Saisonkurve des Plans
    const eL = p.erlaubt_bis_stand, f = (p.prognose_ende - p.gefahren) / Math.max(1, p.kontingent - eL);
    prog = [[x(p.stand.zeit), y(p.gefahren)], ...k.filter((q) => Date.parse(q.datum) > letzter).map((q) => [x(q.datum), y(p.gefahren + (q.erlaubt - eL) * f)])];
  }
  const jahre = []; for (let j = new Date(p.beginn).getFullYear() + 1; j <= new Date(p.ende).getFullYear(); j++) jahre.push(j);
  const stufen = [0, 10000, 20000, 30000, 40000, 50000, 60000].filter((v) => v <= max);
  return html`<svg class="mo-km-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${T("Kilometer kumuliert")}">
    ${stufen.map((v) => html`<line class="mo-raster" x1="${l}" x2="${w - 10}" y1="${y(v)}" y2="${y(v)}"/><text class="mo-t" x="${l - 8}" y="${y(v) + 4}" text-anchor="end">${km(v)}</text>`)}
    ${jahre.map((j) => html`<line class="mo-raster" x1="${x(j + "-01-01")}" x2="${x(j + "-01-01")}" y1="${o}" y2="${h - u}"/><text class="mo-t" x="${x(j + "-01-01")}" y="${h - 7}" text-anchor="middle">${j}</text>`)}
    <path class="mo-km-flaeche" d="${linie(erlaubt) + "L" + erlaubt.at(-1)[0] + " " + (h - u) + "L" + l + " " + (h - u) + "Z"}"/>
    <path class="mo-km-plan" d="${linie(erlaubt)}"/>
    <line class="mo-km-grenze" x1="${l}" x2="${w - 10}" y1="${y(p.kontingent)}" y2="${y(p.kontingent)}"/>
    <text class="mo-t mo-km-grenztext" x="${l + 6}" y="${y(p.kontingent) - 6}">${tr`Kontingent ${km(p.kontingent)} km`}</text>
    ${jetzt > t0 && jetzt < t1 ? html`<line class="mo-km-heute" x1="${x(p.heute)}" x2="${x(p.heute)}" y1="${o}" y2="${h - u}"/>` : ""}
    ${prog.length > 1 ? html`<path class="mo-km-prognose ${p.prognose_mehr_km > 0 ? "ueber" : ""}" d="${linie(prog)}"/><circle class="mo-km-prognose-punkt ${p.prognose_mehr_km > 0 ? "ueber" : ""}" cx="${prog.at(-1)[0]}" cy="${prog.at(-1)[1]}" r="5" data-tipp="${tr`Prognose Vertragsende: ${km(p.prognose_ende)} km`}"/>` : ""}
    ${ist.length ? html`<path class="mo-km-ist-linie" d="${linie(ist)}"/><circle class="mo-km-ist-punkt" cx="${ist.at(-1)[0]}" cy="${ist.at(-1)[1]}" r="5" data-tipp="${tr`Stand ${tag(p.stand.zeit)}: ${km(p.gefahren)} km gefahren, erlaubt ${km(p.erlaubt_bis_stand)} km`}"/>` : ""}
  </svg>`;
}

const kachel = (titel, wert, fuss, klasse = "") => html`<div class="mo-km-kachel ${klasse}"><span class="leise-text klein">${titel}</span><b class="zahlen">${wert}</b><span class="leise-text klein">${fuss}</span></div>`;

function inhalt(p) {
  const puffer = p.puffer ?? null, mehr = p.prognose_mehr_km;
  const zone = puffer == null ? "" : puffer >= 0 ? "gut" : puffer > -0.05 * p.kontingent ? "warn" : "krit";
  const quelle = { tesla: "Tesla", hand: T("von Hand"), vertrag: T("Vertrag") };
  return html`
    <div class="panelkopf"><h2>Kilometer-Kontingent</h2><span class="leise-text klein">${entLink(p.vertrag.id, p.vertrag.name, "Vertrag")}</span></div>
    <div class="mo-km-vertrag leise-text klein zahlen">${tr`${km(p.km_jahr)} km pro Jahr · ${p.laufzeit_monate} Monate · ${tag(p.beginn)} bis ${tag(p.ende)} · Kontingent ${km(p.kontingent)} km`}${p.km_start != null ? " · " + tr`Start bei ${km(p.km_start)} km` : ""}${p.mehrkm_chf ? " · " + tr`Mehrkilometer CHF ${p.mehrkm_chf.toFixed(2)}` : ""}</div>
    ${p.hinweis ? html`<p class="leer">${p.hinweis}</p>` : html`<div class="mo-km-kacheln">
      ${kachel(T("Gefahren"), km(p.gefahren) + " km", tr`seit ${tag(p.beginn)} · Stand ${tag(p.stand.zeit)}`)}
      ${kachel(T("Puffer"), vz(puffer) + " km", puffer >= 0 ? tr`Reserve gegenüber Plan (${km(p.erlaubt_bis_stand)} km erlaubt)` : tr`über Plan (${km(p.erlaubt_bis_stand)} km erlaubt)`, zone)}
      ${kachel(T("Prognose Vertragsende"), p.prognose_ende != null ? km(p.prognose_ende) + " km" : "–", p.prognose_ende != null ? (mehr > 0 ? tr`${km(mehr)} km zu viel, etwa CHF ${km(p.prognose_kosten || 0)}` : tr`${km(-mehr)} km Reserve am Ende`) : T(p.prognose_hinweis || ""), p.prognose_ende != null ? (mehr > 0 ? "krit" : "gut") : "")}
      ${kachel(T("Noch verfügbar"), km(p.rest_km) + " km", tr`≈ ${km(p.empfehlung_schnitt || 0)} km pro Monat, diesen Monat noch ${km(p.empfehlung_monat || 0)} km`)}
    </div>`}
    <div class="mo-km-block"><div class="mo-km-kopf"><h3>Kilometer je Monat</h3>
      <label class="mo-km-regler leise-text klein">${T("Im Sommer weniger")} <input type="range" min="0" max="50" step="5" value="${p.sommer_weniger}" data-km="sommer"> <b class="zahlen" data-km="sommer-wert">${p.sommer_weniger} %</b></label></div>
      ${monatsDiagramm(p)}
      <div class="mo-legende"><span><i class="mo-punkt mo-km-l-budget"></i>${T("Budget je Monat")}</span><span><i class="mo-punkt mo-km-l-ist"></i>${T("gefahren")}</span><span><i class="mo-punkt mo-km-l-ueber"></i>${T("über Budget")}</span></div>
      <p class="leise-text klein">Das Budget verteilt das Kontingent über die Laufzeit: von Mai bis August um den eingestellten Anteil weniger (etwa weil dann ein Zweirad fährt), im April und September um die Hälfte davon, im Winter entsprechend mehr. Über die ganze Laufzeit bleibt die Summe gleich.</p></div>
    <div class="mo-km-block"><h3>Kumuliert</h3>${p.kurve ? kumuliert(p) : ""}
      <div class="mo-legende"><span><i class="mo-punkt mo-km-l-plan"></i>${T("erlaubt laut Plan")}</span><span><i class="mo-punkt mo-km-l-ist"></i>${T("gefahren")}</span><span><i class="mo-punkt mo-km-l-prognose"></i>${T("Prognose im bisherigen Tempo")}</span></div></div>
    <div class="mo-km-block"><h3>Kilometerstand</h3>
      <form class="mo-km-form" data-km="form"><input type="number" min="0" step="1" required placeholder="${T("Kilometerstand")}" name="km" class="zahlen">
        <input type="date" name="datum" value="${p.heute}"><button type="submit" class="knopf">${T("Speichern")}</button>
        <button type="button" class="knopf zweit" data-km="tesla">${T("Vom Tesla holen")}</button>
        <span class="leise-text klein" data-km="meldung">${p.tesla_versuch ? tr`Tesla zuletzt gefragt ${p.tesla_versuch.zeit.replace("T", " ")}: ${p.tesla_versuch.meldung}` : ""}</span></form>
      <div class="mo-km-liste">${p.ablesungen.map((a) => html`<span class="zahlen">${tag(a.zeit)} · ${km(a.km)} km · ${quelle[a.quelle] || a.quelle}${a.quelle === "hand" ? html` <button type="button" class="linkknopf klein" data-km="loeschen" data-fz="${a.fahrzeug}" data-zeit="${a.zeit}" data-quelle="${a.quelle}" title="${T("Löschen")}">×</button>` : ""}</span>`)}
        ${p.km_start != null ? html`<span class="zahlen">${tag(p.beginn)} · ${km(p.km_start)} km · ${T("Vertrag")}</span>` : ""}</div>
      <p class="leise-text klein">Den Kilometerstand fragt die Seite höchstens einmal am Tag beim Tesla ab, und nur wenn das Auto wach ist (Tesla rechnet jede Abfrage ab, geweckt wird das Auto nie). Sonst einfach den Tacho eintragen.</p></div>`;
}

/** Zeichnet alle Kilometerpläne in `el` und hört dort auf Eingaben. */
export function kilometerTeil(el, plaene) {
  if (!plaene?.length) return;
  let liste = plaene;
  const zeichnen = (ps) => { liste = ps; zeichne(el, html`${ps.map((p, i) => html`<section class="panel mo-km" data-i="${i}">${inhalt(p)}</section>`)}`); };
  const neu = async () => zeichnen((await api("mobilitaet/kilometer")).plaene);
  zeichnen(plaene);
  el.addEventListener("input", (ev) => {
    if (ev.target.dataset.km === "sommer") ev.target.closest(".mo-km").querySelector('[data-km="sommer-wert"]').textContent = ev.target.value + " %";
  });
  el.addEventListener("change", async (ev) => {
    if (ev.target.dataset.km !== "sommer") return;
    await post("mobilitaet/kilometer", { aktion: "sommer", prozent: Number(ev.target.value) });
    await neu();
  });
  el.addEventListener("submit", async (ev) => {
    const f = ev.target.closest('[data-km="form"]');
    if (!f) return;
    ev.preventDefault();
    const p = liste[Number(f.closest(".mo-km").dataset.i)] || liste[0];
    const d = f.datum.value, heute = new Date().toISOString().slice(0, 10);
    try {
      await post("mobilitaet/kilometer", { aktion: "stand", fahrzeug: "id:" + p.fahrzeug.id, km: Number(f.km.value), zeit: d && d !== heute ? d + "T12:00" : "" });
      await neu();
    } catch (e) { f.querySelector('[data-km="meldung"]').textContent = e.message; }
  });
  el.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-km]");
    if (!b) return;
    if (b.dataset.km === "tesla") {
      b.closest(".mo-km").querySelector('[data-km="meldung"]').textContent = T("Frage den Tesla …");
      const r = await post("mobilitaet/kilometer", { aktion: "tesla", erzwingen: true }).catch((e) => ({ meldung: e.message }));
      await neu();
      const m = el.querySelector('[data-km="meldung"]');
      if (m) m.textContent = r.meldung;
    } else if (b.dataset.km === "loeschen") {
      await post("mobilitaet/kilometer", { aktion: "loeschen", fahrzeug: b.dataset.fz, zeit: b.dataset.zeit, quelle: b.dataset.quelle });
      await neu();
    }
  });
  // einmal am Tag still beim Tesla nachfragen (der Dienst hält den Abstand ein); neuer Stand → neu zeichnen
  post("mobilitaet/kilometer", { aktion: "tesla" }).then((r) => { if (r?.ok && !r.uebersprungen && !/schläft|asleep/.test(r.meldung || "")) neu(); }).catch(() => {});
}
