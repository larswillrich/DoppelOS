// Finanzen im Leitstand: Die Finanz-App (PersonalAccountManager, eigener lokaler Dienst) läuft als Rahmen unter derselben Kopfzeile.
// Ihre Bereiche stehen als zweite Navigationsebene darunter (UNTER). Gegenstück: module/finanzen/dienst/static/nav.js.
import { ENGLISCH } from "/sprache.js";
import { html, zeichne, ziel, istDunkel, spotOeffnen, SEITEN } from "/app.js";

export const BEREICHE = [
  { id: "plan", name: "Plan", ikon: "plan", pfad: "/plan" }, { id: "konten", name: "Konten", ikon: "bank", pfad: "/" },
  { id: "ausgaben", name: "Ausgaben", ikon: "geld", pfad: "/spending" }, { id: "vermoegen", name: "Vermögen", ikon: "kurve", pfad: "/wealth" },
  { id: "gehalt", name: "Gehalt", ikon: "lohn", pfad: "/salary" },
];
const DIENST = `http://${location.hostname}:${Number(location.port) - 787}`;
const WARTEN = 8000;      // Millisekunden, bis der Dienst als nicht erreichbar gilt

/** Höhe von Kopfzeile und zweiter Ebene: So viel Platz lässt die Finanzseite oben frei. */
function oben() {
  const kopf = document.querySelector(".nav").offsetHeight;
  document.documentElement.style.setProperty("--kopf", kopf + "px");
  return kopf + document.getElementById("unternav").offsetHeight;
}

export function seiteFinanzen(main, q) {
  const id = ziel().unter || BEREICHE[0].id, bereich = BEREICHE.find((b) => b.id === id);
  if (!bereich) { zeichne(main, html`<div class="seite"><div class="fehlerbox">Diesen Bereich der Finanzen gibt es nicht. <a href="#/finanzen">Zum Plan</a></div></div>`); return null; }
  // Der bisherige Bereich bleibt sichtbar, bis der neue gezeichnet ist: kein weisses Aufblitzen
  if (!main.querySelector(":scope > .fin")) zeichne(main, html`<div class="fin"><div class="laden">Finanzen werden geladen …</div></div>`);
  const huelle = main.querySelector(".fin"), alt = [...huelle.querySelectorAll("iframe")];
  const p = new URLSearchParams(q);
  p.set("thema", istDunkel() ? "dark" : "light");
  p.set("oben", oben());
  p.set("sprache", ENGLISCH ? "en" : "de");
  const rahmen = document.createElement("iframe");
  rahmen.title = bereich.name;
  rahmen.allow = "clipboard-write";
  rahmen.style.colorScheme = istDunkel() ? "dark" : "light";
  rahmen.src = `${DIENST}${bereich.pfad}?${p}`;
  huelle.append(rahmen);

  const zeigen = () => {
    clearTimeout(uhr);
    rahmen.classList.add("da");
    huelle.querySelector(".laden, .fehlerbox")?.remove();
    setTimeout(() => alt.forEach((x) => x.remove()), 240);
    if (document.activeElement === document.body || alt.includes(document.activeElement)) rahmen.focus({ preventScroll: true });
  };
  const uhr = setTimeout(() => {
    huelle.querySelectorAll("iframe").forEach((x) => x.remove());
    zeichne(huelle, html`<div class="fehlerbox">Die Finanzen antworten gerade nicht. <button class="linkknopf" type="button" id="fin-neu">Nochmals versuchen</button></div>`);
    huelle.querySelector("#fin-neu").addEventListener("click", () => location.reload());
  }, WARTEN);
  const hoeren = (ev) => {
    if (ev.origin !== DIENST || ev.source !== rahmen.contentWindow) return;
    const { typ, taste, pfad } = ev.data || {};
    if (typ === "bereit") zeigen();
    else if (typ === "eingabe") dispatchEvent(new Event("eingabe-im-rahmen"));      // aktualisierung.js lädt dann nicht von selbst neu
    else if (typ === "seite") { const b = BEREICHE.find((x) => x.pfad === pfad); if (b) location.hash = `#/finanzen/${b.id}`; }
    else if (typ === "taste" && taste === "suche") { window.focus(); spotOeffnen(); }
    else if (typ === "taste" && SEITEN[taste - 1]) location.hash = SEITEN[taste - 1][1];
  };
  const groesse = () => rahmen.contentWindow?.postMessage({ typ: "oben", px: oben() }, DIENST);
  addEventListener("message", hoeren);
  addEventListener("resize", groesse);
  return () => { clearTimeout(uhr); removeEventListener("message", hoeren); removeEventListener("resize", groesse); };
}

// Für den Leitstand (wissen/module.py → leitstand.seiten): zweite Ebene, Einträge im Spotlight, neu zeichnen bei Hell/Dunkel
export const UNTER = BEREICHE;
export const AKTIONEN = BEREICHE.map((b) => [`Finanzen: ${b.name}`, `#/finanzen/${b.id}`, b.ikon]);
export const THEMA_NEU = true;
export default seiteFinanzen;
