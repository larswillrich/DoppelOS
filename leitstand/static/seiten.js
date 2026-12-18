// Bibliothek, Suche, Fristen, Ziele.
import { api, html, zeichne, aktuell, datum, dokLink, entLink, fristZeile, ordnername } from "/app.js";
import { T, tr } from "/sprache.js";

const grossenText = (b) => (!b ? "" : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} kB`);
const fach = (o) => html`<a class="fach" href="#/bibliothek?pfad=${encodeURIComponent(o.pfad)}"><b>${ordnername(o.name)}${/^(Inbox|Archive)$/.test(ordnername(o.name)) && o.pfad.includes("/") ? ` (${o.pfad.startsWith("career") ? "Beruf" : "Privat"})` : ""}</b>
  <span class="leise-text klein zahlen">${o.n} Dok.${o.zuletzt ? tr` · zuletzt ${datum(o.zuletzt)}` : ""}</span></a>`;

// ---------------------------------------------------------------- Bibliothek
export async function seiteBibliothek(main, q, t) {
  const pfad = q.get("pfad");
  zeichne(main, html`<div class="laden">Lade …</div>`);
  if (!pfad) {
    const r = await api("regale");
    if (!aktuell(t)) return;
    zeichne(main, html`<div class="seite">
      <div class="seitenkopf"><h1>Bibliothek</h1><span class="leise-text">Dein ganzes Know-how, geordnet nach Regal. Jedes Dokument führt zurück in den Graph.</span></div>
      ${r.map((x) => html`<section class="gruppe"><h2>${x.titel}</h2><div class="regal">${x.ordner.filter((o) => o.n).map(fach)}</div></section>`)}
    </div>`);
    return;
  }
  const d = await api("baum?pfad=" + encodeURIComponent(pfad));
  if (!aktuell(t)) return;
  const teile = d.pfad.split("/");
  zeichne(main, html`<div class="seite">
    <nav class="pfadleiste" aria-label="Pfad"><a href="#/bibliothek">Bibliothek</a>
      ${teile.map((x, i) => { const p = teile.slice(0, i + 1).join("/"); return html`<span class="leise-text">/</span> ${i === teile.length - 1 ? html`<b>${ordnername(x)}</b>` : html`<a href="#/bibliothek?pfad=${encodeURIComponent(p)}">${ordnername(x)}</a>`}`; })}
    </nav>
    ${d.ordner.length ? html`<div class="regal">${d.ordner.map(fach)}</div>` : ""}
    <section class="panel">
      <div class="panelkopf"><h2>Dokumente in diesem Ordner (${d.dokumente_gesamt})</h2><a class="klein" href="#/suche?bereich=${encodeURIComponent(d.pfad)}">In diesem Bereich suchen →</a></div>
      ${d.dokumente.length > 8 ? html`<div class="filterreihe"><input type="search" id="bfilter" placeholder="Name oder Inhalt filtern …" aria-label="Dokumente filtern"></div>` : ""}
      <div id="bliste"></div>
    </section>
  </div>`);
  const liste = document.getElementById("bliste");
  const zeigen = (f) => {
    const n = (f || "").toLowerCase();
    const l = n ? d.dokumente.filter((x) => `${x.name} ${x.zusammenfassung} ${x.typ} ${T(x.typ)}`.toLowerCase().includes(n)) : d.dokumente;
    zeichne(liste, l.length ? l.map((x) => html`<div class="zeile">${dokLink(x.pfad, x.name)}
      ${x.zusammenfassung ? html`<div class="zus">${x.zusammenfassung}</div>` : ""}
      <div class="meta zahlen">${x.typ ? html`<span>${x.typ}</span>` : ""}<span>${datum(x.datum)}</span><span>${grossenText(x.groesse)}</span></div></div>`)
      : html`<p class="leer">${d.dokumente_gesamt ? "Kein Dokument passt zum Filter." : "Hier liegen nur Unterordner."}</p>`);
  };
  zeigen();
  document.getElementById("bfilter")?.addEventListener("input", (ev) => zeigen(ev.target.value));
}

// ---------------------------------------------------------------- Suche
export async function seiteSuche(main, q, t) {
  const frage = q.get("q") || "", bereich = q.get("bereich") || "", von = q.get("von") || "", bis = q.get("bis") || "";
  
  const kopf = html`
    <div class="seitenkopf"><h1>Suche</h1><span class="leise-text">Findet nach Bedeutung und Stichwort, auf Deutsch und Englisch.</span></div>
    <form class="filterreihe" id="sform">
      <input type="search" name="q" value="${frage}" placeholder="Frage oder Stichworte …" aria-label="Suchbegriff">
      <input type="text" name="bereich" value="${bereich}" placeholder="Bereich, z.B. personal/06_Insurance" aria-label="Bereich" style="width:260px">
      <label class="klein">Von <input type="text" name="von" value="${von}" placeholder="JJJJ-MM" style="width:90px"></label>
      <label class="klein">Bis <input type="text" name="bis" value="${bis}" placeholder="JJJJ-MM" style="width:90px"></label>
      <button class="knopf haupt" type="submit">Suchen</button>
    </form>`;
  zeichne(main, html`<div class="seite">${kopf}<div id="streffer">${frage ? html`<div class="laden">Suche läuft …</div>` : html`<p class="leer">Gib oben einen Begriff ein, zum Beispiel eine Policennummer oder „Kündigungsfrist Mietvertrag“.</p>`}</div></div>`);
  document.getElementById("sform").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const p = new URLSearchParams();
    for (const [k, v] of new FormData(ev.target)) if (String(v).trim()) p.set(k, String(v).trim());
    const neu = "#/suche?" + p.toString();
    if (neu === location.hash) seiteSuche(main, p, t); else location.hash = neu;
  });
  if (!frage) return;
  const p = new URLSearchParams({ q: frage });
  if (bereich) p.set("bereich", bereich);
  if (von) p.set("von", von);
  if (bis) p.set("bis", bis);
  const d = await api("suche?" + p.toString());
  if (!aktuell(t)) return;
  zeichne(document.getElementById("streffer"), html`
    ${d.modus === "stichwort" ? html`<p class="klein"><span class="sym-warn">●</span> Ollama ist nicht erreichbar, deshalb nur Stichwortsuche.</p>` : ""}
    <div class="gruppe">
    ${d.entitaeten.length ? html`<section class="panel"><h2>Im Graph</h2><div class="chips">${d.entitaeten.map((e) => entLink(e.id, e.name, e.typ))}</div></section>` : ""}
    <section class="panel">
      <h2>Dokumente (${d.dokumente.length})</h2>
      ${d.dokumente.length ? d.dokumente.map((x) => html`<div class="zeile">
        ${dokLink(x.pfad)}
        <div class="meta zahlen">${x.typ ? html`<span>${x.typ}</span>` : ""}${x.datum ? html`<span>${datum(x.datum)}</span>` : ""}<span class="pfad">${x.pfad.split("/").slice(0, -1).join("/")}</span></div>
        ${x.zusammenfassung ? html`<div class="zus">${x.zusammenfassung}</div>` : ""}
        ${x.abschnitte?.[0] ? html`<details><summary>Fundstelle</summary><pre class="roh">${x.abschnitte[0]}</pre></details>` : ""}
      </div>`) : html`<p class="leer">Nichts gefunden. Versuche andere Begriffe oder lasse Bereich und Datum weg.</p>`}
    </section></div>`);
}

// ---------------------------------------------------------------- Fristen
const ZEITEN = [["alle", "Alle offenen"], ["ueber", "▲ Überfällig"], ["7", "Nächste 7 Tage"], ["30", "Nächste 30 Tage"], ["spaeter", "Später"], ["ohne", "Ohne Datum"], ["bearbeitet", "Bearbeitet"]];
// To-dos (art todo) stehen getrennt von Fristen & Terminen; ?art=frist meint beide datierbaren Arten.
const ARTEN = [["", "Alle"], ["frist", "Fristen & Termine"], ["todo", "To-dos"]];
const ABSCHNITT = { frist: "Fristen & Termine", todo: "To-dos" };
const artVon = (f) => (f.art === "todo" ? "todo" : "frist");
const zeitPasst = (f, z) => {
  if (z === "bearbeitet") return f.status !== "offen" && f.status !== "ruhend";
  if (f.status !== "offen") return false;      // ruhende haben einen eigenen Abschnitt
  if (z === "ueber") return f.tage != null && f.tage < 0;
  if (z === "7") return f.tage != null && f.tage >= 0 && f.tage <= 7;
  if (z === "30") return f.tage != null && f.tage >= 0 && f.tage <= 30;
  if (z === "spaeter") return f.tage != null && f.tage > 30;
  if (z === "ohne") return f.datum == null;
  return true;
};

export async function seiteFristen(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Fristen …</div>`);
  const d = await api("fristen");
  if (!aktuell(t)) return;
  const art = q.get("art");
  const zustand = { zeit: q.get("zeit") || "alle", ziel: q.get("ziel") || "", art: ABSCHNITT[art] ? art : "", text: "", ruhendOffen: false };
  zeichne(main, html`<div class="seite">
    <div class="seitenkopf"><h1>Fristen &amp; To-dos</h1><span class="leise-text">Aus allen Dokumenten erkannt. Mit ✓ erledigt, mit ✕ hinfällig. Beides lässt sich rückgängig machen.</span></div>
    <div class="filterreihe" id="ffilter">
      <div class="chips" id="farten"></div>
      <div class="chips" id="fzeiten"></div>
      <select id="fziel" aria-label="Ziel"><option value="">Alle Ziele</option>${d.ziele.map((z) => html`<option value="${z}" ${z === zustand.ziel ? html`selected` : ""}>${z}</option>`)}<option value="-">Ohne Ziel</option></select>
      <input type="search" id="ftext" placeholder="Text filtern …" aria-label="Text filtern">
    </div>
    <div id="fliste" style="display:grid;gap:22px"></div>
  </div>`);
  const basis = (f) => (!zustand.ziel || (zustand.ziel === "-" ? !f.ziel : f.ziel === zustand.ziel))
    && (!zustand.text || (f.was + " " + (f.bezug || "") + " " + (f.betrag || "")).toLowerCase().includes(zustand.text.toLowerCase()));
  const artPasst = (f, a) => !a || artVon(f) === a;
  const liste = (l, leer) => (l.length ? l.map(fristZeile) : html`<p class="leer">${leer}</p>`);
  const zeigen = () => {
    // Zähler folgen Ziel- und Textfilter; die Art-Zähler zusätzlich dem Zeitfilter
    const passend = d.fristen.filter(basis);
    zeichne(document.getElementById("farten"), ARTEN.map(([k, l]) => html`<button class="chip" type="button" data-art="${k}" aria-pressed="${String(k === zustand.art)}"><span>${l} <span class="zahlen">${passend.filter((f) => artPasst(f, k) && zeitPasst(f, zustand.zeit)).length}</span></span></button>`));
    zeichne(document.getElementById("fzeiten"), ZEITEN.map(([k, l]) => html`<button class="chip" type="button" data-zeit="${k}" aria-pressed="${String(k === zustand.zeit)}"><span>${l} <span class="zahlen">${passend.filter((f) => artPasst(f, zustand.art) && zeitPasst(f, k)).length}</span></span></button>`));
    const abschnitte = (zustand.art ? [zustand.art] : ["frist", "todo"]).map((a) => {
      const l = passend.filter((f) => artVon(f) === a && zeitPasst(f, zustand.zeit));
      return html`<section class="panel"><div class="panelkopf"><h2>${ABSCHNITT[a]} <span class="leise-text zahlen">${l.length}</span></h2></div>
        ${liste(l, a === "todo" ? "Kein To-do passt zu diesen Filtern." : "Keine Frist und kein Termin passt zu diesen Filtern.")}</section>`;
    });
    // Ruhende To-dos: ohne Datum und Quelle älter als 60 Tage; eingeklappt, nur bei Filtern, zu denen sie passen
    const ruhend = zustand.art !== "frist" && ["alle", "ohne"].includes(zustand.zeit) ? passend.filter((f) => f.status === "ruhend") : [];
    zeichne(document.getElementById("fliste"), html`${abschnitte}
      ${ruhend.length ? html`<section class="panel"><details id="fruhend" ${zustand.ruhendOffen ? html`open` : ""}>
        <summary>Ruhend (automatisch: ohne Datum oder als To-do seit über 30 Tagen) <span class="zahlen">${ruhend.length}</span></summary>
        <p class="leise-text klein">Diese To-dos stammen aus älteren Dokumenten und haben kein Datum. „Wieder öffnen“ holt eines zurück in die offene Liste.</p>
        ${ruhend.map(fristZeile)}</details></section>` : ""}`);
    const det = document.getElementById("fruhend");
    if (det) det.ontoggle = () => { zustand.ruhendOffen = det.open; };
  };
  zeigen();
  document.getElementById("ffilter").addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-zeit], button[data-art]"); if (!b) return;
    if (b.dataset.zeit != null) zustand.zeit = b.dataset.zeit;
    else zustand.art = b.dataset.art;
    zeigen();
  });
  document.getElementById("fziel").onchange = (ev) => { zustand.ziel = ev.target.value; zeigen(); };
  document.getElementById("ftext").oninput = (ev) => { zustand.text = ev.target.value; zeigen(); };
}

