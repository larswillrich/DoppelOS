// Mobilität: Fahrzeuge mit allem, was dazu läuft (Versicherung, Leasing oder Kredit, Werkstatt, Verkehrsamt), Fristen und
// (mit dem Modul Finanzen) den Zahlungen dazu. Daten: /api/mobilitaet/uebersicht (module/mobilitaet/mobilitaet.py). Die Seite liest nur.
import { api, html, zeichne, aktuell, datum, entLink, fristZeile } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";

const ART = { versicherung: "Versicherung", finanzierung: "Leasing und Kredit", werkstatt: "Werkstatt und Service", verkehr: "Verkehrsamt und Steuer", sonstiges: "Weiteres" };
const STATUS = { aktuell: ["aktuell", "läuft"], endet_bald: ["bald", "endet bald"], ehemalig: ["ehemalig", "früher"], unklar: ["", "unklar"] };
const monat = (m) => (m ? (m.length > 7 ? datum(m) : m.split("-").reverse().join(".")) : "");
const status = (z) => {
  const [k, text] = STATUS[z?.status] || STATUS.unklar;
  return html`<span class="marke-pille ${k}" title="${z?.grund || ""}">${T(text)}${z?.von ? ` · ${monat(z.von)}${z.bis ? `–${monat(z.bis)}` : ""}` : ""}</span>`;
};
const summe = (s) => Object.entries(s || {}).map(([w, b]) => `${w} ${Math.round(b).toLocaleString(ZAHL)}`).join(", ");

function fahrzeug(f) {
  const nachArt = {};
  for (const v of f.vertraege) (nachArt[v.art] ||= []).push(v);
  return html`<section class="panel mo-fahrzeug">
    <div class="panelkopf"><h2>${entLink(f.id, f.name, "Objekt")}</h2>${status(f.zeit)}</div>
    ${f.eigenschaften.length ? html`<div class="mo-eig">${f.eigenschaften.map((e) => html`<span><b>${e.name}</b> ${e.wert}</span>`)}</div>` : ""}
    ${Object.keys(ART).filter((a) => nachArt[a]).map((a) => html`<h3>${T(ART[a])}</h3>${nachArt[a].map((v) => html`<div class="zeile">
      <div>${entLink(v.id, v.name, v.typ)} ${v.zeit ? status(v.zeit) : ""}
        ${v.eigenschaften.length ? html`<div class="mo-eig klein">${v.eigenschaften.map((e) => html`<span><b>${e.name}</b> ${e.wert}</span>`)}</div>` : ""}</div>
      ${v.zahlungen ? html`<span class="leise-text zahlen" title="${v.zahlungen.hinweis || ""}">${tr`${v.zahlungen.treffer} Zahlungen in 2 Jahren: ${summe(v.zahlungen.summe)}`}</span>` : ""}</div>`)}`)}
    ${f.fristen.length ? html`<h3>Fristen</h3>${f.fristen.map(fristZeile)}` : ""}
  </section>`;
}

export default async function seiteMobilitaet(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Fahrzeuge …</div>`);
  const d = await api("mobilitaet/uebersicht");
  if (!aktuell(t)) return;
  const jetzt = d.fahrzeuge.filter((f) => f.zeit?.status !== "ehemalig"), frueher = d.fahrzeuge.filter((f) => f.zeit?.status === "ehemalig");
  zeichne(main, html`<div class="seite">
    <div class="seitenkopf"><h1>Mobilität</h1><span class="leise-text">Fahrzeuge und was dazu läuft, aus deinen Dokumenten${d.tesla ? html`. Live-Daten des Teslas holt Claude über den MCP-Server <code>tesla</code>` : ""}.</span></div>
    ${jetzt.length ? jetzt.map(fahrzeug) : html`<section class="panel"><p class="leer">Kein laufendes Fahrzeug im Graph. Fahrzeuge erkennt der Graph als Einträge im Bereich Mobilität.</p></section>`}
    ${frueher.length ? html`<section class="panel"><details><summary>${tr`Frühere Fahrzeuge (${frueher.length})`}</summary>
      ${frueher.map((f) => html`<div class="zeile"><div>${entLink(f.id, f.name, "Objekt")}</div>${status(f.zeit)}</div>`)}</details></section>` : ""}
  </div>`);
}
