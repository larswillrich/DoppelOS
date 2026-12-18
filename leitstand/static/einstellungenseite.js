// Einstellungen (wissen/einstellungen.py) und Einrichtung eines neuen Computers (wissen/einrichtung.py).
// Alles ausser Sprache, Hell/Dunkel und Profilbild sammelt sich in einem Entwurf und gilt erst mit „Speichern“.
import { html, zeichne, api, post, melde, aktuell, ikon, profilZeigen, profilbild, themaWahl, themaSetzen } from "/app.js";
import { T, tr, ENGLISCH, spracheSetzen } from "/sprache.js";

let entwurf = null;                                     // überlebt einen Seitenwechsel, bis gespeichert oder verworfen
try { entwurf = JSON.parse(sessionStorage.getItem("einstellungen")); sessionStorage.removeItem("einstellungen"); } catch { /* kein Entwurf */ }      // überlebt auch den Sprachwechsel, der die Seite neu lädt
const kopie = (x) => JSON.parse(JSON.stringify(x));
const wert = (o, weg) => weg.split(".").reduce((a, k) => a[k], o);

const feld = (titel, eingabe, hilfe) => html`<label class="es-feld"><span class="es-titel">${titel}</span><span class="es-wert">${eingabe}${hilfe ? html`<small>${hilfe}</small>` : ""}</span></label>`;
const text = (e, weg, platz = "") => html`<input type="text" data-f="${weg}" value="${wert(e, weg)}" placeholder="${platz}" autocomplete="off" spellcheck="false">`;
const zeilen = (e, weg, platz = "", hoehe = 3) => html`<textarea data-f="${weg}" data-art="zeilen" rows="${hoehe}" placeholder="${platz}" spellcheck="false">${wert(e, weg).join("\n")}</textarea>`;
const absatz = (e, weg, platz = "") => html`<textarea data-f="${weg}" rows="4" placeholder="${platz}">${wert(e, weg)}</textarea>`;
const wahl = (e, weg, werte) => html`<select data-f="${weg}">${werte.map(([k, l]) => html`<option value="${k}" ${wert(e, weg) === k ? html`selected` : ""}>${l}</option>`)}</select>`;
const schalter = (weg, an, titel, hilfe) => html`<label class="es-feld"><span class="es-titel">${titel}</span><span class="es-wert es-schalter"><small>${hilfe}</small><span class="schalter"><input type="checkbox" data-f="${weg}" data-art="schalter" ${an ? html`checked` : ""}></span></span></label>`;
const pfadfeld = (e, weg, titel, hilfe) => html`<div class="es-feld"><span class="es-titel">${titel}</span><span class="es-wert"><span class="es-pfad"><input type="text" data-f="${weg}" value="${wert(e, weg)}" aria-label="${titel}" spellcheck="false"><button class="knopf" type="button" data-waehlen="${weg}">Auswählen …</button></span><small>${hilfe}</small></span></div>`;
const segment = (name, werte, an) => html`<span class="es-segment" role="group">${werte.map(([k, l]) => html`<button type="button" data-segment="${name}" data-k="${k}" aria-pressed="${String(k === an)}">${l}</button>`)}</span>`;

// ---------------------------------------------------------------- Ordner der Ablage: jeder bekommt eine Aufgabe
const ROLLEN = [["bereich", "Bereich: hierhin wird einsortiert"], ["eingang", "Haupteingang: auch Unterordner"], ["neben", "Eingang: nur lose Dateien"], ["", "Nur durchsuchen"]];
const rolle = (a, o) => (a.bereiche.includes(o) ? "bereich" : a.eingang === o ? "eingang" : a.eingaenge.includes(o) ? "neben" : "");
function rolleSetzen(a, o, r) {
  const vorher = rolle(a, o);
  if (vorher === r) return;
  if (vorher === "eingang") { melde("Ein Haupteingang muss bleiben. Gib zuerst einem anderen Ordner diese Aufgabe."); return; }
  if (vorher === "bereich" && a.bereiche.length === 1) { melde("Mindestens ein Bereich muss bleiben."); return; }
  if (o === a.mails && r !== "neben") { melde("Hierhin legt der Mail-Abruf seine Dateien. Wähle dafür zuerst einen anderen Eingang."); return; }
  a.bereiche = a.bereiche.filter((x) => x !== o);
  a.eingaenge = a.eingaenge.filter((x) => x !== o);
  if (r === "bereich") a.bereiche.push(o);
  else if (r === "neben") a.eingaenge.push(o);
  else if (r === "eingang") { a.eingaenge.push(a.eingang); a.eingang = o; }
}

