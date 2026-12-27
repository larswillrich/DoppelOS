// Gerüst: Router, sichere HTML-Vorlagen, gemeinsame Bausteine, Dokument-Schublade.
// Alle Inhalte aus Dokumenten und Mails sind fremde Daten: Sie laufen immer durch html``, das sie maskiert.
import { seiteLage } from "/lage.js";
import { seiteGraph } from "/graphseite.js";
import { seiteBibliothek, seiteSuche, seiteFristen, seiteZiele } from "/seiten.js";
import { seiteZeit } from "/zeitseite.js";
import { seiteTodos } from "/todosseite.js";
import { seiteEinstellungen } from "/einstellungenseite.js";
import { ablaufStarten } from "/ablauf.js";
import { T, tr, vorlage, ENGLISCH, spracheWechseln, spracheSetzen, spracheUebernehmen, seiteUebersetzen, ZAHL } from "/sprache.js";

class Roh { constructor(s) { this.s = s; } }
const maske = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s).replace(/[&<>"']/g, (c) => maske[c]);
const einsetzen = (v, uebersetzen) => v == null || v === false || v === true ? "" : v instanceof Roh ? v.s : Array.isArray(v) ? v.map((x) => einsetzen(x, uebersetzen)).join("") : esc(uebersetzen ? T(v) : v);
export function html(teile, ...werte) {
  let aus = "";
  if (!ENGLISCH) teile.forEach((t, i) => { aus += t; if (i < werte.length) aus += einsetzen(werte[i]); });
  else for (const x of vorlage(teile)) aus += typeof x === "string" ? x : einsetzen(werte[x.i], x.t);      // fester Text übersetzt, siehe sprache.js
  return new Roh(aus);
}
export const zeichne = (el, inhalt) => { el.innerHTML = einsetzen(inhalt); };

export async function api(pfad, opts) {
  const r = await fetch("/api/" + pfad, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(T(d.fehler) || `HTTP ${r.status}`);
  return d;
}
export const post = (pfad, daten) => api(pfad, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten) });

export const datum = (d) => {
  if (!d) return "";
  const m = String(d).match(/^(\d{4})(?:-(\d\d))?(?:-(\d\d))?/);
  return m ? [m[3], m[2], m[1]].filter(Boolean).join(".") : d;
};
export const dateiname = (p) => p.split("/").pop();
export const ordnername = (n) => n.replace(/^\d+_/, "").replace(/-/g, " ");
export const typSym = (t) => html`<i class="typ typ-${t}" style="--c:var(--t-${t})" title="${t}"></i>`;
export const entLink = (id, name, typ) => html`<a class="chip" href="#/graph?e=${id}" title="Im Graph öffnen: ${name}">${typ ? typSym(typ) : ""}<span>${name}</span></a>`;
export const dokLink = (pfad, text) => html`<button class="linkknopf" type="button" data-dok="${pfad}">${text || dateiname(pfad)}</button>`;

const STATUS_TEXT = { erledigt: "✓ Erledigt", verworfen: "✕ Verworfen", widerlegt: "✎ Widerlegt", ueberholt: "✎ Überholt", ruhend: "◌ Ruhend", vorbei: "◷ Vorbei" };
export function zeitText(f) {
  if (f.status && f.status !== "offen") return html`<b>${STATUS_TEXT[f.status] || f.status}</b>${datum(f.datum)}`;
  if (!f.datum) return html`<span class="leise-text">ohne Datum</span>`;
  if (f.tage < 0) return html`<b class="ueber-text">▲ ${-f.tage} T. über</b>${datum(f.datum)}`;
  if (f.tage <= 7) return html`<b class="bald-text">● ${f.tage === 0 ? "heute" : f.tage === 1 ? "morgen" : tr`in ${f.tage} T.`}</b>${datum(f.datum)}`;
  return html`<b>in ${f.tage} T.</b>${datum(f.datum)}`;
}
export const fristZeile = (f) => html`
  <div class="frist">
    <div class="frist-zeit zahlen">${zeitText(f)}</div>
    <div>
      <div class="frist-was">${f.was}</div>
      ${f.notiz && ["widerlegt", "ueberholt", "ruhend", "vorbei"].includes(f.status) ? html`<div class="leise-text">${f.notiz}</div>` : ""}
      <div class="meta">
        <span>${f.art}</span>
        ${f.betrag ? html`<span class="zahlen">${f.betrag}</span>` : ""}
        ${f.ziel ? html`<span>${f.ziel}</span>` : ""}
        ${f.entity_id ? html`<a href="#/graph?e=${f.entity_id}">${f.bezug}</a>` : f.bezug ? html`<span>${f.bezug}</span>` : ""}
        ${dokLink(f.quelle, "Quelle")}
        ${f.weitere_quellen?.length ? html`<span>+${f.weitere_quellen.length} Kopien</span>` : ""}
      </div>
    </div>
    <div class="frist-akt">
      ${f.status === "offen" && f.in_liste ? html`<a class="knopf mini leise" href="#/todos">In deiner Liste</a>`
        : f.status === "offen" && f.art === "todo" ? html`<button class="knopf mini leise" type="button" data-inliste="${f.id}">In meine Liste</button>` : ""}
      ${f.status === "offen"
        ? html`<button class="knopf mini" type="button" data-frist="${f.id}" data-status="erledigt" title="Als erledigt markieren">✓</button>
               <button class="knopf mini leise" type="button" data-frist="${f.id}" data-status="verworfen" title="Verwerfen, weil hinfällig">✕</button>`
        : html`<button class="knopf mini leise" type="button" data-frist="${f.id}" data-status="offen">Wieder öffnen</button>`}
    </div>
  </div>`;

// ---------------------------------------------------------------- Meldung mit Rückgängig
let meldungTimer;
export function melde(text, rueck) {
  const m = document.getElementById("meldung");
  m.innerHTML = "";
  m.append(Object.assign(document.createElement("span"), { textContent: T(text) }));
  if (rueck) {
    const b = Object.assign(document.createElement("button"), { type: "button", textContent: T("Rückgängig") });
    b.onclick = () => { m.hidden = true; rueck(); };
    m.append(b);
  }
  m.hidden = false;
  clearTimeout(meldungTimer);
  meldungTimer = setTimeout(() => { m.hidden = true; }, 7000);
}

async function fristSetzen(id, status, zeile) {
  try {
    if (zeile && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      zeile.classList.add("weg");
      await new Promise((r) => setTimeout(r, 280));
    }
    await post("frist", { id, status });
    if (status === "offen") melde("Wieder offen.");
    else melde(status === "erledigt" ? "Als erledigt markiert." : "Verworfen.", () => fristSetzen(id, "offen"));
    route();
  } catch (e) { melde(tr`Nicht gespeichert: ${e.message}`); }
}

// ---------------------------------------------------------------- Dokument-Schublade
const schublade = () => document.getElementById("schublade");
export function schubladeZu() {
  document.getElementById("schleier").classList.remove("offen");
  const s = schublade();
  s.classList.remove("offen");
  s.setAttribute("aria-hidden", "true");
}
export async function dokOeffnen(pfad) {
  const s = schublade();
  zeichne(s, html`<div class="laden">Lade Dokument …</div>`);
  s.classList.add("offen");
  document.getElementById("schleier").classList.add("offen");
  s.setAttribute("aria-hidden", "false");
  try {
    const d = await api("dok?pfad=" + encodeURIComponent(pfad));
    const url = "/datei?pfad=" + encodeURIComponent(d.pfad);
    zeichne(s, html`
      <div class="sch-kopf">
        <h2>${d.name}</h2>
        <button class="knopf leise sch-zu" type="button" data-zu aria-label="Schließen">${ikon("x")}</button>
        <div class="leise-text klein pfad">${d.typ ? d.typ + " · " : ""}${datum(d.datum)} · ${d.pfad}</div>
        <div class="knopfreihe">
          <a class="knopf" href="${url}" target="_blank" rel="noopener">${d.inline ? "Original öffnen" : "Original laden"}</a>
          <button class="knopf" type="button" data-finder="${d.pfad}">Im Finder zeigen</button>
        </div>
      </div>
      <div class="sch-inhalt">
        ${d.zusammenfassung ? html`<p>${d.zusammenfassung}</p>` : ""}
        ${d.entitaeten.length ? html`<div class="gruppe"><h3>Im Graph</h3><div class="chips">${d.entitaeten.map((e) => entLink(e.id, e.name, e.typ))}</div></div>` : ""}
        ${d.fristen.length ? html`<div class="gruppe"><h3>Fristen aus diesem Dokument</h3>
          ${d.fristen.map((f) => html`<div class="zeile"><div>${f.was}</div><div class="meta zahlen"><span>${f.art}</span><span>${datum(f.datum) || "ohne Datum"}</span>${f.betrag ? html`<span>${f.betrag}</span>` : ""}<span>${f.status}</span></div></div>`)}</div>` : ""}
        <div class="gruppe">
          <h3>Text${d.text_gekuerzt ? " (gekürzt, vollständig im Original)" : ""}</h3>
          ${d.text ? html`<pre class="roh">${d.text}</pre>` : html`<p class="leer">Kein Text im Index, nur Name und Ordner sind erfasst. Das Original zeigt den Inhalt.</p>`}
        </div>
      </div>`);
    s.querySelector(".sch-inhalt").scrollTop = 0;
  } catch (e) {
    zeichne(s, html`<div class="sch-inhalt"><button class="knopf" type="button" data-zu>Schließen</button><div class="fehlerbox">Dokument nicht geladen: ${e.message}</div></div>`);
  }
}

// ---------------------------------------------------------------- Symbole (SF-Symbols-artig, als feine Linien)
const PFADE = {
  lage: '<path d="M3 13.5V8l5-4 5 4v5.5"/><path d="M6.5 13.5V10h3v3.5"/>',
  graph: '<circle cx="4" cy="4.5" r="1.8"/><circle cx="12" cy="4" r="1.8"/><circle cx="8" cy="12" r="1.8"/><path d="M5.6 5.3l1.6 5M10.9 5.5L8.8 10.4M5.8 4.4h4.4"/>',
  bibliothek: '<path d="M2.5 4.5a1 1 0 011-1h3l1.5 1.5h4.5a1 1 0 011 1v6.5a1 1 0 01-1 1h-9a1 1 0 01-1-1z"/>',
  fristen: '<rect x="2.5" y="3.5" width="11" height="10" rx="2"/><path d="M2.5 7h11M5.5 2v3M10.5 2v3"/>',
  ziele: '<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="2.5"/><circle cx="8" cy="8" r=".6" fill="currentColor"/>',
  herz: '<path d="M8 13.2S2.5 10 2.5 6.2A2.9 2.9 0 018 5a2.9 2.9 0 015.5 1.2C13.5 10 8 13.2 8 13.2z"/>',
  suche: '<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>',
  warn: '<path d="M8 2.5l6 10.5H2z"/><path d="M8 6.5v3"/><circle cx="8" cy="11.3" r=".5" fill="currentColor"/>',
  uhr: '<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3.2l2.2 1.4"/>',
  kalender: '<rect x="2.5" y="3.5" width="11" height="10" rx="2"/><path d="M2.5 7h11M5.5 2v3M10.5 2v3M5.5 10h1M9.5 10h1"/>',
  frage: '<circle cx="8" cy="8" r="5.5"/><path d="M6.4 6.3a1.7 1.7 0 113 1.1c-.6.5-1.4.8-1.4 1.8"/><circle cx="8" cy="11.2" r=".5" fill="currentColor"/>',
  dok: '<path d="M4 2.5h5l3 3v8H4z"/><path d="M9 2.5v3h3M6 8.5h4M6 11h4"/>',
  netz: '<circle cx="8" cy="8" r="1.8"/><circle cx="3" cy="3.5" r="1.3"/><circle cx="13" cy="3.5" r="1.3"/><circle cx="3" cy="12.5" r="1.3"/><circle cx="13" cy="12.5" r="1.3"/><path d="M4 4.4l2.6 2.4M12 4.4L9.4 6.8M4 11.6l2.6-2.4M12 11.6L9.4 9.2"/>',
  mond: '<path d="M13 9.5A5.5 5.5 0 016.5 3a5.5 5.5 0 106.5 6.5z"/>',
  sonne: '<circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1"/>',
  x: '<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>',
  sprache: '<circle cx="8" cy="8" r="5.5"/><path d="M2.5 8h11M8 2.5c2 1.6 2.8 3.4 2.8 5.5S10 11.900 8 13.500M8 2.5C6 4.100 5.200 5.900 5.200 8S6 11.900 8 13.500"/>',
  geld: '<g transform="scale(.6667)" stroke-width="2.3"><path d="M12 3.5a8.5 8.5 0 1 0 8.5 8.500H12z"/><path d="M15 3.800A8.500 8.500 0 0 1 20.200 9H15z"/></g>',
  plan: '<g transform="scale(.6667)" stroke-width="2.3"><rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 9.5h17M8 3v4M16 3v4M8 13.5l2 2 4-4"/></g>',
  bank: '<g transform="scale(.6667)" stroke-width="2.3"><path d="M3.5 9.5 12 4l8.5 5.500M5.5 10v7M10 10v7M14 10v7M18.5 10v7M3.5 20h17"/></g>',
  kurve: '<g transform="scale(.6667)" stroke-width="2.3"><path d="M3.5 19.5h17"/><path d="m4.5 15 4.5-4.500 3.5 3 7-7"/><path d="M15 6.5h4.500V11"/></g>',
  lohn: '<g transform="scale(.6667)" stroke-width="2.3"><rect x="3" y="6.5" width="18" height="11" rx="2.5"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v5M17.5 9.5v5"/></g>',
  haken: '<path d="M2.5 4.5l1.2 1.2 2-2.4M2.5 11l1.2 1.2 2-2.4M8 4.8h5.5M8 11.300h5.500"/>',
  hoch: '<path d="M8 12.500v-9M4.500 7L8 3.500 11.500 7"/>',
  zahnrad: '<path d="M2.500 5h6M11.500 5h2M2.500 11h2M7.500 11h6"/><circle cx="10" cy="5" r="1.600"/><circle cx="6" cy="11" r="1.600"/>',
  pfeil: '<path d="M6 3.5L10.5 8 6 12.5"/>',
  auto: '<path d="M2.5 10.5V9l1.3-3.2a1.5 1.5 0 011.4-.9h5.6a1.5 1.5 0 011.4.9L13.5 9v1.5a1 1 0 01-1 1h-9a1 1 0 01-1-1z"/><path d="M2.5 9h11"/><circle cx="5" cy="11.5" r="1.2"/><circle cx="11" cy="11.5" r="1.2"/>',
  sprechblase: '<path d="M8 2.5a5.5 5.5 0 11-2.700 10.300L2.500 13.500l.8-2.700A5.5 5.5 0 018 2.500z"/>',
  koffer: '<rect x="2.5" y="5" width="11" height="8" rx="1.5"/><path d="M6 5V3.8a1 1 0 011-1h2a1 1 0 011 1V5M2.5 8.5h11"/>',
};
export const ikon = (n) => new Roh(`<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PFADE[n] || ""}</svg>`);

// ---------------------------------------------------------------- Bewegung
const ruhig = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// Die helle „Pille" gleitet unter den aktiven Reiter, wie ein Segmented Control.
function pilleSetzen(sofort) { for (const id of ["hauptnav", "unternav"]) pilleIn(document.getElementById(id), sofort); }
function pilleIn(nav, sofort) {
  const pille = nav.querySelector(".nav-pille"), a = nav.querySelector("a.aktiv");
  if (!pille) return;
  if (!a) { pille.style.opacity = 0; return; }
  if (sofort || !pille.style.opacity || pille.style.opacity === "0") pille.style.transition = "none";
  pille.style.width = a.offsetWidth + "px";
  pille.style.transform = `translateX(${a.offsetLeft}px)`;
  pille.style.opacity = 1;
  pille.offsetWidth;
  pille.style.transition = "";
}

const ZAHLFORMAT = new Intl.NumberFormat(ZAHL);
function hochzaehlen(el) {
  const ziel = Number(el.dataset.zahl);
  if (!Number.isFinite(ziel) || ruhig() || ziel === 0) { el.textContent = ZAHLFORMAT.format(ziel || 0); return; }
  const t0 = performance.now(), dauer = 900 + Math.min(600, Math.log10(ziel + 1) * 200);
  const schritt = (t) => {
    const x = Math.min(1, (t - t0) / dauer), e = 1 - Math.pow(1 - x, 4);
    el.textContent = ZAHLFORMAT.format(Math.round(ziel * e));
    if (x < 1) requestAnimationFrame(schritt);
  };
  requestAnimationFrame(schritt);
}

function einblenden(main) {
  main.classList.remove("frisch");
  main.querySelectorAll(".seite > *, .zielreihe > *, .kacheln > *").forEach((el, i, alle) => {
    const geschwister = [...el.parentElement.children].indexOf(el);
    el.style.setProperty("--i", el.parentElement.classList.contains("seite") ? geschwister : geschwister + 2);
  });
  void main.offsetWidth;
  main.classList.add("frisch");
  main.querySelectorAll("[data-zahl]").forEach(hochzaehlen);
}

// Lichtschein folgt der Maus auf Kacheln
document.addEventListener("pointermove", (ev) => {
  const k = ev.target.closest?.(".kachel");
  if (!k) return;
  const r = k.getBoundingClientRect();
  k.style.setProperty("--mx", `${ev.clientX - r.left}px`);
  k.style.setProperty("--my", `${ev.clientY - r.top}px`);
});

// ---------------------------------------------------------------- Spotlight (⌘K)
// Seiten der eingeschalteten Module kommen beim Start dazu (moduleLaden): vor «To-dos», in der Reihenfolge der Module
export const SEITEN = [["Lage", "#/", "lage", "Was braucht mich jetzt"], ["Graph", "#/graph", "graph", "Knowledge Graph erkunden"],
  ["Zeit", "#/zeit", "uhr", "Lebenslauf, Verträge und Konten über die Jahre"],
  ["Bibliothek", "#/bibliothek", "bibliothek", "Alle Ordner und Dokumente"], ["Fristen", "#/fristen", "fristen", "Fristen, Termine und To-dos"], ["Ziele", "#/ziele", "ziele", "Ziele und Analysen"],
  ["To-dos", "#/todos", "haken", "Eigene Liste für dich und Claude"]];
const AKTIONEN = [
  ["Überfällige Fristen", "#/fristen?zeit=ueber", "warn"], ["Fristen der nächsten 7 Tage", "#/fristen?zeit=7", "uhr"],
  ["To-dos aus Dokumenten", "#/fristen?art=todo", "kalender"], ["Fristen ohne Datum", "#/fristen?art=frist&zeit=ohne", "frage"],
  ["Hell/Dunkel wechseln", () => themaWechseln(), "mond"], ["Auf Englisch umstellen (English)", spracheWechseln, "sprache"],
  ["Einstellungen", "#/einstellungen", "zahnrad"],
];
const spot = { eintraege: [], an: 0, lauf: 0, timer: null };
const spotEl = () => document.getElementById("spot");
const norm = (x) => x.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

export function spotOeffnen(text = "") {
  const s = spotEl(), i = document.getElementById("spotq");
  s.hidden = false;
  i.value = text;
  spotFuellen(text);
  requestAnimationFrame(() => { i.focus(); i.select(); });
}
function spotZu() { spotEl().hidden = true; clearTimeout(spot.timer); }

function spotZeichnen() {
  const l = document.getElementById("spotliste");
  let abschnitt = null, aus = "";
  spot.eintraege.forEach((e, n) => {
    if (e.abschnitt !== abschnitt) { abschnitt = e.abschnitt; aus += html`<div class="spot-abschnitt">${abschnitt}</div>`.s; }
    aus += html`<button type="button" class="spot-eintrag ${n === spot.an ? "an" : ""}" role="option" aria-selected="${String(n === spot.an)}" data-n="${n}">
      <span class="s-ikon">${e.ikon}</span><span class="s-text">${e.text}</span>${e.zusatz ? html`<span class="s-zusatz">${e.zusatz}</span>` : ""}</button>`.s;
  });
  l.innerHTML = aus;
  l.querySelector(".an")?.scrollIntoView({ block: "nearest" });
}

function spotFuellen(text) {
  const q = norm(text.trim()), lauf = ++spot.lauf;
  const geh = (h) => () => { location.hash = h; };
  const seiten = SEITEN.filter(([n, , , z]) => !q || norm(`${n} ${z} ${T(n)} ${T(z)}`).includes(q))
    .map(([n, h, k, z]) => ({ abschnitt: "Seiten", text: n, zusatz: z, ikon: ikon(k), los: geh(h) }));
  const aktionen = AKTIONEN.filter(([n]) => !q || norm(`${n} ${T(n)}`).includes(q))
    .map(([n, h, k]) => ({ abschnitt: "Aktionen", text: n, ikon: ikon(k), los: typeof h === "string" ? geh(h) : h }));
  const suche = q ? [{ abschnitt: "Dokumente", text: tr`„${text.trim()}" in allen Dokumenten suchen`, zusatz: "Bedeutung + Stichwort", ikon: ikon("suche"), los: geh("#/suche?q=" + encodeURIComponent(text.trim())) }] : [];
  spot.eintraege = q ? [...suche, ...seiten, ...aktionen] : [...seiten, ...aktionen];
  spot.an = 0;
  spotZeichnen();
  clearTimeout(spot.timer);
  if (q.length < 2) return;
  spot.timer = setTimeout(async () => {
    let treffer = [];
    try { treffer = await api("entitaet_suche?q=" + encodeURIComponent(text.trim())); } catch { return; }
    if (lauf !== spot.lauf || spotEl().hidden) return;
    const ents = treffer.slice(0, 8).map((e) => ({ abschnitt: "Im Graph", text: e.name, zusatz: tr`${e.typ} · ${e.dokumente} Dok.`, ikon: typSym(e.typ), los: geh("#/graph?e=" + e.id) }));
    const gewaehlt = spot.eintraege[spot.an];
    spot.eintraege = [...suche, ...ents, ...seiten, ...aktionen];
    spot.an = Math.max(0, spot.eintraege.indexOf(gewaehlt));
    spotZeichnen();
  }, 120);
}

function spotAusfuehren(n) {
  const e = spot.eintraege[n];
  if (!e) return;
  spotZu();
  e.los();
}

document.getElementById("spotq").addEventListener("input", (ev) => spotFuellen(ev.target.value));
document.getElementById("spotq").addEventListener("keydown", (ev) => {
  const n = spot.eintraege.length;
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
    ev.preventDefault();
    if (!n) return;
    spot.an = (spot.an + (ev.key === "ArrowDown" ? 1 : -1) + n) % n;
    spotZeichnen();
  } else if (ev.key === "Enter") { ev.preventDefault(); spotAusfuehren(spot.an); }
});
document.getElementById("spot").addEventListener("click", (ev) => {
  const b = ev.target.closest(".spot-eintrag");
  if (b) spotAusfuehren(Number(b.dataset.n));
  else if (!ev.target.closest(".spot-box")) spotZu();
});
document.getElementById("spotliste").addEventListener("mousemove", (ev) => {
  const b = ev.target.closest(".spot-eintrag");
  if (!b || Number(b.dataset.n) === spot.an) return;
  spot.an = Number(b.dataset.n);
  document.querySelectorAll(".spot-eintrag").forEach((x) => x.classList.toggle("an", x === b));
});
// Esc im Spotlight schließt nur das Spotlight (läuft vor dem Esc des Graphen)
addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !spotEl().hidden) { ev.stopPropagation(); ev.preventDefault(); spotZu(); }
}, true);