// ---------------------------------------------------------------- Ziele
function markdown(text) {
  // Bewusst klein: Überschriften, Listen, fett, Code. Alles wird zuerst maskiert.
  const inline = (x) => html`${x}`.s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  const bloecke = [];
  for (const z of text.split("\n")) {
    const letzter = bloecke[bloecke.length - 1];
    const h = z.match(/^(#{1,3})\s+(.*)/);
    if (h) bloecke.push({ art: `h${h[1].length}`, t: h[2] });
    else if (/^\s*- /.test(z)) bloecke.push({ art: "li", t: z.replace(/^\s*- /, "") });
    else if (!z.trim()) bloecke.push({ art: "leer" });
    else if (letzter && (letzter.art === "li" || letzter.art === "p")) letzter.t += " " + z.trim();
    else bloecke.push({ art: "p", t: z });
  }
  let aus = "", liste = false;
  for (const b of bloecke) {
    if (b.art === "li" && !liste) { aus += "<ul>"; liste = true; }
    if (b.art !== "li" && liste) { aus += "</ul>"; liste = false; }
    if (b.art !== "leer") aus += `<${b.art}>${inline(b.t)}</${b.art}>`;
  }
  if (liste) aus += "</ul>";
  return { s: aus };
}

export async function seiteZiele(main, _q, t) {
  zeichne(main, html`<div class="laden">Lade Ziele …</div>`);
  const d = await api("ziele");
  if (!aktuell(t)) return;
  const roh = markdown(d.text);
  const inhalt = document.createElement("div");
  inhalt.className = "prosa";
  inhalt.innerHTML = roh.s;
  zeichne(main, html`<div class="seite">
    <div class="seitenkopf"><h1>Ziele</h1><span class="leise-text">Diese Seite zeigt <code>_System/Ziele/Ziele.md</code>. Ändern kannst du sie nur in der Datei, damit dort die einzige Fassung bleibt.</span></div>
    <div class="zweispaltig">
      <section class="panel" id="zieletext"></section>
      <section class="panel">
        <h2>Letzte Analysen gegen deine Ziele</h2>
        ${d.analyse.length ? d.analyse.map((a, i) => html`<details ${i === 0 ? html`open` : ""}><summary>${a.titel}${a.dateien.length ? ` (${a.dateien.length} ${a.dateien.length === 1 ? "Datei" : "Dateien"})` : ""}</summary>
          <pre class="roh">${a.text}</pre></details>`) : html`<p class="leer">Noch keine Analyse vorhanden.</p>`}
      </section>
    </div>
  </div>`);
  document.getElementById("zieletext").append(inhalt);
}
