// Karriere: laufender Arbeitsvertrag, Bewerbungen, Personalvermittler, Lebenslauf und (mit dem Modul Finanzen) Lohnverlauf.
// Daten: /api/karriere/uebersicht (module/karriere/karriere.py, aus Graph und Zeit). Die Seite liest nur.
import { api, html, zeichne, aktuell, datum, entLink, fristZeile } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";

const PHASE = { offen: "läuft", zusage: "Zusage", ruhend: "ruhend", abgeschlossen: "abgeschlossen" };
const geld = (wert, waehrung) => (wert == null ? "–" : `${waehrung || ""} ${Math.round(wert).toLocaleString(ZAHL)}`.trim());
const monat = (m) => (m ? (m.length > 7 ? datum(m) : m.split("-").reverse().join(".")) : "");
const zeitraum = (z) => (z ? `${monat(z.von) || "?"} – ${z.bis ? monat(z.bis) : T("heute")}` : "");

function lohnPanel(l) {
  if (!l) return "";
  if (!l.jahre?.length) return html`<section class="panel"><h2>Lohn</h2><p class="leer">${l.hinweis || "Noch keine Lohnabrechnungen in der Finanz-App."}</p></section>`;
  const jahre = [...l.jahre].sort((a, b) => b.jahr.localeCompare(a.jahr));      // neueste zuerst, ältere eingeklappt
  const max = Math.max(...jahre.map((j) => (j.lohn_brutto || 0) + (j.zusatz_brutto || 0)), 1);
  const zeile = (j) => html`<div class="kr-lohnzeile">
      <span class="zahlen">${j.jahr}</span><span class="kr-ag">${j.arbeitgeber || ""}</span>
      <span class="kr-balken"><i style="width:${(100 * (j.lohn_brutto || 0)) / max}%"></i><i class="zusatz" style="width:${(100 * (j.zusatz_brutto || 0)) / max}%"></i></span>
      <span class="zahlen">${geld((j.lohn_brutto || 0) + (j.zusatz_brutto || 0), j.waehrung)}${j.geschaetzt ? html` <span class="leise-text" title="${T("hochgerechnet aus den vorhandenen Monaten")}">~</span>` : ""}</span>
      <span class="leise-text zahlen">${tr`${j.monate} Mt.`}</span></div>`;
  const neu = jahre.filter((j) => +j.jahr >= +jahre[0].jahr - 5), alt = jahre.filter((j) => !neu.includes(j));
  return html`<section class="panel"><div class="panelkopf"><h2>Lohn je Jahr</h2>
      ${l.letzter_monat ? html`<span class="leise-text">${tr`Zuletzt ${monat(l.letzter_monat.monat)}: brutto ${geld(l.letzter_monat.brutto, l.letzter_monat.waehrung)}, netto ${geld(l.letzter_monat.netto, l.letzter_monat.waehrung)}`}</span>` : ""}</div>
    <div class="kr-lohn">${neu.map(zeile)}</div>
    ${alt.length ? html`<details><summary>${tr`Frühere Jahre (${alt.length})`}</summary><div class="kr-lohn">${alt.map(zeile)}</div></details>` : ""}
    <small class="leise-text">Brutto aus den Lohnabrechnungen der Finanz-App; heller Teil: Boni und andere Zusätze.</small></section>`;
}

export default async function seiteKarriere(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Karriere …</div>`);
  const d = await api("karriere/uebersicht");
  if (!aktuell(t)) return;
  const laufend = d.bewerbungen.filter((b) => b.phase === "offen" || b.phase === "zusage");
  const rest = d.bewerbungen.filter((b) => !laufend.includes(b));
  const bewerbung = (b) => html`<div class="zeile kr-bewerbung">
      <div>${entLink(b.id, b.name)} <span class="marke-pille ${b.phase === "zusage" ? "aktuell" : b.phase === "offen" ? "bald" : "ehemalig"}">${T(PHASE[b.phase])}</span>
        ${b.mit?.length ? html`<span class="leise-text"> · ${b.mit.map((m) => m.name).join(", ")}</span>` : ""}
        ${[b.stelle, b.ort, b.gehalt].some(Boolean) ? html`<div class="klein">${[b.stelle, b.ort, b.gehalt].filter(Boolean).join(" · ")}</div>` : ""}
        ${b.stand ? html`<div class="klein leise-text">${b.stand}</div>` : ""}
        ${b.fristen?.length ? b.fristen.map(fristZeile) : ""}</div>
      <span class="leise-text zahlen">${datum(b.zuletzt)} · ${tr`${b.dokumente} Dok.`}</span></div>`;
  const av = d.arbeitsvertrag;
  zeichne(main, html`<div class="seite">
    <div class="seitenkopf"><h1>Karriere</h1><span class="leise-text">Stelle, Bewerbungen und Lebenslauf aus deinen Dokumenten.</span></div>
    <section class="panel"><h2>Aktuelle Stelle</h2>
      ${av ? html`<div class="zeile"><div>${entLink(av.id, av.name, "Vertrag")} <span class="leise-text">${zeitraum(av.zeit)}</span>
          <div class="kr-eig">${av.eigenschaften.map((e) => html`<span><b>${e.name}</b> ${e.wert}</span>`)}</div>
          ${av.fristen.map(fristZeile)}</div></div>`
        : html`<p class="leer">Kein laufender Arbeitsvertrag im Graph.</p>`}
    </section>
    ${lohnPanel(d.lohn)}
    <section class="panel"><div class="panelkopf"><h2>Bewerbungen <span class="leise-text zahlen">${laufend.length}</span></h2>
      <span class="leise-text">${tr`Ohne neues Dokument seit 90 Tagen gilt eine Bewerbung als ruhend.`}</span></div>
      ${laufend.length ? laufend.map(bewerbung) : html`<p class="leer">Keine laufende Bewerbung.</p>`}
      ${rest.length ? html`<details><summary>${tr`Ruhend und abgeschlossen (${rest.length})`}</summary>${rest.map(bewerbung)}</details>` : ""}
    </section>
    ${d.recruiter.length ? html`<section class="panel"><h2>Personalvermittler</h2><div class="chips">${d.recruiter.map((r) => entLink(r.id, r.name, r.typ))}</div>
      <small class="leise-text">Mit Kontakt in den letzten 18 Monaten, häufigste zuerst.</small></section>` : ""}
    <section class="panel"><h2>Lebenslauf</h2>
      ${d.lebenslauf.length ? d.lebenslauf.map((z) => html`<div class="zeile"><div>${entLink(z.id, z.name)} <span class="leise-text">${T(z.art === "arbeit" ? "Arbeit" : "Ausbildung")}</span></div>
        <span class="leise-text zahlen">${zeitraum(z)}${z.aktuell ? html` <span class="marke-pille aktuell">${T("aktuell")}</span>` : ""}</span></div>`)
        : html`<p class="leer">Noch kein Lebenslauf: Er entsteht aus der Seite Zeit, sobald der Graph Arbeit und Ausbildung kennt.</p>`}
    </section>
  </div>`);
}