// ---------------------------------------------------------------- Router
const seiten = { "": seiteLage, graph: seiteGraph, zeit: seiteZeit, bibliothek: seiteBibliothek, suche: seiteSuche, fristen: seiteFristen, ziele: seiteZiele, todos: seiteTodos, einstellungen: seiteEinstellungen };
const UNTER = {}, THEMA_NEU = new Set();     // je Modulseite: zweite Navigationsebene, neu zeichnen bei Hell/Dunkel

/** Module (GET /api/module, siehe wissen/module.py): Seitenskripte laden und eintragen. Ein Seitenskript exportiert die Seite
 *  als default und darf UNTER ([{id, name, ikon}] → #/<route>/<id>), AKTIONEN (für das Spotlight) und THEMA_NEU exportieren. */
export const MODULE = [];
async function moduleLaden() {
  let liste = [];
  try { liste = await api("module"); } catch (e) { console.error(e); return; }
  MODULE.push(...liste);
  const geladen = await Promise.all(liste.flatMap((m) => m.seiten.map(async (s) => {
    try { return [s, await import(s.skript)]; } catch (e) { console.error(s.skript, e); return null; }
  })));
  const vorTodos = SEITEN.findIndex(([, h]) => h === "#/todos");
  const neu = [];
  for (const x of geladen.filter(Boolean)) {
    const [s, js] = x;
    seiten[s.route] = js.default;
    if (js.UNTER) UNTER[s.route] = js.UNTER;
    if (js.THEMA_NEU) THEMA_NEU.add(s.route);
    if (js.AKTIONEN) AKTIONEN.unshift(...js.AKTIONEN);
    neu.push([s.titel, `#/${s.route}`, s.ikon, s.beschreibung]);
  }
  SEITEN.splice(vorTodos, 0, ...neu);
  const platz = document.getElementById("modulnav");
  for (const [titel, h] of neu) {
    const a = Object.assign(document.createElement("a"), { href: h, textContent: T(titel) });
    a.dataset.route = h.slice(2);
    platz.before(a);
  }
}
let aufraeumen = null;
let lauf = 0;