// Texte aus modul.json: Deutsch, oder Englisch aus dem Feld "en" (das Wörterbuch eines ausgeschalteten Moduls ist nicht geladen)
const mtext = (o, k) => (ENGLISCH && o.en?.[k]) || o[k] || "";

const MCP_ORT = { ordner: "im Ablageordner", alle: "für alle Ordner eingetragen", "": "nicht eingetragen" };

// ---------------------------------------------------------------- Ordnerauswahl
function ordnerWaehlen(start) {
  return new Promise((fertig) => {
    const d = document.createElement("dialog");
    d.className = "ordnerwahl";
    document.body.append(d);
    let pfad = start, ergebnis = null;
    const zeigen = async (p) => {
      let o;
      try { o = await api("ordnerwahl?pfad=" + encodeURIComponent(p)); } catch (e) { melde(e.message); if (!d.open) { d.remove(); fertig(null); } return; }
      pfad = o.pfad;
      zeichne(d, html`<h2>Ordner auswählen</h2>
        <div class="chips">${o.orte.map((x) => html`<button class="chip" type="button" data-zu-ordner="${x.pfad}"><span>${x.name}</span></button>`)}</div>
        <p class="ow-pfad">${pfad}</p>
        <div class="ow-liste">${pfad !== o.oben ? html`<button type="button" data-zu-ordner="${o.oben}">${ikon("hoch")}<span>Eine Ebene höher</span></button>` : ""}
          ${o.ordner.map((n) => html`<button type="button" data-zu-ordner="${pfad.replace(/\/$/, "")}/${n}">${ikon("bibliothek")}<span translate="no">${n}</span></button>`)}
          ${o.ordner.length ? "" : html`<p class="leer">Keine Unterordner.</p>`}</div>
        <div class="knopfreihe"><button class="knopf haupt" type="button" data-nimm>Diesen Ordner nehmen</button><button class="knopf leise" type="button" data-ab>Abbrechen</button></div>`);
      if (!d.open) d.showModal();
    };
    d.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.zuOrdner != null) zeigen(b.dataset.zuOrdner);
      else { if ("nimm" in b.dataset) ergebnis = pfad; d.close(); }
    });
    d.addEventListener("close", () => { d.remove(); fertig(ergebnis); });
    zeigen(start);
  });
}

// ---------------------------------------------------------------- Profilbild: quadratisch, oben angesetzt (dort ist das Gesicht)
async function bildLesen(datei) {
  const bild = await createImageBitmap(datei), k = Math.min(bild.width, bild.height), c = document.createElement("canvas");
  c.width = c.height = 512;
  c.getContext("2d").drawImage(bild, (bild.width - k) / 2, (bild.height - k) * 0.15, k, k, 0, 0, 512, 512);
  return c.toDataURL("image/jpeg", 0.9).split(",")[1];
}

