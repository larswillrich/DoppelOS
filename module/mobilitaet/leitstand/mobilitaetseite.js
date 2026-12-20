// Mobilität: Fahrzeuge mit allem, was dazu läuft (Versicherung, Leasing oder Kredit, Werkstatt, Verkehrsamt, Laden), Fristen und
// (mit dem Modul Finanzen) den Kosten dazu. Daten: /api/mobilitaet/uebersicht (module/mobilitaet/mobilitaet.py). Die Seite liest nur.
// Aufbau: Kennzahlen · Fahrzeugkarten (im Einsatz) · Kosten je Monat · Zeitstrahl · Angebote und Vergleiche · ruhende und frühere Fahrzeuge.
import { api, html, zeichne, aktuell, datum, entLink } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";
import { kilometerTeil } from "./kilometer.js";

const ART = { finanzierung: "Leasing und Kredit", versicherung: "Versicherung", laden: "Laden", werkstatt: "Werkstatt und Service", verkehr: "Verkehrsamt und Steuer", sonstiges: "Weiteres" };
const STATUS = { aktuell: ["aktuell", "läuft"], endet_bald: ["bald", "endet bald"], ehemalig: ["ehemalig", "früher"], unklar: ["", "unklar"] };
const MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const roh = (s) => html(Object.assign([s], { raw: [s] }));          // eigenes SVG ohne Fremddaten
const monat = (m) => (m ? (m.length > 7 ? datum(m) : m.split("-").reverse().join(".")) : "");
const geld = (b, w) => (w ? w + " " : "") + Math.round(b).toLocaleString(ZAHL);
const kurz = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
const laeuft = (v) => ["aktuell", "endet_bald"].includes(v.zeit?.status) && v.zeit?.art !== "angebot";
const status = (z) => {
  const [k, text] = STATUS[z?.status] || STATUS.unklar;
  return html`<span class="marke-pille ${k}" title="${z?.grund || ""}">${T(text)}${z?.von ? " · " + monat(z.von) + (z.bis ? "–" + monat(z.bis) : "") : ""}</span>`;
};