export function ziel() {
  const [p, q] = location.hash.replace(/^#\/?/, "").split("?");
  const [name, unter] = p.split("/");      // unter: zweite Ebene, z.B. #/finanzen/konten
  return { name, unter: unter || "", q: new URLSearchParams(q || "") };
}
export const aktuell = (t) => t === lauf;

/** Zweite Navigationsebene unter der Kopfzeile; ohne Einträge verschwindet sie. */
function unternavSetzen(seite, eintraege, an) {
  const el = document.getElementById("unternav"), war = !el.hidden && el.dataset.seite === seite;
  document.documentElement.classList.toggle("mit-unternav", !!eintraege);
  el.hidden = !eintraege;
  if (!eintraege) return;
  el.dataset.seite = seite;
  if (!war) zeichne(el, html`<nav aria-label="Bereiche"><span class="nav-pille" aria-hidden="true"></span>${eintraege.map((b) => html`<a href="#/${seite}/${b.id}" data-unter="${b.id}">${ikon(b.ikon)}<span>${b.name}</span></a>`)}</nav>`);
  el.querySelectorAll("a").forEach((a) => a.classList.toggle("aktiv", a.dataset.unter === an));
}

export async function route() {
  const { name, unter, q } = ziel();
  const seite = seiten[name];
  const main = document.getElementById("inhalt");
  const t = ++lauf;
  if (aufraeumen) { try { aufraeumen(); } catch (e) { console.error(e); } aufraeumen = null; }
  document.querySelectorAll(".nav nav a").forEach((a) => a.classList.toggle("aktiv", a.dataset.route === name));
  unternavSetzen(name, UNTER[name] || null, unter || UNTER[name]?.[0].id);
  pilleSetzen();
  if (!seite) { zeichne(main, html`<div class="seite"><div class="fehlerbox">Diese Seite gibt es nicht. <a href="#/">Zur Lage</a></div></div>`); return; }
  try {
    aufraeumen = (await seite(main, q, t)) || null;
    if (!aktuell(t) && aufraeumen) { aufraeumen(); aufraeumen = null; }
    if (aktuell(t)) einblenden(main);
  } catch (e) {
    console.error(e);
    if (aktuell(t)) zeichne(main, html`<div class="seite"><div class="fehlerbox">Seite nicht geladen: ${e.message}</div></div>`);
  }
}

// ---------------------------------------------------------------- Global
const tipp = document.getElementById("tipp");
document.addEventListener("mousemove", (ev) => {
  const el = ev.target.closest?.("[data-tipp]");
  if (!el) { tipp.hidden = true; return; }
  tipp.textContent = el.dataset.tipp;
  tipp.hidden = false;
  const b = tipp.offsetWidth, h = tipp.offsetHeight;
  tipp.style.left = Math.max(8, Math.min(innerWidth - b - 8, ev.clientX + 12)) + "px";
  tipp.style.top = Math.max(8, ev.clientY - h - 10) + "px";
});

document.addEventListener("click", async (ev) => {
  const t = ev.target.closest("button, a, [data-zu]");
  if (!t) return;
  if (t.dataset.dok) { ev.preventDefault(); dokOeffnen(t.dataset.dok); }
  else if (t.dataset.frist) { fristSetzen(Number(t.dataset.frist), t.dataset.status, t.closest(".frist")); }
  else if (t.dataset.inliste) {
    t.disabled = true;
    try {
      await post("todo", { was: "uebernehmen", id: Number(t.dataset.inliste) });
      melde("In deine Liste übernommen.");
      t.replaceWith(Object.assign(document.createElement("a"), { className: "knopf mini leise", href: "#/todos", textContent: T("In deiner Liste") }));
    } catch (e) { t.disabled = false; melde(tr`Nicht gespeichert: ${e.message}`); }
  }
  else if ("zu" in t.dataset) { schubladeZu(); }
  else if (t.dataset.finder) { post("finder", { pfad: t.dataset.finder }).catch((e) => melde("Finder: " + e.message)); }
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") schubladeZu();
  if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); spotOeffnen(); return; }
  if (ev.metaKey || ev.ctrlKey || ev.altKey || /^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName) || !document.getElementById("spot").hidden) return;
  const n = "123456789".indexOf(ev.key);
  if (n >= 0) { location.hash = SEITEN[n][1]; ev.preventDefault(); }
  else if (ev.key === "/") { ev.preventDefault(); spotOeffnen(); }
});
document.getElementById("suchknopf").addEventListener("click", () => spotOeffnen());

