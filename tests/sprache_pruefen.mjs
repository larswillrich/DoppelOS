// Findet Text der Leitstand-Oberfläche, der im Englischen deutsch bliebe. Aufruf: node tests/sprache_pruefen.mjs (läuft auch über test_sprache.py)
import fs from "node:fs";
import path from "node:path";
import { vorlagen } from "./vorlagen.mjs";

const fehler0 = [];
const STATIC = path.join(import.meta.dirname, "../leitstand/static");
const lies = (n) => fs.readFileSync(path.isAbsolute(n) ? n : path.join(STATIC, n), "utf8");
const modul = (quelle) => import("data:text/javascript;charset=utf-8," + encodeURIComponent(quelle));
const { EN, MUSTER } = await modul(lies("sprache-en.js"));
// Module bringen ihre Seiten (module/<id>/leitstand/*.js) und ihr Englisch (sprache-en.json) mit; der Server hängt es an sprache-en.js an
const MODULE = path.join(import.meta.dirname, "../module");
const modulSeiten = [];
for (const id of fs.readdirSync(MODULE).filter((x) => fs.existsSync(path.join(MODULE, x, "modul.json")))) {
  const ordner = path.join(MODULE, id, "leitstand");
  if (!fs.existsSync(ordner)) continue;
  const en = path.join(ordner, "sprache-en.json");
  if (fs.existsSync(en)) {
    for (const [k, v] of Object.entries(JSON.parse(lies(en)))) {
      if (Object.hasOwn(EN, k) && EN[k] !== v) fehler0.push(`module/${id}/leitstand/sprache-en.json: anders als im Kern: ${k}`);
      EN[k] = v;
    }
  }
  for (const x of fs.readdirSync(ordner).filter((x) => x.endsWith(".js"))) modulSeiten.push([`module/${id}/leitstand/${x}`, path.join(ordner, x)]);
}
globalThis.localStorage = { getItem: () => "en" };
const S = await modul(lies("sprache.js").replace('"/sprache-en.js"', JSON.stringify("data:text/javascript;charset=utf-8," + encodeURIComponent(lies("sprache-en.js")))));
const fehler = [...fehler0];

const hat = (k) => Object.hasOwn(EN, k);
const GLEICH = new Set(["open", "selected", "checked", "disabled", 'pathLength="1"', "Leitstand", "DoppelOS", "DE", "EN", "⌘K", "tesla", "esc", "Esc", "BMI", "module/gesundheit/gesundheit.py --einlesen", "_System/Ziele/Ziele.md", "_System/Scan-Sortierer/Ablage-Regeln.md", "Auto", "English"]);      // in beiden Sprachen gleich
const seiten = [...fs.readdirSync(STATIC).filter((x) => x.endsWith(".js") && !x.startsWith("sprache")).map((x) => [x, x]), ...modulSeiten];
for (const [datei, pfad] of seiten) {
  for (const { tag, teile, zeile } of vorlagen(lies(pfad))) {
    const keys = tag === "html" ? S.vorlagenSchluessel(teile) : tag === "tr" ? [teile.join("{}").replace(/\s+/g, " ").trim()].filter((k) => /\p{L}{2}/u.test(k.replace(/\{\}/g, ""))) : [];
    for (const k of keys) if (!hat(k) && !GLEICH.has(k)) fehler.push(`${datei}:${zeile}: ohne Übersetzung: ${k}`);
    const roh = teile.join("{}");
    if (!tag && (/[äöüÄÖÜß]/.test(roh) || hat(roh.replace(/\s+/g, " ").trim()))) fehler.push(`${datei}:${zeile}: tr\`…\` fehlt: ${roh.slice(0, 80)}`);
  }
}
for (const k of S.vorlagenSchluessel([lies("index.html").replace(/[\s\S]*<body>/, "").replace(/<script[\s\S]*/, "")])) if (!hat(k) && !GLEICH.has(k)) fehler.push(`index.html: ohne Übersetzung: ${k}`);
const zahl = (s, re) => (s.match(re) || []).length;
for (const [k, v] of [...Object.entries(EN), ...Object.entries(MUSTER)]) if (zahl(k, /\{\}/g) !== zahl(v, /\{\d*\}/g)) fehler.push(`sprache-en.js: Platzhalter passen nicht: ${k}`);

// ---- Die Übersetzung selbst
const gleich = (ist, soll) => { if (ist !== soll) fehler.push(`erwartet ${JSON.stringify(soll)}, bekommen ${JSON.stringify(ist)}`); };
const { T, tr, vorlage } = S;
const bau = (teile, ...w) => vorlage(teile).map((x) => (typeof x === "string" ? x : x.t ? T(w[x.i]) : w[x.i])).join("");
gleich(T("Überfällig"), "Overdue");
gleich(T(" · Endpunkt"), " · end point");
gleich(T("Lage", "eig"), "Location");
gleich(T("Mutter · verstorben"), "Mother · deceased");
gleich(T("Ehefrau von Max (Bruder)"), "Wife of Max (Brother)");
gleich(T("Fristgerechte Zahlung der Rechnung"), "Fristgerechte Zahlung der Rechnung");      // Inhalt aus Dokumenten bleibt
gleich(tr`vor ${3} T.`, "3 d ago");
gleich(bau`<b title="Öffnen" data-typ="${"Vertrag"}">${"Vertrag"} · ${"x"}</b>`, '<b title="Open" data-typ="Vertrag">Contract · x</b>');
gleich(bau`<option value="${"Blutbild"}">${"Blutbild"}</option>`, '<option value="Blutbild">Blood count</option>');

if (fehler.length) { console.error(fehler.join("\n")); process.exit(1); }
console.log(`${Object.keys(EN).length} Einträge, alles übersetzt`);