// ---------------------------------------------------------------- Bildsymbole
const BILD = {
  auto: '<path d="M5 26v-5l3.6-8.2A3 3 0 0111.3 11h17.4a3 3 0 012.7 1.8L35 21v5a2 2 0 01-2 2H7a2 2 0 01-2-2z"/><path d="M5 21h30M9 17h22"/><circle cx="11" cy="28" r="3"/><circle cx="29" cy="28" r="3"/>',
  zweirad: '<circle cx="9" cy="27" r="5"/><circle cx="31" cy="27" r="5"/><path d="M9 27h9l5-9h6l2 9M23 18l-3-6h-4M27 12h4"/>',
  laden: '<rect x="9" y="6" width="16" height="28" rx="3"/><path d="M18 12l-4 7h5l-3 7M25 14h3a3 3 0 013 3v9a2 2 0 004 0V12l-3-3"/>',
  geld: '<rect x="6" y="11" width="28" height="19" rx="3"/><path d="M6 17h28M12 25h6"/>',
  vertrag: '<path d="M11 5h13l6 6v24H11zM24 5v6h6M15 19h10M15 25h10"/>',
  uhr: '<circle cx="20" cy="21" r="13"/><path d="M20 13v8l5 4"/>',
};
const svg = (form, dicke = 2) => roh('<svg viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="' + dicke + '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (BILD[form] || BILD.auto) + "</svg>");
const bild = (form) => html`<span class="mo-bild mo-${form}">${svg(form)}</span>`;
const schild = (kz) => html`<span class="mo-schild zahlen" translate="no">${kz.split("|")[0].trim()}</span>`;

// ---------------------------------------------------------------- Kosten je Monat (gestapelte Balken)
function monatsliste(heute, n) {
  const d = new Date(heute), aus = [];
  for (let i = n - 1; i >= 0; i--) aus.push(new Date(Date.UTC(d.getFullYear(), d.getMonth() - i, 1)).toISOString().slice(0, 7));
  return aus;
}
const monatsname = (m, jahr) => T(MONATE[Number(m.slice(5)) - 1]) + (jahr ? " " + m.slice(2, 4) : "");

function balken(kosten, heute, { n = 24, w = 1300, h = 230, mini = false } = {}) {
  const ms = monatsliste(heute, n), wert = (m) => Object.values(kosten.monate[m] || {}).reduce((a, b) => a + b, 0);
  const max = Math.max(1, ...ms.map(wert)), l = mini ? 0 : 52, o = mini ? 2 : 10, u = mini ? 2 : 24, bw = (w - l) / n;
  const y = (v) => (v / max) * (h - o - u);
  const stufen = mini ? [] : [0, 0.5, 1].map((f) => max * f);
  return html`<svg class="mo-balken ${mini ? "mini" : ""}" viewBox="0 0 ${w} ${h}" ${mini ? roh('preserveAspectRatio="none"') : ""} role="img" aria-label="${T("Kosten je Monat")}">
    ${stufen.map((v) => html`<line class="mo-raster" x1="${l}" x2="${w}" y1="${h - u - y(v)}" y2="${h - u - y(v)}"/><text class="mo-t" x="${l - 8}" y="${h - u - y(v) + 4}" text-anchor="end">${geld(v)}</text>`)}
    ${ms.map((m, i) => {
      let unten = h - u;
      const teile = Object.keys(ART).filter((a) => kosten.monate[m]?.[a]).map((a) => {
        const hh = Math.max(1.5, y(kosten.monate[m][a])); unten -= hh;
        return html`<rect class="mo-a-${a}" x="${l + i * bw + bw * 0.16}" y="${unten}" width="${bw * 0.68}" height="${hh}" rx="${mini ? 1 : 3}"/>`;
      });
      const tipp = monatsname(m, true) + ": " + geld(wert(m), kosten.waehrung) + Object.entries(kosten.monate[m] || {}).map(([a, b]) => " · " + T(ART[a]) + " " + geld(b)).join("");
      return html`<g data-tipp="${tipp}"><rect class="mo-treffer" x="${l + i * bw}" y="0" width="${bw}" height="${h}"/>${teile}
        ${!mini && (n <= 12 || i % 3 === 0 || i === n - 1) ? html`<text class="mo-t" x="${l + i * bw + bw / 2}" y="${h - 6}" text-anchor="middle">${monatsname(m, m.endsWith("-01") || i === 0)}</text>` : ""}</g>`;
    })}</svg>`;
}

function legende(je, w) {
  return html`<div class="mo-legende">${Object.keys(ART).filter((a) => je?.[a]).map((a) => html`<span><i class="mo-punkt mo-a-${a}"></i>${T(ART[a])} <b class="zahlen">${geld(je[a], w)}</b></span>`)}</div>`;
}

// ---------------------------------------------------------------- Fahrzeugkarte
const kennwerte = (f) => f.eigenschaften.filter((e) => !/kennzeichen|plate/i.test(e.name) && String(e.wert).length <= 48).slice(0, 4);

function vertragZeile(v) {
  const z = v.zahlungen, summe = z ? Object.entries(z.summe || {}).map(([w, b]) => geld(-b, w)).join(", ") : "";
  const zeit = v.zeit?.von ? monat(v.zeit.von) + (v.zeit.bis ? "–" + monat(v.zeit.bis) : "") : "", e = v.eigenschaften[0];
  return html`<div class="mo-vertrag">
    <i class="mo-punkt mo-a-${v.art}" title="${T(ART[v.art])}"></i>
    <div class="mo-vertrag-text">${entLink(v.id, v.name, v.typ)}
      <div class="leise-text klein">${zeit}${e ? (zeit ? " · " : "") + e.name + ": " + kurz(String(e.wert), 60) : ""}</div></div>
    ${z ? html`<span class="mo-zahl zahlen ${z.sicher ? "" : "unsicher"}" title="${z.sicher ? z.hinweis || "" : T("Suchwort trifft viele Empfänger: zählt nicht zu den Kosten")}">${z.sicher ? "" : "≈ "}${z.treffer}× · ${summe}</span>` : ""}
  </div>`;
}

const fristKurz = (x) => {
  const tage = x.datum ? Math.round((new Date(x.datum) - new Date(new Date().toISOString().slice(0, 10))) / 864e5) : null;
  const k = tage == null ? "" : tage < 0 ? "vorbei" : tage <= 14 ? "bald" : "";
  return html`<div class="mo-frist"><span class="mo-datum zahlen ${k}">${x.datum ? datum(x.datum) : T("ohne Datum")}</span>
    <span class="mo-frist-text" title="${x.was}">${x.was}</span>${x.quelle ? html`<button class="linkknopf klein" type="button" data-dok="${x.quelle}">Quelle</button>` : ""}</div>`;
};

function fahrzeugKarte(f, heute) {
  const firmen = f.vertraege.filter((v) => laeuft(v) && v.typ === "Organisation" && !(v.zahlungen?.sicher && !f.vertraege.some((w) => w.typ === "Vertrag" && w.art === v.art && laeuft(w))));
  const jetzt = f.vertraege.filter((v) => laeuft(v) && !firmen.includes(v)), sonst = f.vertraege.filter((v) => !laeuft(v)), k = f.kosten, werte = kennwerte(f);
  return html`<section class="panel mo-karte">
    <div class="mo-karte-kopf">${bild(f.form)}
      <div class="mo-karte-titel"><h2>${entLink(f.id, f.name, "Objekt")}</h2>
        <div class="mo-karte-meta">${f.kennzeichen ? schild(f.kennzeichen) : ""}${status(f.zeit)}</div></div>
      ${k ? html`<div class="mo-karte-summe"><b class="zahlen">${geld(k.summe_12, k.waehrung)}</b><span class="leise-text klein">letzte 12 Monate</span></div>` : ""}</div>
    ${werte.length ? html`<div class="mo-werte">${werte.map((e) => html`<div><span>${e.name}</span><b>${e.wert}</b></div>`)}</div>` : ""}
    ${k ? html`<div class="mo-mini">${balken(k, heute, { n: 12, w: 360, h: 46, mini: true })}${legende(k.je_art_12, "")}</div>` : ""}
    ${jetzt.length ? html`<div class="mo-block"><h3>${tr`Läuft (${jetzt.length})`}</h3>${jetzt.slice(0, 5).map(vertragZeile)}
      ${jetzt.length > 5 ? html`<details><summary>${tr`${jetzt.length - 5} weitere`}</summary>${jetzt.slice(5).map(vertragZeile)}</details>` : ""}</div>` : ""}
    ${firmen.length ? html`<div class="mo-block"><h3>${tr`Beteiligt (${firmen.length})`}</h3><div class="mo-chips">${firmen.map((v) => html`<span class="mo-firma mo-a-${v.art}" title="${T(ART[v.art])}">${entLink(v.id, v.name, v.typ)}</span>`)}</div></div>` : ""}
    ${f.fristen.length ? html`<div class="mo-block"><h3>${tr`Fristen und To-dos (${f.fristen.length})`}</h3><div class="mo-fristen">${f.fristen.slice(0, 4).map(fristKurz)}</div>
      ${f.fristen.length > 4 ? html`<a class="mo-mehr" href="#/fristen">${tr`${f.fristen.length - 4} weitere unter Fristen`}</a>` : ""}</div>` : ""}
    ${sonst.length ? html`<details class="mo-block"><summary>${tr`Früher, unklar und Angebote (${sonst.length})`}</summary>${sonst.map((v) => html`<div class="mo-alt">${vertragZeile(v)}${v.zeit ? status(v.zeit) : ""}</div>`)}</details>` : ""}
  </section>`;
}

// ---------------------------------------------------------------- Zeitstrahl
function zeitstrahl(fz, heute) {
  const jahr = (x) => (x ? Number(String(x).slice(0, 4)) + (Number(String(x).slice(5, 7) || 1) - 1) / 12 : null);
  const jetzt = jahr(heute) + 1 / 12;
  const zeilen = fz.filter((f) => f.zeit?.von || f.vertraege.some((v) => v.zeit?.von))
    .map((f) => ({ f, von: jahr(f.zeit?.von) ?? Math.min(...f.vertraege.map((v) => jahr(v.zeit?.von) ?? jetzt)),
      bis: f.zeit?.status === "ehemalig" ? (jahr(f.zeit?.bis) ?? jahr(f.zuletzt) ?? jahr(f.zeit?.von)) + 1 / 12 : jetzt }))
    .sort((a, b) => b.bis - a.bis || b.von - a.von);
  if (!zeilen.length) return "";
  const start = Math.floor(Math.max(jetzt - 8, Math.min(...zeilen.map((z) => z.von)))), spanne = jetzt - start;
  const sichtbar = zeilen.filter((z) => z.bis > start);
  const x = (v) => (((Math.max(start, v) - start) / spanne) * 100).toFixed(2) + "%";
  const b = (v, bis) => Math.max(0.6, ((Math.min(jetzt, bis) - Math.max(start, v)) / spanne) * 100).toFixed(2) + "%";
  const jahre = []; for (let y = Math.ceil(start); y <= jetzt; y++) jahre.push(y);
  const bisText = (f) => (f.zeit?.status === "ehemalig" ? monat(f.zeit?.bis) || "?" : T("heute"));
  return html`<section class="panel"><div class="panelkopf"><h2>Zeitstrahl</h2><span class="leise-text klein">Breiter Balken: Fahrzeug. Darunter die Verträge, farbig nach Art. Klick öffnet den Eintrag im Graph. Ältere Fahrzeuge stehen unten unter «Weitere Fahrzeuge».</span></div>
    <div class="mo-zs">
      <div class="mo-zs-achse zahlen"><span></span><span class="mo-zs-skala">${jahre.map((y) => html`<i style="left:${x(y)}">${y}</i>`)}</span></div>
      ${sichtbar.map(({ f, von, bis }) => {
        const vs = f.vertraege.filter((v) => v.typ === "Vertrag" && v.zeit?.von && v.zeit?.art !== "angebot");
        return html`<div class="mo-zs-zeile">
          <a class="mo-zs-name" href="#/graph?e=${f.id}" title="${f.name}">${bild(f.form)}<span>${kurz(f.name, 34)}</span></a>
          <span class="mo-zs-spur"><span class="mo-zs-heute" style="left:${x(jetzt - 1 / 24)}"></span>
            <a class="mo-zs-fz ${f.zeit?.status || ""}" href="#/graph?e=${f.id}" style="left:${x(von)};width:${b(von, bis)}" data-tipp="${f.name + ": " + (monat(f.zeit?.von) || "?") + "–" + bisText(f)}"></a>
            ${vs.map((v, i) => {
              const a = jahr(v.zeit.von), e = v.zeit.bis ? jahr(v.zeit.bis) + 1 / 12 : laeuft(v) ? jetzt : a + 1 / 12;
              const tipp = T(ART[v.art]) + ": " + v.name + " (" + monat(v.zeit.von) + "–" + (v.zeit.bis ? monat(v.zeit.bis) : laeuft(v) ? T("heute") : "?") + ")";
              return html`<a class="mo-zs-v mo-a-${v.art}" href="#/graph?e=${v.id}" style="left:${x(a)};width:${b(a, e)};top:${24 + (i % 3) * 7}px" data-tipp="${tipp}"></a>`;
            })}
          </span></div>`;
      })}
    </div></section>`;
}

// ---------------------------------------------------------------- Angebote und Vergleiche
const ANGEBOT_WERT = /zeitwert|preis|rate|reichweite|batterie|kilometer|leistung|zustand/i;
function angebote(liste) {
  if (!liste.length) return "";
  return html`<section class="panel"><div class="panelkopf"><h2>Angebote und Vergleiche</h2><span class="leise-text klein">Fahrzeuge, die nur in Angeboten, Expertisen oder Vergleichen vorkommen.</span></div>
    <div class="mo-angebote">${liste.map((f) => {
      const werte = f.eigenschaften.filter((e) => ANGEBOT_WERT.test(e.name) && String(e.wert).length <= 40).slice(0, 4);
      const fuss = [f.vertraege[0] ? kurz(f.vertraege[0].name, 70) : "", f.zuletzt ? datum(f.zuletzt) : ""].filter(Boolean).join(" · ");
      return html`<div class="mo-angebot">${bild(f.form)}<div class="mo-angebot-text">
        <div>${entLink(f.id, f.name, "Objekt")}</div>
        ${werte.length ? html`<div class="mo-werte klein">${werte.map((e) => html`<div><span>${e.name}</span><b>${e.wert}</b></div>`)}</div>` : ""}
        ${fuss ? html`<div class="leise-text klein">${fuss}</div>` : ""}</div></div>`;
    })}</div></section>`;
}

// ---------------------------------------------------------------- Seite
const juengerAls = (iso, heute, monate) => { const d = new Date(heute); d.setMonth(d.getMonth() - monate); return !!iso && iso >= d.toISOString().slice(0, 10); };
const kachel = (titel, wert, fuss, form, farbe) => html`<div class="kachel mo-kachel"><span class="ikon" style="--k:${farbe}">${svg(form, 3)}</span>
  <span class="titel">${titel}</span><span class="wert">${wert}</span><span class="fuss">${fuss}</span></div>`;
const kurzZeile = (f, rechts) => html`<div class="zeile mo-kurz">${bild(f.form)}<div>${entLink(f.id, f.name, "Objekt")} ${f.kennzeichen ? schild(f.kennzeichen) : ""}</div>${rechts}</div>`;

export default async function seiteMobilitaet(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Fahrzeuge …</div>`);
  const d = await api("mobilitaet/uebersicht");
  if (!aktuell(t)) return;
  const heute = d.heute || new Date().toISOString().slice(0, 10), alle = d.fahrzeuge, k = d.kosten;
  const genutzt = alle.filter((f) => f.rolle !== "angebot" && f.zeit?.status !== "ehemalig");
  const imEinsatz = genutzt.filter((f) => f.vertraege.some(laeuft) || f.kosten?.summe_12 || f.fristen.length || juengerAls(f.zuletzt, heute, 12));
  const ruhend = genutzt.filter((f) => !imEinsatz.includes(f));
  const frueher = alle.filter((f) => f.rolle !== "angebot" && f.zeit?.status === "ehemalig");
  const offen = [...new Map(imEinsatz.flatMap((f) => f.fristen).map((x) => [x.id, x])).values()];
  const naechste = offen.filter((x) => x.datum && x.datum >= heute).sort((a, b) => a.datum.localeCompare(b.datum))[0];
  const laufend = new Set(imEinsatz.flatMap((f) => f.vertraege.filter((v) => laeuft(v) && v.typ === "Vertrag").map((v) => v.id))).size;
  zeichne(main, html`<div class="seite mo">
    <div class="seitenkopf"><h1>Mobilität</h1><span class="leise-text">Fahrzeuge und was dazu läuft, aus deinen Dokumenten${d.tesla ? html`. Live-Daten des Teslas holt Claude über den MCP-Server <code>tesla</code>` : ""}.</span></div>
    <div class="mo-kacheln">
      ${kachel(T("Im Einsatz"), imEinsatz.length, imEinsatz.map((f) => kurz(f.name, 24)).join(" · ") || "–", "auto", "var(--t-Objekt)")}
      ${kachel(T("Kosten 12 Monate"), k ? geld(k.summe_12, k.waehrung) : "–", k ? tr`≈ ${geld(k.summe_12 / 12, k.waehrung)} pro Monat` : T("ohne Finanz-App"), "geld", "var(--akzent)")}
      ${kachel(T("Laufende Verträge"), laufend, T("Leasing, Versicherung, Abos"), "vertrag", "var(--t-Vertrag)")}
      ${kachel(T("Nächste Frist"), naechste ? datum(naechste.datum) : "–", naechste ? kurz(naechste.was, 70) : tr`${offen.length} offen ohne Datum`, "uhr", naechste ? "var(--warn)" : "var(--kante)")}
    </div>
    <div class="mo-km-teil" data-km-teil></div>
    ${imEinsatz.length ? html`<div class="mo-karten">${imEinsatz.map((f) => fahrzeugKarte(f, heute))}</div>`
      : html`<section class="panel"><p class="leer">Kein laufendes Fahrzeug im Graph. Fahrzeuge erkennt der Graph als Einträge im Bereich Mobilität.</p></section>`}
    ${k ? html`<section class="panel"><div class="panelkopf"><h2>Kosten je Monat</h2><span class="leise-text klein zahlen">${tr`24 Monate: ${geld(k.summe_24, k.waehrung)} · 12 Monate: ${geld(k.summe_12, k.waehrung)}`}</span></div>
      ${balken(k, heute)}${legende(k.je_art_12, k.waehrung)}
      <p class="leise-text klein">Zahlungen aus der Finanz-App, über den Namen von Vertrag oder Firma zugeordnet. Jede Buchung zählt einmal, auch wenn sie mehrere Fahrzeuge betrifft. Zu allgemeine Suchwörter (≈) zählen nicht. Die Legende zeigt die letzten 12 Monate.</p></section>` : ""}
    ${zeitstrahl(alle.filter((f) => f.rolle !== "angebot"), heute)}
    ${angebote(alle.filter((f) => f.rolle === "angebot"))}
    ${ruhend.length || frueher.length ? html`<section class="panel"><div class="panelkopf"><h2>Weitere Fahrzeuge</h2></div>
      ${ruhend.length ? html`<details><summary>${tr`Ohne Beleg in den letzten 12 Monaten (${ruhend.length})`}</summary>${ruhend.map((f) => kurzZeile(f, html`<span class="leise-text klein">${f.zuletzt ? tr`zuletzt ${datum(f.zuletzt)}` : ""}</span>`))}</details>` : ""}
      ${frueher.length ? html`<details><summary>${tr`Frühere Fahrzeuge (${frueher.length})`}</summary>${frueher.map((f) => kurzZeile(f, status(f.zeit)))}</details>` : ""}
    </section>` : ""}
  </div>`);
  kilometerTeil(main.querySelector("[data-km-teil]"), d.kilometer);
}