// Hell/Dunkel: folgt dem System, bis eine Wahl getroffen wird
const lies = () => { try { return localStorage.getItem("thema"); } catch { return null; } };
const merke = (w) => { try { if (w) localStorage.setItem("thema", w); else localStorage.removeItem("thema"); } catch { /* ohne Speicher gilt die Wahl nur bis zum Neuladen */ } };
if (lies()) document.documentElement.dataset.theme = lies();
export const istDunkel = () => getComputedStyle(document.documentElement).colorScheme.includes("dark");
export const themaWahl = () => lies() || "";            // "" folgt dem System
export function themaSetzen(wahl, neuZeichnen = true) {
  const h = document.documentElement;
  h.classList.add("wechsel");
  if (wahl) h.dataset.theme = wahl; else delete h.dataset.theme;
  merke(wahl);
  setTimeout(() => h.classList.remove("wechsel"), 450);
  if (neuZeichnen) route();
}
export const themaWechseln = () => themaSetzen(istDunkel() ? "light" : "dark");
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (THEMA_NEU.has(ziel().name)) route(); });

// ---------------------------------------------------------------- Profil oben rechts: Foto, Menü mit Einstellungen, Sprache, Hell/Dunkel
const initialen = (name) => name.split(/[\s-]+/).filter(Boolean).map((x) => x[0]).filter((_, i, a) => i === 0 || i === a.length - 1).join("").toUpperCase();
const PERSON = new Roh('<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><circle cx="8" cy="5.800" r="2.600"/><path d="M3 13.500c.6-2.600 2.500-4 5-4s4.400 1.400 5 4"/></svg>');
export const profilbild = (p, art = "") => html`<span class="avatar ${art}" aria-hidden="true">${p.bild ? html`<img src="/profilbild?v=${p.bild}" alt="">` : p.name ? html`<b translate="no">${initialen(p.name)}</b>` : PERSON}</span>`;
let PROFIL = { name: "", rufname: "", bild: 0 };
const profilknopf = document.getElementById("profilknopf"), profilmenue = document.getElementById("profilmenue");
export function profilZeigen(p) { PROFIL = p; zeichne(profilknopf, profilbild(p)); }
function menueZu() { profilmenue.hidden = true; profilknopf.setAttribute("aria-expanded", "false"); }
function menueAuf() {
  const reihe = (titel, name, werte, an) => html`<div class="pm-reihe"><span>${titel}</span><span class="es-segment" role="group">${werte.map(([k, l]) => html`<button type="button" data-pm="${name}" data-k="${k}" aria-pressed="${String(k === an)}">${l}</button>`)}</span></div>`;
  zeichne(profilmenue, html`<div class="pm-kopf">${profilbild(PROFIL, "mittel")}<b translate="no">${PROFIL.name || html`Noch nicht eingerichtet`}</b></div>
    <a class="pm-eintrag" href="#/einstellungen" role="menuitem">${ikon("zahnrad")}<span>Einstellungen</span></a>
    ${reihe("Sprache", "sprache", [["de", "Deutsch"], ["en", "English"]], ENGLISCH ? "en" : "de")}
    ${reihe("Erscheinungsbild", "thema", [["", "Auto"], ["light", "Hell"], ["dark", "Dunkel"]], themaWahl())}`);
  profilmenue.hidden = false;
  profilknopf.setAttribute("aria-expanded", "true");
}
profilknopf.addEventListener("click", () => (profilmenue.hidden ? menueAuf() : menueZu()));
profilmenue.addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-pm]");
  if (ev.target.closest("a")) menueZu();
  else if (b?.dataset.pm === "sprache") spracheSetzen(b.dataset.k);
  else if (b) { themaSetzen(b.dataset.k); menueAuf(); }
});
document.addEventListener("pointerdown", (ev) => { if (!ev.target.closest(".profil")) menueZu(); });
addEventListener("blur", menueZu);                      // Klick in den Finanzrahmen kommt hier nicht als Klick an
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !profilmenue.hidden) { menueZu(); profilknopf.focus(); } });
zeichne(profilknopf, profilbild(PROFIL));
export const profilLaden = api("profil").then((p) => {
  profilZeigen(p);
  if (!p.sprache) post("sprache", { sprache: ENGLISCH ? "en" : "de" }).catch(() => {});      // bisherige Wahl dieses Browsers übernehmen
  else spracheUebernehmen(p.sprache);
  if (!p.eingerichtet && !ziel().name) location.hash = "#/einstellungen";
  return p;
}, () => PROFIL);

