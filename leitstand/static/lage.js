// Startseite: Was braucht mich jetzt, je Ziel? Das Lagebild in der Mitte ist ein Ausschnitt des Knowledge Graphs.
import { api, html, profilLaden, zeichne, aktuell, datum, dokLink, entLink, fristZeile, ordnername, ikon, zeitText } from "/app.js";
import { stil, fcoseLaden, kurz, FORM } from "/gstil.js";
import { T, tr, DATUM, ZAHL } from "/sprache.js";

const WOCHENTAG = new Intl.DateTimeFormat(DATUM, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const alterTage = (s) => (s ? Math.floor((Date.now() - new Date(s.replace(" ", "T") + (s.length > 10 ? "Z" : "")).getTime()) / 864e5) : null);

function lampen(s, p) {
  const eingang = Object.values(s.eingang).reduce((a, b) => a + b, 0);
  const idx = alterTage(s.index.zuletzt);
  const zeile = (art, name, text, tipp) => html`<span class="lampe" data-tipp="${tipp}"><span class="sym sym-${art}">${art === "gut" ? "✓" : art === "warn" ? "●" : "▲"}</span><b>${name}</b> ${text}</span>`;
  const details = Object.entries(s.eingang).filter(([, n]) => n).map(([k, n]) => `${k}: ${n}`).join(", ");
  const unsortiert = Object.keys(s.eingang).some((k) => !k.includes("/") && s.eingang[k]);
  const hinweis = T(unsortiert ? "Der nächste Lauf sortiert die Eingangsordner ein. Dateien in den 00_Inbox-Ordnern von Hand prüfen." : "Diese Dateien in den 00_Inbox-Ordnern von Hand prüfen.");
  return [
    idx == null ? zeile("krit", "Index", "leer", "Noch nichts indexiert")
      : zeile(idx > 7 ? "warn" : "gut", "Index", idx === 0 ? "heute" : tr`vor ${idx} T.`, tr`${s.index.dokumente} Dokumente. ${idx > 7 ? "Ablage-Komplett.command starten." : ""}`),
    zeile(s.graph.ausstehend ? "warn" : "gut", "Graph", s.graph.ausstehend ? tr`${s.graph.ausstehend} offen` : "aktuell",
      s.graph.ausstehend ? "Dokumente warten auf die Graph-Extraktion: ./wissen_aktualisieren.py --graph" : tr`${s.graph.dokumente_im_graph} Dokumente erfasst`),
    zeile(eingang ? "warn" : "gut", "Eingang", eingang ? tr`${eingang} warten` : "leer", eingang ? `${details}. ${hinweis}` : "Alle Eingangsordner sind leer"),
    p.mails === false ? "" : zeile(!s.mail || alterTage(s.mail) > 7 ? "warn" : "gut", "Mail", s.mail ? datum(s.mail.slice(0, 10)) : "kein Abruf", "Letzter protokollierter Mail-Abruf. Ablage-Komplett.command holt neue Mails."),
    zeile(s.ollama ? "gut" : "warn", "Suche", s.ollama ? "voll" : "nur Stichwort", s.ollama ? "Ollama läuft: Bedeutungs- und Stichwortsuche" : "Ollama läuft nicht. Die erste Suche versucht, es zu starten; sonst gilt die Stichwortsuche."),
  ];
}

const kachel = (href, titel, wert, fuss, sym, farbe, alarm) => html`
  <a class="kachel ${alarm ? "alarm" : ""}" href="${href}" style="--k:${farbe}"><span class="ikon">${ikon(sym)}</span><div class="titel">${titel}</div>
    <div class="wert" data-zahl="${wert}">${wert.toLocaleString(ZAHL)}</div><div class="fuss">${fuss}</div></a>`;
const gruss = () => { const h = new Date().getHours(); return h < 5 ? "Gute Nacht" : h < 11 ? "Guten Morgen" : h < 18 ? "Guten Tag" : "Guten Abend"; };

function zielKarte(z) {
  const n = z.naechste;
  return html`
    <article class="ziel">
      <div class="ziel-kopf"><span class="prio">${z.prio}</span><h2>${z.titel}</h2>${z.zusatz ? html`<span class="leise-text klein">${z.zusatz}</span>` : ""}</div>
      <p class="leitsatz">${z.leitsatz.replace(/\*\*/g, "")}</p>
      ${z.fristen_offen ? html`<div class="zielbalken" data-tipp="${z.ueberfaellig} überfällig von ${z.fristen_offen} offenen Fristen">
        <i style="width:${(z.ueberfaellig / z.fristen_offen) * 100}%;background:var(--krit)"></i><i style="width:${100 - (z.ueberfaellig / z.fristen_offen) * 100}%;background:var(--akzent);opacity:.55"></i></div>` : ""}
      <dl class="zahlen">
        <dt>Fristen</dt><dd><a href="#/fristen?ziel=${encodeURIComponent(z.titel)}">${z.fristen_offen} offen</a>${z.ueberfaellig ? html` · <span class="ueber-text">▲ ${z.ueberfaellig} überfällig</span>` : ""}</dd>
        <dt>Nächste</dt><dd>${n ? html`${datum(n.datum)}: ${kurz(n.was, 74)}` : html`<span class="leise-text">keine datierte Frist</span>`}</dd>
        <dt>Dokumente</dt><dd>${z.dokumente}${z.zuletzt ? tr` · zuletzt ${datum(z.zuletzt)}` : ""}</dd>
      </dl>
      ${z.fokus?.length ? html`<div class="chips">${z.fokus.map((f) => entLink(f.id, kurz(f.name, 30), f.typ))}</div>` : ""}
    </article>`;
}

function wochenChart(w) {
  const max = Math.max(1, ...w.map((x) => x.n));
  return html`
    <div class="saeulen" role="img" aria-label="Fristen je Woche, Details in der Fristenliste">
      ${w.map((x, i) => html`<a style="--i:${i}" class="saeule ${x.ueberfaellig ? "ueber" : ""}" href="#/fristen"
          data-tipp="${x.ueberfaellig ? tr`Überfällig: ${x.n}` : tr`KW ${x.kw}, ${x.label}–${x.bis}: ${x.n} ${T(x.n === 1 ? "Frist" : "Fristen", "anzahl")}`}"><i style="height:${x.n ? Math.max(3, (x.n / max) * 100) : 0}%"></i></a>`)}
    </div>
    <div class="achse zahlen">${w.map((x, i) => html`<span>${x.ueberfaellig ? "▲" : i % 3 === 1 ? x.label : ""}</span>`)}</div>
    <p class="klein leise-text">▲ = überfällig, danach je Woche ab Montag. Beschriftet ist jede dritte Woche.</p>`;
}

function bereichTabelle(b) {
  const max = Math.max(1, ...b.map((x) => x.n));
  return html`<div class="scrollbar" style="max-height:340px"><table>
    <thead><tr><th>Bereich</th><th class="rechts">Dokumente</th><th class="rechts">Fristen</th></tr></thead>
    <tbody>${b.map((x, i) => html`<tr>
      <td style="width:60%"><a href="#/bibliothek?pfad=${encodeURIComponent(x.pfad)}">${ordnername(x.pfad.split("/")[1])}</a> <span class="leise-text klein">${x.pfad.split("/")[0]}</span>
        <span class="zellbalken" style="animation-delay:${0.2 + Math.min(i, 20) * 0.03}s;width:${(x.n / max) * 100}%"></span></td>
      <td class="rechts zahlen">${x.n}</td><td class="rechts zahlen">${x.fristen || ""}</td></tr>`)}</tbody>
  </table></div>`;
}

// Feste Anordnung: je Ziel ein Cluster mit festen Plätzen um das Ziel, wichtigste Vorgänge zuerst. So überlagern sich die Beschriftungen nicht.
const PLAETZE = [[0, -92], [0, 80], [-185, -62], [185, -62], [-185, 62], [185, 62], [-225, 0], [225, 0], [-92, -128], [92, 118]];
function clusterPositionen(bild) {
  const pos = {};
  bild.knoten.filter((k) => k.ziel).forEach((z, i) => {
    const mx = (i % 3) * 570, my = Math.floor(i / 3) * 285;
    pos[z.id] = { x: mx, y: my };
    bild.kanten.filter((k) => k.ziel && k.t === z.id).forEach((k, j) => {
      const [dx, dy] = PLAETZE[j % PLAETZE.length];
      pos[k.s] = { x: mx + dx, y: my + dy };
    });
  });
  return pos;
}

function lagebildZeichnen(el, bild) {
  fcoseLaden();
  const pos = clusterPositionen(bild);
  const elemente = [
    ...bild.knoten.map((k) => ({
      data: { id: k.id, label: k.mehr ? `${kurz(T(k.n), 26)}  +${k.mehr}` : kurz(T(k.n), 30), t: k.t, eid: k.eid, ziel: k.ziel, g: k.ziel ? 30 : 16 + Math.min(26, (k.u * 3 + k.b) * 3) },
      classes: k.ziel ? "ziel" : k.u ? "ueber" : "",
    })),
    ...bild.kanten.map((k, i) => ({ data: { id: `k${i}`, source: k.s, target: k.t, w: k.ziel ? 1 : 1.5, lab: T(k.lab) || "" }, classes: k.ziel ? "zielkante" : "" })),
  ];
  const cy = cytoscape({
    container: el, elements: elemente, minZoom: 0.1, maxZoom: 2, boxSelectionEnabled: false,
    style: [...stil(), { selector: "node", style: { "font-size": 13, "text-max-width": 165 } }, { selector: "node.ziel", style: { "font-size": 15 } }],
    layout: { name: "preset", positions: (n) => pos[n.id()], fit: true, padding: 34 },
  });
  cy.on("tap", "node", (ev) => {
    const d = ev.target.data();
    location.hash = d.eid ? `#/graph?e=${d.eid}` : d.ziel === "Weitere" ? "#/fristen" : `#/fristen?ziel=${encodeURIComponent(d.ziel)}`;
  });
  cy.on("mouseover", "node", () => { el.style.cursor = "pointer"; });
  cy.on("mouseout", "node", () => { el.style.cursor = ""; });
  return () => cy.destroy();
}

export async function seiteLage(main, _q, t) {
  zeichne(main, html`<div class="laden">Lade Lage …</div>`);
  const [d, eigene, p] = await Promise.all([api("leitstand"), api("todos").then((x) => x.todos, () => []), profilLaden]);      // ohne eigene Liste läuft die Lage trotzdem
  if (!aktuell(t)) return;
  const s = d.system, z = d.zahl;
  const faellig = eigene.filter((x) => x.status === "rueckfrage" || (x.status === "offen" && x.tage != null && x.tage <= 7));
  const typenImBild = [...new Set(d.lagebild.knoten.map((k) => k.t).filter(Boolean))];
  zeichne(main, html`
    <div class="seite">
      <div class="seitenkopf">
        <div><p class="dachzeile">${WOCHENTAG.format(new Date(d.heute))}</p><h1>${p.rufname ? tr`${gruss()}, ${p.rufname}.` : gruss()}</h1></div>
        <div class="lampen">${lampen(s, p)}</div>
      </div>
      <div class="kacheln">
        ${kachel("#/fristen?zeit=ueber", "Überfällig", z.ueberfaellig, "brauchen eine Entscheidung", "warn", "var(--krit)", z.ueberfaellig > 0)}
        ${kachel("#/fristen?zeit=7", "Nächste 7 Tage", z.t7, "datierte Fristen", "uhr", "var(--warn)")}
        ${kachel("#/fristen?zeit=30", "Nächste 30 Tage", z.t30, z.fristen_ohne_datum ? tr`datierte, ${z.fristen_ohne_datum} Fristen ohne Datum` : "datierte Fristen", "kalender", "var(--akzent)")}
        ${kachel("#/fristen?art=todo", "Offene To-dos", z.todos, z.ruhend ? tr`${z.todos_ohne_datum} ohne Datum, ${z.ruhend} ruhend` : tr`${z.todos_ohne_datum} ohne Datum`, "frage", "#8e8e93")}
        ${kachel("#/bibliothek", "Dokumente", s.index.dokumente, tr`${s.graph.dokumente_im_graph.toLocaleString(ZAHL)} im Graph`, "dok", "var(--t-Vertrag)")}
        ${kachel("#/graph", "Graph", s.graph.entitaeten, tr`Entitäten, ${s.kanten.toLocaleString(ZAHL)} Verbindungen`, "netz", "var(--t-Projekt)")}
      </div>
      ${faellig.length ? html`<section class="panel">
        <div class="panelkopf"><h2>Meine To-dos: fällig bis in 7 Tagen und Rückfragen von Claude</h2><a class="klein" href="#/todos">Ganze Liste →</a></div>
        <div>${faellig.map((x) => html`<div class="frist"><div class="frist-zeit zahlen">${zeitText({ status: "offen", datum: x.faellig, tage: x.tage })}</div>
          <div><a class="frist-was" href="#/todos">${x.titel}</a>${x.status === "rueckfrage" ? html`<div class="leise-text">Frage von Claude: ${x.ergebnis}</div>` : ""}
          <div class="meta"><span>${x.wer === "claude" ? "Claude" : "Ich"}</span></div></div></div>`)}</div>
      </section>` : ""}
      <div class="lage">
        <section class="panel">
          <div class="panelkopf"><h2>Lagebild: Ziele und Vorgänge mit Handlungsbedarf (bis 30 Tage)</h2><a class="klein" href="#/graph">Ganzer Graph →</a></div>
          <div class="lagegraph" id="lagebild"></div>
          <div class="legende">
            ${typenImBild.map((x) => html`<span><i class="typ typ-${x}" style="--c:var(--t-${x})"></i>${x}</span>`)}
            <span><i class="ring"></i>überfällig</span>
            <span class="leise-text">Größe = Anzahl Fristen. +n = weitere Vorgänge. Klick öffnet den Vorgang.</span>
          </div>
        </section>
      </div>
      <div class="handeln">
        <section class="panel">
          <div class="panelkopf"><h2>Jetzt handeln</h2><span class="klein leise-text zahlen">${d.dringend.length} überfällig oder bis 14 Tage, zeitkritisches Ziel zuerst</span></div>
          <div class="scrollbar">${d.dringend.length ? d.dringend.map(fristZeile) : html`<p class="leer">Nichts überfällig und nichts in den nächsten 14 Tagen.</p>`}</div>
        </section>
        <section class="panel"><h2>Fristen je Woche</h2>${wochenChart(d.wochen)}</section>
      </div>
      <section class="zielreihe" aria-label="Ziele">${d.ziele.map(zielKarte)}</section>
      <div class="unten">
        <section class="panel">
          <h2>Laufende Verfahren</h2>
          <div class="liste scrollbar" style="max-height:340px">${d.verfahren.map((v) => html`<div class="zeile"><a href="#/graph?e=${v.id}">${v.name}</a>
            <div class="meta zahlen"><span>zuletzt ${datum(v.zuletzt)}</span><span>${v.dokumente} Dok.</span></div></div>`)}</div>
        </section>
        <section class="panel">
          <h2>Zuletzt indexiert</h2>
          <div class="liste scrollbar" style="max-height:340px">${d.neu.map((x) => html`<div class="zeile">${dokLink(x.pfad)}
            ${x.zusammenfassung ? html`<div class="zus">${x.zusammenfassung}</div>` : ""}<div class="meta zahlen"><span>${x.typ}</span><span>${datum(x.datum)}</span></div></div>`)}</div>
        </section>
      </div>
      ${d.doppeleintraege.length ? html`<section class="panel">
        <div class="panelkopf"><h2>Mögliche Doppeleinträge im Graph</h2><span class="klein leise-text">Entscheiden: Claude sagen „führ zusammen“ oder „verschieden“</span></div>
        <div class="liste scrollbar" style="max-height:260px">${d.doppeleintraege.map((v) => html`<div class="zeile">
          <a href="#/graph?e=${v.a}">${v.name_a}</a> · <a href="#/graph?e=${v.b}">${v.name_b}</a>
          <div class="meta zahlen"><span>${v.typ}</span><span>${v.grund}</span><span>[${v.a}–${v.b}]</span></div></div>`)}</div>
      </section>` : ""}
      <section class="panel"><div class="panelkopf"><h2>Wissenslandkarte: Dokumente und offene Fristen je Bereich</h2><a class="klein" href="#/bibliothek">Bibliothek →</a></div>${bereichTabelle(d.bereiche)}</section>
    </div>`);
  return lagebildZeichnen(document.getElementById("lagebild"), d.lagebild);
}
