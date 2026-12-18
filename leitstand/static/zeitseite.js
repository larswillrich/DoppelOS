// Zeit: alles Wichtige einer Person über die Jahre, je Lebensbereich eine Spur (Arbeit, Wohnen, Ausbildung, Versicherungen,
// Konten, Fahrzeuge). Jeder Eintrag ist ein Balken von–bis; Laufendes reicht bis heute. Daten: /api/zeitstrahl (zeit.zeitstrahl).
import { api, html, zeichne, aktuell } from "/app.js";
import { T, tr } from "/sprache.js";

const j = (x) => (x ? Number(String(x).slice(0, 4)) : null);
const kurz = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

export async function seiteZeit(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Zeitstrahl …</div>`);
  let d;
  try { d = await api("zeitstrahl?id=" + (Number(q.get("p")) || 0)); } catch (e) {
    if (aktuell(t)) zeichne(main, html`<div class="seite"><div class="fehlerbox">Nicht geladen: ${e.message}</div></div>`);
    return;
  }
  if (!aktuell(t)) return;
  const heute = new Date().getFullYear(), alle = d.spuren.flatMap((s) => s.eintraege);
  const start = Math.max(Math.min(heute, ...alle.map((x) => j(x.von) ?? heute)), heute - 45), spanne = heute - start + 1;
  const links = (v) => `${(((v - start) / spanne) * 100).toFixed(2)}%`;
  const breite = (v, b) => `${Math.max(1.2, ((b - v + 1) / spanne) * 100).toFixed(2)}%`;
  const person = Number(q.get("p")) || d.personen?.[0]?.id;
  const zeile = (x) => {
    const v = Math.max(start, j(x.von) ?? start), b = x.aktuell ? heute : Math.max(v, j(x.bis) ?? v);
    const text = `${x.name}: ${j(x.von) ?? "?"}–${x.aktuell ? (x.bis ? tr`läuft bis ${String(x.bis).slice(0, 7)}` : T("heute")) : j(x.bis) ?? "?"}`;
    return html`<div class="zs-zeile">
      <a class="zs-name" href="#/graph?e=${x.id}" title="Im Graph öffnen">${kurz(x.name, 40)}</a>
      <span class="zs-spur"><a class="zs-balken ${x.status || ""}" href="#/graph?e=${x.id}" style="left:${links(v)};width:${breite(v, b)}" data-tipp="${text}"></a></span>
      <span class="zs-jahre zahlen">${j(x.von) ?? "?"}–${x.aktuell ? "heute" : String(j(x.bis) ?? "?").slice(-2)}</span></div>`;
  };
  const spur = (s) => {
    const unter = [...new Set(s.eintraege.map((x) => x.unter || ""))];
    return html`<section class="panel zs-gruppe"><h2>${s.titel} <span class="leise-text klein zahlen">${s.eintraege.filter((x) => x.aktuell).length} laufend · ${s.eintraege.length} gesamt</span></h2>
      ${unter.map((u) => html`${u ? html`<div class="za-titel">${T(u, "kat")}</div>` : ""}${s.eintraege.filter((x) => (x.unter || "") === u).map(zeile)}`)}</section>`;
  };
  const jahre = [];
  for (let y = start + ((5 - (start % 5)) % 5); y <= heute; y += spanne > 30 ? 5 : 2) jahre.push(y);
  zeichne(main, html`<div class="seite zs">
    <div class="seitenkopf"><h1>Zeit</h1><span class="leise-text">Arbeit, Wohnen, Ausbildung, Versicherungen, Konten und Fahrzeuge über die Jahre. Laufendes reicht bis heute, Früheres ist grau. Klick öffnet den Eintrag im Graph.</span></div>
    ${d.personen?.length > 1 ? html`<div class="chips">${d.personen.map((p) => html`<a class="chip" href="#/zeit?p=${p.id}" aria-pressed="${String(p.id === person)}"><span>${p.id === d.personen[0].id ? "Ich" : `${p.name.split(" ")[0]} (${T(p.rolle)})`}</span></a>`)}</div>` : ""}
    ${d.hinweise?.length ? html`<div class="panel zs-hinweise">${d.hinweise.map((h) => html`<div>⚠ ${h}</div>`)}</div>` : ""}
    <div class="zs-achse zahlen"><span></span><span class="zs-skala">${jahre.map((y) => html`<i style="left:${links(y)}">${y}</i>`)}<b style="left:${links(heute)}">heute</b></span><span></span></div>
    ${d.spuren.length ? d.spuren.map(spur) : html`<p class="leer">Noch keine Zeitangaben für diese Person.</p>`}
  </div>`);
}
