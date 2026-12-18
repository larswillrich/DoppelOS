// Findet Text der Finanzseiten, der auf Deutsch englisch bliebe. Aufruf: node tests/finanzsprache_pruefen.mjs [Ordner] (läuft auch über test_sprache.py)
import fs from "node:fs";
import path from "node:path";
import { vorlagen } from "./vorlagen.mjs";

const APP = path.join(import.meta.dirname, "../module/finanzen/dienst/app");
const STATIC = process.argv[2] || path.join(import.meta.dirname, "../module/finanzen/dienst/static");
const lies = (n, ordner = STATIC) => fs.readFileSync(path.join(ordner, n), "utf8");
const lade = (wahl) => new Function("location", "localStorage", "document", `${lies("sprache-de.js")}\n${lies("sprache.js")}\nreturn { DE, MUSTER, DEUTSCH, ...spracheWerkzeug }`)(
  { search: `?sprache=${wahl}` }, { getItem: () => null, setItem() {} }, { documentElement: {} });
const { DE, MUSTER, T, tr, html, vorlagenSchluessel } = lade("de"), EN = lade("en");
const fehler = [], eng = (s) => s.replace(/\s+/g, " ").trim(), hat = (k) => Object.hasOwn(DE, k);
const hatText = (k) => /\p{L}{2}/u.test(k.replace(/\{\}/g, ""));
// In beiden Sprachen gleich: Namen, Währungen, Dateiarten
const GLEICH = new Set(["{} (Alt+{})", "UBS", "Revolut", "CHF", "EUR", "USD", "GBP", "CH", "1 EUR =", "camt.053", "CSV", "data/inbox", "1 EUR = {} CHF", "UBS → Revolut", "→ Revolut", "https://localhost:8000/api/connect/enablebanking/callback?code=…"]);
const pruefe = (wo, k) => { if (!hat(k) && !GLEICH.has(k)) fehler.push(`${wo}: ohne Übersetzung: ${k}`); };

for (const datei of fs.readdirSync(STATIC).filter((x) => x.endsWith(".js") && !x.startsWith("sprache") && x !== "aktualisierung.js")) {
  const quelle = lies(datei);
  for (const { tag, teile, zeile } of vorlagen(quelle)) {
    const roh = eng(teile.join("{}")), keys = vorlagenSchluessel(teile);
    if (tag === "html") keys.forEach((k) => pruefe(`${datei}:${zeile}`, k));
    else if (tag === "tr") { if (hatText(roh)) pruefe(`${datei}:${zeile}`, roh); }
    else if (hat(roh) && hatText(roh) || /<\/?[a-z]/i.test(roh) && keys.some((k) => !GLEICH.has(k))) fehler.push(`${datei}:${zeile}: html\`…\` oder tr\`…\` fehlt: ${roh.slice(0, 80)}`);
  }
  for (const [, k] of quelle.matchAll(/\bT\("((?:[^"\\]|\\.)*)"\)/g)) pruefe(datei, eng(k));
}
for (const seite of fs.readdirSync(STATIC).filter((x) => x.endsWith(".html"))) {
  const q = lies(seite), koerper = q.replace(/[\s\S]*<body>/, "").replace(/<script[\s\S]*/, "").replaceAll("&amp;", "&");
  for (const k of vorlagenSchluessel([koerper])) pruefe(seite, k);
  if (!/<script src="\/static\/sprache-de\.js"><\/script>\s*<script src="\/static\/sprache\.js"><\/script>[\s\S]*<script src="\/static\/nav\.js[\s\S]*<script>seiteUebersetzen\(\);<\/script>/.test(q)) fehler.push(`${seite}: Sprachschicht nicht eingebunden`);
}
// Beschriftungen, die der Dienst liefert
const liste = (datei, name) => lies(datei, APP).match(new RegExp(`^${name}\\b[^=]*= [\\[({][\\s\\S]*?^[\\])}]`, "m"))?.[0] || "";
const server = [...liste("spending.py", "CATEGORIES").matchAll(/: +\("([^"]+)"/g), ...liste("planner.py", "GROUPS").matchAll(/\("\w+", "([^"]+)"\)/g), ...liste("wealth.py", "GROUPS").matchAll(/\("\w+", "([^"]+)"\)/g)].map((m) => m[1]);
if (server.length < 30) fehler.push(`nur ${server.length} Beschriftungen in PersonalAccountManager/app gefunden`);
server.forEach((k) => pruefe("app", k));

const zahl = (s, re) => (s.match(re) || []).length;
for (const [k, v] of [...Object.entries(DE), ...Object.entries(MUSTER)]) {
  if (zahl(k, /\{\}/g) !== zahl(v, /\{\d*\}/g)) fehler.push(`sprache-de.js: Platzhalter passen nicht: ${k}`);
  if (v.includes("ß")) fehler.push(`sprache-de.js: ss statt ß: ${v}`);
}

// ---- Die Übersetzung selbst
const gleich = (ist, soll) => { if (ist !== soll) fehler.push(`erwartet ${JSON.stringify(soll)}, bekommen ${JSON.stringify(ist)}`); };
gleich(T("Sync failed: "), "Abgleich fehlgeschlagen: ");
gleich(T("Payslip a/b.pdf"), "Lohnabrechnung a/b.pdf");
gleich(T("Muster AG"), "Muster AG");
gleich(tr`Saved ${"Jan 2030"}`, "Jan 2030 gespeichert");
gleich(html`<b title="Save" data-k="${"Cash"}">Total ${"Cash"}</b>`, '<b title="Save" data-k="Cash">Total Cash</b>'.replace('"Save"', '"Speichern"'));
gleich(EN.html`<b title="Save">${1} loans</b>`, '<b title="Save">1 loans</b>');
gleich(EN.tr`Saved ${"x"}` + EN.T("Salary"), "Saved xSalary");

if (fehler.length) { console.error([...new Set(fehler)].join("\n")); process.exit(1); }
console.log(`${Object.keys(DE).length} Einträge, alles übersetzt`);
