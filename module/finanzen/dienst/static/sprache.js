// Language of the finance pages: English is the source in the code, German comes from /static/sprache-de.js.
// The Leitstand's DE/EN button decides (?sprache= in the address); opened on its own, the page keeps the last choice.
//   T("Salary")            a fixed term, also labels from the server; unknown text comes back unchanged
//   tr`${n} months`        a sentence with values, key "{} months"; the German text may reorder them with {1} {0}
//   html`<b>Total</b> …`   a template: its visible text and title/placeholder/aria-label are translated, values are not
// Own texts (plan items, notes, positions) are stored in the language they were written in; their German version comes
// from the database (app/texts.py, loaded by eigeneTexte). Only the display changes, never what is stored.
// Same idea as leitstand/static/sprache.js. Check: tests/finanzsprache_pruefen.mjs
const DEUTSCH = (() => {
  const wahl = new URLSearchParams(location.search).get("sprache");
  try {
    if (wahl === "de" || wahl === "en") localStorage.setItem("sprache", wahl);
    return (wahl || localStorage.getItem("sprache") || "de") !== "en";
  } catch { return wahl !== "en"; }
})();
document.documentElement.lang = DEUTSCH ? "de" : "en";
// Base currency and number format from the region setting (/static/region.js); numbers keep it in both languages
const BASIS = (globalThis.REGION || {}).waehrung || "CHF", ZAHL = (globalThis.REGION || {}).zahlenformat || "de-CH";
const DATUM = DEUTSCH ? (ZAHL.startsWith("de") ? ZAHL : "de-CH") : "en-GB";      // dates in words
const MONTHS = DEUTSCH ? ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
  : ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const TAG = DEUTSCH ? "." : "";                 // "5. Dez" / "5 Dec"

const spracheWerkzeug = (() => {
  const eng = (s) => s.replace(/\s+/g, " ").trim();
  const eigene = new Map(), zerlegt = new WeakMap(), MARKE = "\u0001";
  const ATTRIBUTE = new Set(["title", "aria-label", "placeholder", "data-title"]);
  const hatText = (k) => /\p{L}{2}/u.test(k.replace(/\{\}/g, ""));
  const maskiert = (s) => s.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
  const regeln = DEUTSCH ? Object.entries(MUSTER).map(([k, v]) => [new RegExp(`^${maskiert(k).replace(/\{\}/g, "(.+?)")}$`), v]) : [];
  const fest = (k) => (Object.hasOwn(DE, k) ? DE[k] : undefined);
  const fuellen = (muster, werte) => { let n = 0; return muster.replace(/\{(\d*)\}/g, (_, i) => werte[i === "" ? n++ : Number(i)] ?? ""); };

  function T(s) {
    if (!DEUTSCH || typeof s !== "string" || !s) return s;
    const k = eng(s);
    let aus = fest(k) ?? eigene.get(k);
    if (aus === undefined) for (const [re, v] of regeln) { const m = k.match(re); if (m) { aus = fuellen(v, m.slice(1)); break; } }
    return aus === undefined ? s : s.match(/^\s*/)[0] + aus + s.match(/\s*$/)[0];
  }
  function tr(teile, ...werte) {
    const roh = teile.join("{}"), v = DEUTSCH ? fest(eng(roh)) : undefined;
    return v === undefined ? teile.reduce((a, t, i) => a + t + (i < werte.length ? werte[i] : ""), "")
      : roh.match(/^\s*/)[0] + fuellen(v, werte) + roh.match(/\s*$/)[0];
  }
  /** Template → pieces [{text, sichtbar, attribut}]; the values stand in the text as MARKE. */
  function stuecke(teile) {
    const aus = [];
    for (const [x] of teile.join(MARKE).matchAll(/<!--[\s\S]*?-->|<\/?[a-zA-Z](?:"[^"]*"|[^">])*>|[^<]+|</g)) {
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
  const vorlagenSchluessel = (teile) => stuecke(teile).filter((x) => x.sichtbar).map((x) => schluessel(x.text)).filter(hatText);
  /** → [fixed text or the number of a value], prepared once per template */
  function vorlage(teile) {
    let fertig = zerlegt.get(teile);
    if (fertig) return fertig;
    fertig = [];
    let n = 0;
    for (const { text, sichtbar, attribut } of stuecke(teile)) {
      const k = sichtbar ? schluessel(text) : "", v = DEUTSCH && hatText(k) ? fest(k) : undefined;
      let lauf = 0;
      const muster = v === undefined ? text.replaceAll(MARKE, "{}") : text.match(/^\s*/)[0] + (attribut ? v.replaceAll('"', "&quot;") : v) + text.match(/\s*$/)[0];
      let ab = 0;
      for (const m of muster.matchAll(/\{(\d*)\}/g)) { fertig.push(muster.slice(ab, m.index), n + (m[1] === "" ? lauf++ : Number(m[1]))); ab = m.index + m[0].length; }
      fertig.push(muster.slice(ab));
      n += text.split(MARKE).length - 1;
    }
    zerlegt.set(teile, fertig);
    return fertig;
  }
  const html = (teile, ...werte) => vorlage(teile).map((x) => (typeof x === "string" ? x : werte[x])).join("");

  /** Fixed text of the page itself; runs once at the end of <body>, before the page's own script fills in values. */
  function seiteUebersetzen() {
    if (!DEUTSCH) return;
    const lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (lauf.nextNode()) if (lauf.currentNode.parentNode.tagName !== "SCRIPT") lauf.currentNode.data = T(lauf.currentNode.data);
    for (const el of document.querySelectorAll("body *")) for (const a of ATTRIBUTE) if (el.hasAttribute(a)) el.setAttribute(a, T(el.getAttribute(a)));
    document.title = document.title.split(" · ").map(T).join(" · ");
  }
  /** German versions of stored texts. Without them the page simply shows the stored text. */
  let geladen;
  const eigeneTexte = () => (geladen ??= DEUTSCH
    ? fetch("/api/texts").then((r) => (r.ok ? r.json() : {})).then((t) => Object.entries(t).forEach(([k, v]) => eigene.set(eng(k), v))).catch(() => {})
    : Promise.resolve());
  /** Readable reason of a failed request, "400 No code found …" */
  async function grund(r) {
    const text = await r.text();
    try { const d = JSON.parse(text).detail; if (typeof d === "string") return `${r.status} ${T(d)}`; } catch { /* plain text */ }
    return `${r.status} ${text}`;
  }
  function spracheWechseln() {
    try { localStorage.setItem("sprache", DEUTSCH ? "en" : "de"); } catch { return; }
    const p = new URLSearchParams(location.search);
    p.delete("sprache");
    if (p.size !== new URLSearchParams(location.search).size) location.search = p; else location.reload();
  }
  return { T, tr, html, seiteUebersetzen, eigeneTexte, grund, spracheWechseln, vorlagenSchluessel };
})();
const { T, tr, html, seiteUebersetzen, eigeneTexte, grund, spracheWechseln } = spracheWerkzeug;
