// Fortschrittskarte des Ablagelaufs, auf jeder Seite unten rechts (auch über den Finanzen), dazu eine feine Linie unter der Kopfzeile.
// Beim Öffnen fragt die Seite, ob neue Dateien warten; dann startet die Menüleisten-App den Lauf (wissen/ablauf.py). Läufe, die
// anders gestartet wurden, erscheinen genauso. Danach zeichnet sich die Seite mit den neuen Daten neu.
import { html, zeichne, api, post } from "/app.js";
import { T, tr } from "/sprache.js";

const strich = (d) => html`<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const IKON = [
  "M3 5.500h14v9.500H3zM3.500 6l6.500 5 6.500-5",
  "M2.500 11.500 5 4.500h10l2.500 7v4h-15zM2.500 11.500h4.500l1 2h4l1-2h4.500",
  "M4 4h3v12H4zM8.500 4h3v12h-3zM13 4.600l2.900-.7 2.600 11.600-2.900.7z",
  "M5 6.500 10 14M15 6.500 10 14M6.500 5h7M5 3.300a1.700 1.700 0 1 0 0 3.400 1.700 1.700 0 0 0 0-3.400zM15 3.300a1.700 1.700 0 1 0 0 3.400 1.700 1.700 0 0 0 0-3.400zM10 13.300a1.700 1.700 0 1 0 0 3.400 1.700 1.700 0 0 0 0-3.400z",
];
const HAKEN = "M5 10.500l3.300 3.300L15 7", WARNUNG = "M10 5.500v5.500M10 14.200v.1";
const TUN = ["Neue Mails und Bankbuchungen werden geholt", "Dokumente werden gelesen und abgelegt", "Inhalte werden durchsuchbar gemacht", "Werte, Fristen und Zusammenhänge werden eingetragen"];
const UMFANG = 2 * Math.PI * 22;

let karte, linie, uhr, hoechst = 0, lief = false, gestartet = 0, geprueft = 0, fertigMelden = () => true, klein = false, zuUhr;
const $ = (s) => karte.querySelector(s);
const setzen = (el, text) => { if (el.textContent !== text) el.textContent = text; };
const dauer = (s) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} min`);

function bauen() {
  karte = document.createElement("section");
  karte.className = "ablauf";
  karte.hidden = true;
  karte.setAttribute("aria-label", T("Ablage"));
  zeichne(karte, html`
    <div class="ab-kopf">
      <div class="ab-ring" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-label="Fortschritt der Ablage">
        <svg viewBox="0 0 52 52" aria-hidden="true"><defs><linearGradient id="ab-verlauf" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ac8fa"/><stop offset=".5" stop-color="#007aff"/><stop offset="1" stop-color="#5856d6"/></linearGradient></defs>
          <circle class="ab-spur" cx="26" cy="26" r="22"/><circle class="ab-bogen" cx="26" cy="26" r="22" stroke-dasharray="${UMFANG}" stroke-dashoffset="${UMFANG}"/></svg>
        <b class="zahlen"></b><span class="ab-ende"></span>
      </div>
      <div class="ab-titel"><b role="status"></b><span></span></div>
      <button class="rundknopf ab-klappen" type="button" aria-expanded="true" aria-label="Verkleinern"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg></button>
      <button class="rundknopf ab-zu" type="button" aria-label="Schließen"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4.500 4.500l7 7M11.500 4.500l-7 7"/></svg></button>
    </div>
    <div class="ab-inhalt"><div>
      <div class="ab-etappen" aria-hidden="true">${IKON.map(() => html`<i><u></u></i>`)}</div>
      <ol class="ab-schritte">${IKON.map((d) => html`<li><span class="ab-punkt">${strich(d)}</span><span class="ab-was"><b></b><small></small></span><span class="ab-zeit zahlen"></span></li>`)}</ol>
      <div class="ab-dateien"></div>
      <ul class="ab-offen"></ul>
      <p class="ab-fuss"></p>
      <button class="knopf mini ab-neu" type="button" hidden>Seite aktualisieren</button>
    </div></div>`);
  linie = Object.assign(document.createElement("div"), { className: "ablauf-linie", hidden: true });
  linie.append(document.createElement("i"));
  document.body.append(linie, karte);
  try { klein = sessionStorage.getItem("ablauf-klein") === "1"; } catch { /* ohne Speicher startet sie offen */ }
  klappen(klein);
  $(".ab-klappen").addEventListener("click", () => { klappen(!klein); try { sessionStorage.setItem("ablauf-klein", klein ? "1" : "0"); } catch { /* gilt nur bis zum Neuladen */ } });
  $(".ab-zu").addEventListener("click", schliessen);
  $(".ab-neu").addEventListener("click", () => { fertigMelden(true); schliessen(); });
}
function klappen(k) {
  klein = k;
  karte.classList.toggle("klein", k);
  $(".ab-klappen").setAttribute("aria-expanded", String(!k));
  $(".ab-klappen").setAttribute("aria-label", T(k ? "Details zeigen" : "Verkleinern"));
}
function zeigen() {
  clearTimeout(zuUhr);
  karte.classList.remove("geht");
  karte.hidden = linie.hidden = false;
}
function schliessen() {
  clearTimeout(zuUhr);
  karte.classList.add("geht");
  linie.hidden = true;
  zuUhr = setTimeout(() => { karte.hidden = true; }, 350);
}