export async function seiteEinstellungen(main, _q, t) {
  zeichne(main, html`<div class="laden">Lade Einstellungen …</div>`);
  let d = await api("einstellungen"), programme = null;
  if (!aktuell(t)) return;
  let e = entwurf || kopie(d.einstellungen);
  e.sprache = d.einstellungen.sprache;                  // wird sofort gespeichert, nicht über den Entwurf
  const geaendert = () => JSON.stringify(e) !== JSON.stringify(d.einstellungen);
  if (!e.eingerichtet && !e.profil.name) e.profil.name = d.vorschlag || "";

  zeichne(main, html`<div class="seite es" id="einstellungen"><div class="seitenkopf" id="es-kopf"></div><div id="es-inhalt" class="es-inhalt"></div>
    <div class="es-leiste" id="es-leiste" hidden><span>Ungespeicherte Änderungen</span><button class="knopf leise" type="button" data-was="verwerfen">Verwerfen</button><button class="knopf haupt" type="button" data-was="speichern">Speichern</button></div></div>`);
  const seite = document.getElementById("einstellungen");

  const leiste = () => {
    const neu = !d.einstellungen.eingerichtet;
    entwurf = geaendert() ? e : null;
    document.getElementById("es-leiste").hidden = !neu && !geaendert();
    seite.querySelector("#es-leiste span").textContent = T(neu ? "Alles lässt sich später ändern." : "Ungespeicherte Änderungen");
    seite.querySelector("[data-was=verwerfen]").hidden = neu;
    seite.querySelector("[data-was=speichern]").textContent = T(neu ? "Speichern und einrichten" : "Speichern");
  };

  const zeigen = () => {
    const a = e.ablage, neu = !d.einstellungen.eingerichtet;
    const ordner = [...new Set([...a.bereiche, a.eingang, ...a.eingaenge, ...(a.ordner === d.einstellungen.ablage.ordner ? d.vorhanden || [] : [])])];
    const offen = new Set([...seite.querySelectorAll("details[open]")].map((x) => x.dataset.name));
    const auf = (name) => (offen.has(name) ? html`open` : "");
    zeichne(document.getElementById("es-kopf"), neu
      ? html`<h1>Willkommen bei DoppelOS</h1><span class="leise-text">Drei Angaben genügen für den Anfang: dein Name, der Ordner für deine Dokumente und die Ordner, aus denen DoppelOS neue Dateien holt. Was schon in der Ablage liegt, bleibt, wo es ist.</span>`
      : html`<h1>Einstellungen</h1><span class="leise-text">Gelten nur auf diesem Computer. Gespeichert in <code>${d.datei}</code></span>`);
    zeichne(document.getElementById("es-inhalt"), html`
      ${d.laeuft ? html`<div class="es-hinweis">Gerade läuft eine Ablage. Name, Ordner und Regeln lassen sich danach speichern.</div>` : ""}
      ${!neu && d.fehlt.length ? html`<section class="panel es-fehlt"><h2>In deiner Ablage fehlt noch etwas</h2><p>DoppelOS braucht diese Ordner und Grunddateien. Angelegt wird nur, was fehlt.</p>
        <p class="es-liste" translate="no">${d.fehlt.join(" · ")}</p><div class="knopfreihe"><button class="knopf haupt" type="button" data-was="anlegen">Fehlendes anlegen</button></div></section>` : ""}

      <section class="panel"><h2>Profil</h2>
        <div class="es-profil">${profilbild(d.profil, "gross")}<div><div class="knopfreihe"><label class="knopf">Foto wählen …<input type="file" accept="image/*" id="es-foto" hidden></label>
          ${d.profil.bild ? html`<button class="knopf leise" type="button" data-was="bild-weg">Entfernen</button>` : ""}</div><small>Bleibt auf diesem Computer.</small></div></div>
        ${feld("Name", text(e, "profil.name", "Vor- und Nachname"), "So steht dein Name in den Dokumenten. Daran erkennt DoppelOS, was dich betrifft.")}
        ${feld("Rufname", text(e, "profil.rufname"))}
        ${feld("Wohnort", text(e, "profil.ort", "z.B. Bern, Schweiz"))}
        ${feld("Adresszeilen", zeilen(e, "profil.adresse", "", 2), "Strasse ohne Hausnummer, PLZ und Ort, je eine Zeile. Sie stehen auf jedem Brief und werden beim Vergleichen übergangen.")}
        ${feld("Familie im Haushalt", zeilen(e, "profil.haushalt", "", 2), "Voller Name, je eine Zeile. Auch ihre Fristen werden erfasst.")}
      </section>

      <section class="panel"><h2>Darstellung</h2>
        <div class="es-feld"><span class="es-titel">Sprache</span><span class="es-wert">${segment("sprache", [["de", "Deutsch"], ["en", "English"]], ENGLISCH ? "en" : "de")}<small>Gilt für Website und Menüleiste. Inhalte aus Dokumenten bleiben, wie sie sind.</small></span></div>
        <div class="es-feld"><span class="es-titel">Erscheinungsbild</span><span class="es-wert">${segment("thema", [["", "Automatisch"], ["light", "Hell"], ["dark", "Dunkel"]], themaWahl())}</span></div>
      </section>

      <section class="panel"><h2>Land und Region</h2><p class="leise-text">Das Land bringt Währung, Zeitzone, Zahlenformat und seine Fachbegriffe mit (Länderpakete in <code>pakete/laender/</code>). Leere Felder übernimmt es.</p>
        ${(() => { const p = d.laender.find((x) => x.land === (e.region.land || d.region.land)) || {}, name = (x) => (ENGLISCH ? x.name.en : x.name.de) || x.land;
          return html`
        ${feld("Land", wahl(e, "region.land", [["", d.region.land ? tr`Aus dem Wohnort (${name(p)})` : "Keins"], ...d.laender.map((x) => [x.land, name(x)])]), "Gilt für Finanzen, Kalender und Gerätedaten.")}
        ${feld("Weitere Länder", zeilen(e, "region.weitere", d.laender.map((x) => x.land).join(", "), 1), "Kürzel, je eine Zeile. Ihre Fachbegriffe helfen beim Einordnen von Dokumenten aus diesen Ländern.")}
        ${feld("Währung", text(e, "region.waehrung", p.waehrung || "EUR"), "Basiswährung der Finanzen, z.B. CHF oder EUR.")}
        ${feld("Zeitzone", text(e, "region.zeitzone", p.zeitzone || "Europe/Berlin"))}
        ${feld("Zahlenformat", text(e, "region.zahlenformat", p.zahlenformat || "de-DE"), "Sprache und Land, z.B. de-CH (10’000.50) oder de-DE (10.000,50).")}`; })()}
      </section>

      <section class="panel"><h2>App und Module</h2><p class="leise-text">Was du nicht brauchst, verschwindet aus Navigation und Menüleiste. Vorhandene Daten bleiben.</p>
        ${feld("Name der App", text(e, "app.name"), "So heisst sie in der Menüleiste und hier oben links.")}
        ${d.module.map((m) => { const b = mtext(m, "beschreibung"), braucht = m.braucht.map((x) => mtext(d.module.find((y) => y.id === x) || { name: x }, "name"));
          return schalter(`module.${m.id}`, e.module[m.id], mtext(m, "name"), braucht.length ? tr`${b} Braucht: ${braucht.join(", ")}.` : b); })}
      </section>
      ${d.module.filter((m) => e.module[m.id] && m.felder.length).map((m) => html`<section class="panel"><h2>${mtext(m, "name")}</h2>
        ${m.felder.map((f) => feld(mtext(f, "titel"), (f.art === "zeilen" ? zeilen : text)(e, `modul.${m.id}.${f.schluessel}`, f.platzhalter || ""), mtext(f, "hilfe")))}</section>`)}

      <section class="panel"><h2>Ablage</h2>
        ${pfadfeld(e, "ablage.ordner", "Ablageordner", "Hier liegen alle Dokumente. Gut geeignet ist ein Ordner in Google Drive, iCloud oder Dropbox. Verschoben wird beim Ändern nichts.")}
        <div class="es-feld"><span class="es-titel">Ordnerstruktur</span><span class="es-wert"><span class="es-tabelle">
          ${ordner.map((o) => html`<span class="es-ordner"><b translate="no">${o}</b><select data-rolle="${o}" aria-label="Aufgabe von ${o}">${ROLLEN.map(([k, l]) => html`<option value="${k}" ${rolle(a, o) === k ? html`selected` : ""}>${l}</option>`)}</select></span>`)}
          <span class="es-ordner"><input type="text" id="es-neuer" placeholder="Weiterer Ordner …" aria-label="Weiterer Ordner"><button class="knopf" type="button" data-was="ordner-neu">Hinzufügen</button></span></span>
          <small>Der Bereich „${a.bereiche[0]}“ nimmt auf, was sonst nirgends passt. Wie genau einsortiert wird, steht in <code>_System/Scan-Sortierer/Ablage-Regeln.md</code>.</small></span></div>
      </section>

      <section class="panel"><h2>Ordner, die abgeholt werden</h2><p class="leise-text">Jeder Lauf verschiebt neue Dateien von hier in die Ablage. Programme und unfertige Downloads bleiben liegen.</p>
        <div class="es-tabelle">${e.abholen.map((x, i) => html`<div class="es-ordner"><b translate="no">${x.ordner}</b><span class="es-rechts"><span class="schalter"><input type="checkbox" data-f="abholen.${i}.an" data-art="schalter" ${x.an ? html`checked` : ""} aria-label="${x.ordner} abholen"></span>
          <button class="knopf mini leise" type="button" data-weg="${i}" aria-label="${x.ordner} entfernen">✕</button></span></div>`)}${e.abholen.length ? "" : html`<p class="leer">Kein Ordner eingestellt.</p>`}</div>
        <div class="knopfreihe"><button class="knopf" type="button" data-was="abholen-neu">Ordner hinzufügen …</button></div>
      </section>

      <section class="panel"><h2>Mails</h2>
        ${!e.module.google ? html`<p class="leise-text">Das Modul „Mail und Kalender“ ist aus.</p>` : schalter("schritte.mails", e.schritte.mails, "Mails abrufen", "Holt bei jedem Lauf neue Mails aus Gmail, nur lesend. Braucht den Google-Zugang (unten).")}
        ${e.module.google && e.schritte.mails ? html`
        ${feld("Zeitraum in Tagen", html`<input type="number" min="1" max="365" data-f="mails.tage" data-art="zahl" value="${e.mails.tage}">`, "So weit schaut jeder Lauf zurück.")}
        ${feld("Ablegen in", html`<select data-f="ablage.mails">${a.eingaenge.map((x) => html`<option value="${x}" ${x === a.mails ? html`selected` : ""}>${x}</option>`)}</select>`)}
        ${feld("Vorauswahl durch", wahl(e, "modelle.mails", [["codex", "Codex, sonst Claude"], ["claude", "Claude"]]))}
        <details data-name="mails" ${auf("mails")}><summary>Eigene Regeln für Mails</summary><div class="es-details">
          ${feld("Nie abrufen von", zeilen(e, "mails.nie_von", "newsletter.example.com"), "Absender-Domain oder Firmenname, je eine Zeile.")}
          ${feld("Immer behalten", zeilen(e, "mails.immer"), "Wörter in Betreff, Absender oder Text, je eine Zeile.")}
          ${feld("Regeln", absatz(e, "mails.regeln"), "In eigenen Worten, was wichtig ist und was nicht.")}
          ${feld("Rückstand ab", html`<input type="date" data-f="mails.nachholen_ab" value="${e.mails.nachholen_ab}">`, "Für „Mails nachholen“ in der Menüleiste.")}
          ${feld("Regeln für den Rückstand", absatz(e, "mails.regeln_nachholen"))}</div></details>` : ""}
      </section>

      <section class="panel"><h2>Finanzen und Verarbeitung</h2>
        ${!e.module.finanzen ? "" : schalter("schritte.finanzen", e.schritte.finanzen, "Finanzen abgleichen", "Holt bei jedem Lauf neue Buchungen und Kontoauszüge.")}
        ${feld("Modell fürs Einsortieren", wahl(e, "modelle.ablage", [["haiku", "Haiku: schnell und sparsam"], ["sonnet", "Sonnet: gründlicher"]]), "Unsichere Fälle und die Analyse laufen immer mit Sonnet.")}
        <details data-name="regeln" ${auf("regeln")}><summary>Feinheiten</summary><div class="es-details">
          ${feld("Nie als Ziel", zeilen(e, "ablage.kein_ziel"), "Teile von Ordnerpfaden, in die nie einsortiert wird, je eine Zeile.")}
          ${feld("Nur Anfang lesen", zeilen(e, "regeln.nur_anfang", "career/05_Education"), "Ordner mit Fachbüchern oder Lernstoff. Der Graph liest dort nur den Anfang.")}
          ${feld("Projektarbeit", zeilen(e, "regeln.projektarbeit", "career/02_Employment"), "Ordner mit Arbeit für den Arbeitgeber. Daraus entstehen keine eigenen Fristen.")}
          ${feld("Fristen ausblenden zu", zeilen(e, "regeln.fristen_ausblenden"), "Wörter oder Ordner, deren Fristen dich nicht interessieren.")}</div></details>
      </section>

      <section class="panel"><h2>MCP-Server</h2><p class="leise-text">Darüber greift Claude auf deine Daten zu, wenn du im Ablageordner eine Sitzung startest. Einträge und Schalter liegen dort im Ordner und gelten für neue Sitzungen. Die Ablage selbst läuft unabhängig davon.</p>
        ${d.mcp_fehler ? html`<div class="es-hinweis">${d.mcp_fehler}</div>` : ""}
        <div class="es-tabelle">${d.mcp.map((x) => html`<label class="es-ordner"><span class="es-mcp"><b translate="no">${x.name}</b><small>${x.zweck || "Nicht Teil von DoppelOS"} · ${MCP_ORT[x.ort]}${x.da ? "" : html` · <span>Programm fehlt</span>`}</small></span><span class="schalter"><input type="checkbox" data-mcp="${x.name}" ${x.an ? html`checked` : ""} ${neu || (!x.da && !x.an) ? html`disabled` : ""}></span></label>`)}</div>
        <small>Connectoren deines Claude-Kontos (claude.ai) und Plugins stehen hier nicht. Die verwaltest du in Claude mit /mcp.</small>
      </section>

      <section class="panel"><h2>Daten</h2>
        ${pfadfeld(e, "daten.wissen", "Wissensdatenbank", "Suchindex und Graph, immer auf diesem Computer und nie in einem Cloud-Ordner. Beim Ändern wird die Datenbank kopiert, die alte bleibt stehen. Eine Sicherung liegt in der Ablage unter _System/Wissen.")}
        ${a.ordner !== d.einstellungen.ablage.ordner && e.daten.wissen === d.einstellungen.daten.wissen && !neu ? html`<div class="es-hinweis">Du hast den Ablageordner geändert. Liegen dort andere Dokumente als bisher, wähle auch einen neuen Ort für die Wissensdatenbank, sonst vermischen sich beide.</div>` : ""}
      </section>

      <section class="panel"><h2>Dieser Computer</h2><p class="leise-text">Programme und Zugänge, die DoppelOS nutzt. Zugangsdaten liegen im Schlüsselbund und nie in den Einstellungen.</p>
        <div class="es-tabelle" id="es-programme"></div>
      </section>`);
    programmeZeigen();
    leiste();
  };
  const programmeZeigen = () => {
    const el = document.getElementById("es-programme");
    if (el) zeichne(el, programme ? programme.map((p) => html`<div class="es-programm"><span class="sym sym-${p.ok ? "gut" : "warn"}">${p.ok ? "✓" : "●"}</span><div><b>${p.name}</b> <span class="leise-text">${p.zweck}</span>${p.ok ? "" : html`<code>${p.hilfe}</code>`}</div></div>`) : html`<p class="leer">Wird geprüft …</p>`);
  };
  const pruefen = () => api("programme").then((p) => { programme = p; if (aktuell(t)) programmeZeigen(); }).catch(() => {});

  /** Ordner, Name und Regeln gelten erst nach einem Neustart der Dienste (menueleiste/dienste.py erledigt ihn). */
  const neustartAbwarten = async () => {
    melde("Gespeichert. DoppelOS startet kurz neu …");
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      if (!aktuell(t)) return;
      try { if (!(await api("einstellungen")).neustart) { location.reload(); return; } } catch { /* startet gerade */ }
    }
    melde("Gespeichert. Bitte DoppelOS einmal neu starten, damit alles gilt.");
  };
  const speichern = async () => {
    const knopf = seite.querySelector("[data-was=speichern]"), erste = !d.einstellungen.eingerichtet;
    knopf.disabled = true;
    try {
      const { sprache: _, ...rest } = e;
      d = await post("einstellungen", rest);
      if (erste) d = await post("einrichten", {});
    } catch (x) { melde(tr`Nicht gespeichert: ${x.message}`); if (!erste || !d.einstellungen.eingerichtet) return; }
    finally { knopf.disabled = false; }
    e = kopie(d.einstellungen);
    entwurf = null;
    profilZeigen(d.profil);
    if (!aktuell(t)) return;
    zeigen();
    pruefen();
    if (d.neustart) neustartAbwarten(); else melde("Gespeichert.");
  };

  seite.addEventListener("input", (ev) => {
    const f = ev.target.dataset.f;
    if (!f) return;
    const art = ev.target.dataset.art;
    setzeWert(f, art === "schalter" ? ev.target.checked : art === "zahl" ? Number(ev.target.value) : art === "zeilen" ? ev.target.value.split("\n").map((x) => x.trim()).filter(Boolean) : ev.target.value);
    if (f === "schritte.mails" || f.startsWith("module.")) zeigen(); else leiste();
  });
  const setzeWert = (weg, w) => { const k = weg.split("."), l = k.pop(); (k.length ? wert(e, k.join(".")) : e)[l] = w; };
  seite.addEventListener("change", async (ev) => {
    if (ev.target.dataset.mcp) {                         // gilt sofort, nicht über den Entwurf
      const { mcp: name } = ev.target.dataset, an = ev.target.checked;
      ev.target.disabled = true;
      try { d.mcp = await post("mcp", { name, an }); melde(an ? tr`${name} ist an, ab der nächsten Claude-Sitzung.` : tr`${name} ist aus, ab der nächsten Claude-Sitzung.`); } catch (x) { melde(tr`Nicht gespeichert: ${x.message}`); }
      zeigen();
    } else if (ev.target.dataset.rolle != null) { rolleSetzen(e.ablage, ev.target.dataset.rolle, ev.target.value); zeigen(); }
    else if (ev.target.id === "es-foto" && ev.target.files[0]) {
      let bild;
      try { bild = await bildLesen(ev.target.files[0]); } catch { melde("Dieses Bildformat kann der Browser nicht lesen. Nimm ein JPG oder PNG."); return; }
      bildSetzen(bild);
    } else if (ev.target.dataset.f === "ablage.ordner") zeigen();
  });
  const bildSetzen = async (bild) => {
    try { d.profil = await post("profilbild", { bild }); } catch (x) { melde(tr`Nicht gespeichert: ${x.message}`); return; }
    profilZeigen(d.profil);
    zeigen();
  };
  const neuerOrdner = () => {
    const i = document.getElementById("es-neuer"), n = i.value.trim();
    if (!n) { i.focus(); return; }
    if (rolle(e.ablage, n)) { melde("Dieser Ordner steht schon in der Liste."); return; }
    e.ablage.bereiche.push(n);
    zeigen();
  };
  seite.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && ev.target.id === "es-neuer") { ev.preventDefault(); neuerOrdner(); } });
  seite.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const was = b.dataset.was;
    if (b.dataset.segment === "sprache") {
      try { if (geaendert()) sessionStorage.setItem("einstellungen", JSON.stringify(e)); } catch { /* Entwurf geht verloren */ }
      spracheSetzen(b.dataset.k);
    }
    else if (b.dataset.segment === "thema") { themaSetzen(b.dataset.k, false); zeigen(); }
    else if (b.dataset.waehlen) {
      const p = await ordnerWaehlen(wert(e, b.dataset.waehlen));
      if (p) { setzeWert(b.dataset.waehlen, p); zeigen(); }
    } else if (b.dataset.weg != null) { e.abholen.splice(Number(b.dataset.weg), 1); zeigen(); }
    else if (was === "abholen-neu") {
      const p = await ordnerWaehlen("~");
      if (p && !e.abholen.some((x) => x.ordner === p)) { e.abholen.push({ ordner: p, an: true }); zeigen(); }
    } else if (was === "ordner-neu") neuerOrdner();
    else if (was === "bild-weg") bildSetzen(null);
    else if (was === "verwerfen") { e = kopie(d.einstellungen); zeigen(); }
    else if (was === "speichern") speichern();
    else if (was === "anlegen") {
      b.disabled = true;
      try { d = await post("einrichten", {}); melde(tr`${d.neu.length} Ordner und Dateien angelegt.`); zeigen(); pruefen(); } catch (x) { melde(x.message); b.disabled = false; }
    }
  });
  zeigen();
  pruefen();
}