seiteUebersetzen();
document.documentElement.classList.add("uebersetzt");

addEventListener("resize", () => pilleSetzen(true));
addEventListener("hashchange", () => {
  schubladeZu();
  const { name, q } = ziel();
  if (name === "graph" && aufraeumen?.hash) { aufraeumen.hash(q); return; }   // Stufenwechsel im Graph ohne Neuaufbau
  route();
});
// Frische Daten: Klick auf die schon offene Seite oder Rückkehr nach einer Pause zeichnet neu, ausser es wurde etwas eingegeben
let eingegeben = false, wegSeit = 0;
for (const typ of ["input", "eingabe-im-rahmen"]) addEventListener(typ, () => { eingegeben = true; }, true);
addEventListener("hashchange", () => { eingegeben = false; });
document.addEventListener("click", (ev) => {
  const a = ev.target.closest?.('a[href^="#/"]');
  if (a && a.getAttribute("href") === location.hash && ziel().name !== "graph") route();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { wegSeit = Date.now(); return; }
  if (wegSeit && Date.now() - wegSeit > 5 * 60000 && !eingegeben && !["graph", "einstellungen"].includes(ziel().name)) route();
});
moduleLaden().finally(() => {
  // Symbole der Hauptnavigation, dieselben wie im Spotlight
  document.querySelectorAll("#hauptnav a").forEach((a) => a.insertAdjacentHTML("afterbegin", ikon(SEITEN.find(([, h]) => h === a.getAttribute("href"))?.[2]).s));
  pilleSetzen(true);
  route();
  ablaufStarten((erzwingen) => {
    if (!erzwingen && (eingegeben || ["graph", "einstellungen"].includes(ziel().name))) return false;
    route();
    return true;
  });
});