function zeichnen(s, zustand) {
  karte.dataset.zustand = zustand;
  const laeuft = zustand === "laeuft" || zustand === "wartet";
  if (s.start !== gestartet) { gestartet = s.start; hoechst = 0; }
  hoechst = zustand === "wartet" ? 0 : laeuft ? Math.max(hoechst, s.anteil) : 1;      // der Balken geht nie zurück
  const prozent = Math.round(hoechst * 100), nr = s.schritte.findIndex((x) => x.status === "laeuft");
  $(".ab-bogen").style.strokeDashoffset = UMFANG * (1 - hoechst);
  $(".ab-ring").setAttribute("aria-valuenow", prozent);
  setzen($(".ab-ring b"), laeuft ? `${prozent}%` : "");
  if (!laeuft && !$(".ab-ende").firstChild) zeichne($(".ab-ende"), strich(zustand === "fertig" ? HAKEN : WARNUNG));
  if (laeuft) $(".ab-ende").replaceChildren();
  linie.firstChild.style.transform = `scaleX(${hoechst})`;
  const minuten = Math.max(1, Math.round(s.rest / 60)), n = s.dateien.length;
  setzen($(".ab-titel b"), zustand === "wartet" ? T("Ablage startet …") : laeuft ? (n > 1 ? tr`${n} neue Dokumente` : n ? T("1 neues Dokument") : T("Ablage läuft"))
    : zustand === "fertig" ? T("Alles auf dem neuesten Stand") : zustand === "abbruch" ? T("Ablage abgebrochen") : zustand === "app_fehlt" ? T("Ablage nicht gestartet") : T("Fertig, etwas ist offen"));
  setzen($(".ab-titel span"), zustand === "wartet" ? T("Neue Dateien gefunden") : laeuft ? (s.rest < 45 ? T("gleich fertig") : tr`noch etwa ${minuten} min`)
    : zustand === "app_fehlt" ? T("Die Menüleisten-App läuft nicht") : s.ende ? tr`Dauer ${dauer(Math.round(s.ende - s.start))}` : "");
  s.schritte.forEach((x, i) => {
    const etappe = karte.querySelectorAll(".ab-etappen i")[i], li = karte.querySelectorAll(".ab-schritte li")[i];
    etappe.style.flexGrow = Math.max(x.gewicht, 18);
    etappe.dataset.status = li.dataset.status = x.status;
    etappe.firstChild.style.transform = `scaleX(${x.anteil})`;
    setzen(li.querySelector("b"), T(x.titel));
    const b = i === nr ? s.balken : null;
    setzen(li.querySelector("small"), x.text || (i !== nr ? "" : b?.info ? (b.gesamt > 1 ? `${Math.min(b.done + 1, b.gesamt)}/${b.gesamt} · ${b.info}` : b.info) : T(TUN[i])));
    setzen(li.querySelector(".ab-zeit"), i === nr ? dauer(x.seit) : x.dauer);
  });
  const dateien = s.dateien.join("|");
  if ($(".ab-dateien").dataset.fuer !== dateien) {
    $(".ab-dateien").dataset.fuer = dateien;
    zeichne($(".ab-dateien"), html`${s.dateien.slice(0, 3).map((d) => html`<span translate="no">${d}</span>`)}${n > 3 ? html`<span>+${n - 3}</span>` : ""}`);
  }
  zeichne($(".ab-offen"), s.offen.map((o) => html`<li>${o}</li>`));
  setzen($(".ab-fuss"), laeuft ? T("Du kannst weiterarbeiten. Die Seite aktualisiert sich danach von selbst.") : zustand === "app_fehlt" ? T("Öffne sie aus dem Ordner Programme, dann startet die Ablage beim nächsten Seitenaufruf.")
    : zustand === "abbruch" ? s.meldung : "");
}

async function runde(holen = () => api("ablage")) {
  clearTimeout(uhr);
  let s = null;
  try { s = await holen(); } catch { /* Dienst startet gerade neu: nächste Runde */ }
  const aktiv = s && (s.laeuft || s.wartet);
  if (aktiv) {
    if (!lief) { hoechst = 0; $(".ab-neu").hidden = true; }
    lief = true;
    zeichnen(s, s.laeuft ? "laeuft" : "wartet");
    zeigen();
  } else if (s && s.app_fehlt) {
    lief = false;
    zeichnen(s, "app_fehlt"); zeigen();
  } else if (s && lief) {
    lief = false;
    const schlecht = !s.ende || s.meldung.startsWith("Abgebrochen");
    const zustand = schlecht ? "abbruch" : s.offen.length || s.schritte.some((x) => x.status === "warnung") ? "offen" : "fertig";
    zeichnen(s, zustand); zeigen();
    const neu = fertigMelden(false);
    $(".ab-neu").hidden = neu;
    if (zustand === "fertig" && neu) zuUhr = setTimeout(schliessen, 12000);
  }
  // Eben erst geladene Dateien übernimmt der Lauf nach einer Minute: dann nochmals fragen
  if (s?.jung) setTimeout(pruefen, 65000, true);
  uhr = setTimeout(runde, document.hidden ? 15000 : lief ? 1000 : 10000);
}
function pruefen(sofort = false) {
  if (lief || document.hidden || (!sofort && Date.now() - geprueft < 20000)) return;
  geprueft = Date.now();
  runde(() => post("ablage_pruefen", {}));
}

/** Einmal beim Start. neuZeichnen(erzwingen) zeichnet die offene Seite neu und sagt, ob es ging (nicht bei offenen Eingaben). */
export function ablaufStarten(neuZeichnen) {
  fertigMelden = neuZeichnen;
  bauen();
  pruefen(true);
  addEventListener("hashchange", () => pruefen());
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { if (lief) runde(); else pruefen(); } });
}
