// Sprache der Oberfläche: Deutsch ist die Quelle im Code, Englisch kommt aus dem Wörterbuch /sprache-en.js.
// html`` (app.js) übersetzt den sichtbaren Text seiner Vorlagen und eingesetzte feste Begriffe (auch vom Server) selbst.
// Nur Text, der anders entsteht, braucht Hilfe: tr`…` für Vorlagen mit Werten, T("…") für textContent und Graph-Beschriftungen.
// Schlüssel ist der deutsche Text, Werte stehen als {} darin: tr`vor ${n} T.` → "vor {} T.". Im Englischen geht auch {1}, {0} …
// Inhalte aus Dokumenten (Fristen, Zusammenfassungen, Namen) bleiben, wie sie sind. Prüfen: tests/test_sprache.py
import { EN, MUSTER } from "/sprache-en.js";

const lies = () => { try { return globalThis.localStorage?.getItem("sprache"); } catch { return null; } };
export const ENGLISCH = lies() === "en";
// Zahlenformat aus Einstellungen → Region (/region.js), gilt in beiden Sprachen; Daten in Worten je Sprache
export const ZAHL = (globalThis.REGION || {}).zahlenformat || "de-CH";
export const DATUM = ENGLISCH ? "en-GB" : (ZAHL.startsWith("de") ? ZAHL : "de-CH");
/** Im Browser merken und neu laden: Beschriftungen stehen auch in Konstanten und im Graph. */
export function spracheUebernehmen(s) {
  if (s === (ENGLISCH ? "en" : "de")) return;
  try { localStorage.setItem("sprache", s); } catch { return; }
  if (lies() === s) location.reload();
}
/** Wahl in den Einstellungen speichern, damit sie auch für die Menüleisten-App und andere Browser gilt. */
export async function spracheSetzen(s) {
  try { await fetch("/api/sprache", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sprache: s }) }); } catch { /* dann gilt sie nur hier */ }
  spracheUebernehmen(s);
}
export const spracheWechseln = () => spracheSetzen(ENGLISCH ? "de" : "en");

const eng = (s) => s.replace(/\s+/g, " ").trim();
const maskiert = (s) => s.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
const REGELN = Object.entries(MUSTER).map(([k, v]) => [new RegExp(`^${maskiert(k).replace(/\{\}/g, "(.+?)")}$`), v]);
const hatText = (k) => /\p{L}{2}/u.test(k.replace(/\{\}/g, ""));
const fuellen = (muster, werte) => { let n = 0; return muster.replace(/\{(\d*)\}/g, (_, i) => werte[i === "" ? n++ : Number(i)] ?? ""); };
const nachschlagen = (k) => (Object.hasOwn(EN, k) ? EN[k] : undefined);

function begriff(k) {
  const direkt = nachschlagen(k);
  if (direkt !== undefined) return direkt;
  for (const [re, v] of REGELN) { const m = k.match(re); if (m) return fuellen(v, m.slice(1).map((x) => begriff(x))); }
  if (k.includes(" · ")) return k.split(" · ").map(begriff).join(" · ");
  return k;
}
/** Fester Begriff. Unbekanntes kommt unverändert zurück. kontext trennt gleiche Wörter mit anderer Bedeutung ("eig|Lage"). */
export function T(s, kontext) {
  if (!ENGLISCH || typeof s !== "string" || !s || s.length > 300) return s;
  const k = eng(s), aus = (kontext && nachschlagen(`${kontext}|${k}`)) ?? begriff(k);
  return aus === k ? s : s.match(/^\s*/)[0] + aus + s.match(/\s*$/)[0];
}
/** Vorlage mit Werten, ergibt einfachen Text. */
export function tr(teile, ...werte) {
  if (!ENGLISCH) return teile.reduce((a, t, i) => a + t + (i < werte.length ? werte[i] : ""), "");
  const roh = teile.join("{}"), k = eng(roh), v = nachschlagen(k), w = werte.map((x) => T(x));
  return roh.match(/^\s*/)[0] + fuellen(v ?? roh.trim(), w) + roh.match(/\s*$/)[0];
}

// ---------------------------------------------------------------- HTML-Vorlagen
// Eine Vorlage wird einmal zerlegt: fester Text (übersetzt) und Plätze für Werte. Nur Werte im sichtbaren Text oder in
// sprechenden Attributen werden nachgeschlagen; data-*, href, class und value bleiben unberührt.
const ATTRIBUTE = new Set(["title", "aria-label", "placeholder", "data-tipp", "alt", "label"]);
const MARKE = "\u0001";
const zerlegt = new WeakMap();

/** Stücke einer Vorlage: [{text, sichtbar, attribut}], Werte stehen als MARKE im Text. */
function stuecke(teile) {
  const s = teile.join(MARKE), aus = [];
  const re = /<!--[\s\S]*?-->|<\/?[a-zA-Z](?:"[^"]*"|[^">])*>|[^<]+|</g;
  for (const [x] of s.matchAll(re)) {
    if (x[0] !== "<") { aus.push({ text: x, sichtbar: true }); continue; }
    let ab = 0;
    for (const m of x.matchAll(/([\w-]+)="([^"]*)"/g)) {
      if (!ATTRIBUTE.has(m[1])) continue;
      const von = m.index + m[1].length + 2;
      aus.push({ text: x.slice(ab, von) }, { text: m[2], sichtbar: true, attribut: true });
      ab = von + m[2].length;
    }
    aus.push({ text: x.slice(ab) });
  }
  return aus;
}
const schluessel = (text) => eng(text.replaceAll(MARKE, "{}"));
/** Alle Schlüssel einer Vorlage, die eine Übersetzung brauchen (für die Prüfung). */
export const vorlagenSchluessel = (teile) => stuecke(teile).filter((x) => x.sichtbar).map((x) => schluessel(x.text)).filter(hatText);

/** → [fester Text oder {i: Nummer des Werts, t: übersetzen?}] */
export function vorlage(teile) {
  let fertig = zerlegt.get(teile);
  if (fertig) return fertig;
  fertig = [];
  let n = 0;
  for (const { text, sichtbar, attribut } of stuecke(teile)) {
    const anzahl = text.split(MARKE).length - 1, k = sichtbar ? schluessel(text) : "", v = sichtbar && hatText(k) ? nachschlagen(k) : undefined;
    if (v === undefined) text.split(MARKE).forEach((x, i) => { if (i) fertig.push({ i: n + i - 1, t: !!sichtbar }); if (x) fertig.push(x); });
    else {
      const muster = text.match(/^\s*/)[0] + (attribut ? v.replaceAll('"', "&quot;") : v) + text.match(/\s*$/)[0];
      let ab = 0, lauf = 0;
      for (const m of muster.matchAll(/\{(\d*)\}/g)) { fertig.push(muster.slice(ab, m.index), { i: n + (m[1] === "" ? lauf++ : Number(m[1])), t: true }); ab = m.index + m[0].length; }
      fertig.push(muster.slice(ab));
    }
    n += anzahl;
  }
  zerlegt.set(teile, fertig);
  return fertig;
}

/** Fester Text aus index.html: einmal beim Start. */
export function seiteUebersetzen(wurzel = document.body) {
  if (!ENGLISCH) return;
  const lauf = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
  while (lauf.nextNode()) lauf.currentNode.data = T(lauf.currentNode.data);
  for (const el of wurzel.querySelectorAll("*")) for (const a of ATTRIBUTE) if (el.hasAttribute(a)) el.setAttribute(a, T(el.getAttribute(a)));
}
