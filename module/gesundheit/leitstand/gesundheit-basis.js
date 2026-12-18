// Gesundheit: gemeinsame Hilfen (Zahlen, Zeit, Glättung) und die Körperfigur mit ihren Bereichen.
import { html, datum } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";
import { masse, umriss } from "./gesundheit-koerper.js";

export const TAG = 864e5;
export const zahl = (x) => (x == null ? "" : Number(x.toFixed(Math.abs(x) >= 100 ? 0 : Math.abs(x) >= 10 ? 1 : 2)).toLocaleString(ZAHL));
export const tag = (z) => datum(String(z).slice(0, 10));
export const tMs = (z) => Date.parse(String(z).length === 4 ? `${z}-07-01` : String(z).length === 7 ? `${z}-15` : String(z).slice(0, 10));
export const iso = (t) => new Date(t).toISOString().slice(0, 10);
export const median = (a) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
export const einheit = (e) => (e ? (e === "%" ? " %" : ` ${e}`) : "");
export const wertText = (w) => (w.wert == null ? tr`${w.original} (Einheit unklar)` : `${w.operator}${zahl(w.wert)}${einheit(w.einheit)}`);
export const bereichText = (w) => (w.ref_min != null && w.ref_max != null ? `${zahl(w.ref_min)}–${zahl(w.ref_max)}` : w.ref_max != null ? `${T("bis", "ref")} ${zahl(w.ref_max)}` : w.ref_min != null ? tr`ab ${zahl(w.ref_min)}` : "");
export const marke = (m) => (m ? html`<span class="gs-marke">${m === "hoch" ? "▲ hoch" : "▼ tief"}</span>` : "");
export const gwert = (g, v) => `${g.key === "schritte" ? Math.round(v).toLocaleString(ZAHL) : zahl(v)}${einheit(g.einheit)}`;

/** Runde Skalenstriche zwischen lo und hi. */
export function striche(lo, hi, hoechstens) {
  const roh = (hi - lo) / hoechstens, p = 10 ** Math.floor(Math.log10(roh || 1)), s = [1, 2, 2.5, 5, 10].map((f) => f * p).find((x) => x >= roh - 1e-9) || 10 * p, aus = [];
  for (let v = Math.ceil(lo / s - 1e-9) * s; v <= hi + 1e-9; v += s) aus.push(Number(v.toFixed(6)));
  return aus;
}
/** Punkte {t, v} zu Tagen, Wochen oder Monaten bündeln (Median, dazu Spanne und Anzahl). */
export function buendeln(punkte, stufe) {
  const je = new Map();
  for (const p of punkte) {
    const d = new Date(p.t), k = stufe === "monat" ? Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 15) : stufe === "woche" ? p.t - ((d.getUTCDay() + 6) % 7) * TAG + 3 * TAG : p.t;
    (je.get(k) || je.set(k, []).get(k)).push(p);
  }
  return [...je].map(([t, ps]) => ({ t, v: median(ps.map((p) => p.v)), min: Math.min(...ps.map((p) => p.v)), max: Math.max(...ps.map((p) => p.v)), n: ps.length, geraet: [...new Set(ps.map((p) => p.geraet).filter(Boolean))].join(", "), p: ps[0] }));
}
export const LUECKE = { tag: 6 * TAG, woche: 30 * TAG, monat: 100 * TAG };
/** SVG-Pfad mit Unterbrechung bei Lücken. */
export const pfad = (ps, x, y, luecke = Infinity) => ps.map((p, i) => `${i && p.t - ps[i - 1].t <= luecke ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`).join("");

// ---------------------------------------------------------------- Bereiche des Körpers
export const BEREICHE = {
  schlaf: { name: "Schlaf", x: 260, y: 42, seite: "r", ly: 34, geraete: ["schlaf", "schlaf_tief", "schlaf_rem", "schlafpuls", "atemstoerung", "temp"], gruppen: [] },
  ohren: { name: "Ohren", x: 290, y: 66, seite: "r", ly: 96, geraete: ["laerm", "kopfhoerer"], gruppen: [] },
  kiefer: { name: "Zähne & Kiefer", x: 258, y: 90, seite: "l", ly: 70, geraete: [], gruppen: [] },
  herz: { name: "Herz & Kreislauf", x: 297, y: 174, seite: "r", ly: 178, geraete: ["rr_sys", "rr_dia", "puls", "ruhepuls", "hrv", "vo2max", "spo2", "atem"], gruppen: [], werte: ["rr_sys", "rr_dia", "puls"] },
  haut: { name: "Haut", x: 192, y: 172, seite: "l", ly: 160, geraete: [], gruppen: [] },
  bauch: { name: "Leber & Bauch", x: 238, y: 240, seite: "l", ly: 240, geraete: [], gruppen: ["Leber & Bauchspeicheldrüse"], werte: ["milz", "dao", "histamin", "ttg_iga", "ttg_igg"] },
  blut: { name: "Blut & Immunsystem", x: 342, y: 262, seite: "r", ly: 256, geraete: [], gruppen: ["Blutbild", "Entzündung & Immunsystem"], werte: ["ferritin", "eisen", "transferrin", "tsat", "tfr"] },
  niere: { name: "Nieren & Harnwege", x: 284, y: 276, seite: "r", ly: 334, geraete: [], gruppen: ["Niere & Elektrolyte"], werte: ["psa"] },
  stoffwechsel: { name: "Stoffwechsel", x: 250, y: 306, seite: "l", ly: 326, geraete: ["gewicht", "koerperfett", "magermasse"], gruppen: ["Stoffwechsel", "Hormone & Schilddrüse"], werte: ["gewicht", "groesse", "umfang_taille", "vitd", "b12", "holotc", "folat"] },
  bewegung: { name: "Bewegung", x: 232, y: 452, seite: "l", ly: 452, geraete: ["schritte", "sport"], gruppen: [] },
};
const IN_ANDEREM = new Set(["dao", "histamin", "ttg_iga", "ttg_igg"]);
export const werteVon = (b, d) => d.messgroessen.filter((g) => (b.werte || []).includes(g.key) || (b.gruppen.includes(g.gruppe) && !IN_ANDEREM.has(g.key)));

/** Was in einem Bereich anzusehen ist und wie alt die jüngste Angabe ist. */
export function lage(key, d) {
  const b = BEREICHE[key], werte = werteVon(b, d), geraete = d.geraete.filter((g) => b.geraete.includes(g.key));
  const eintraege = Object.entries(d.eintraege).flatMap(([art, es]) => es.filter((e) => e.bereich === key).map((e) => ({ ...e, art })));
  const hinweise = d.hinweise.filter((h) => (h.key ? werte.some((g) => g.key === h.key) && !h.erklaert_durch : h.bereich === key));
  const auffaellig = eintraege.filter((e) => e.auffaellig);
  const daten = [...werte.map((g) => g.letzter.zeit), ...geraete.map((g) => g.letzte), ...eintraege.filter((e) => e.art !== "offen").map((e) => e.bis || e.von)].filter(Boolean).map((z) => z.slice(0, 10)).sort();
  const punkte = hinweise.length + auffaellig.length, zuletzt = daten.at(-1);
  const alt = zuletzt && Date.parse(d.heute) - tMs(zuletzt) > 730 * TAG;
  return { b, key, werte, geraete, eintraege, hinweise, auffaellig, zuletzt, punkte, stufe: punkte ? "acht" : !zuletzt ? "leer" : alt ? "alt" : "gut",
    text: punkte ? (punkte === 1 ? "1 Punkt ansehen" : tr`${punkte} Punkte ansehen`) : !zuletzt ? "keine Daten" : alt ? tr`zuletzt ${zuletzt.slice(0, 4)}` : "nichts Auffälliges erfasst" };
}

const KOERPER = "M260 98L247 98C247 115 245 121 232 126C209 132 190 136 183 158C177 182 172 210 166 238C160 266 151 298 144 326C139 342 133 356 139 364C146 371 155 360 159 344C167 315 178 290 185 262C191 238 197 216 201 196C205 220 213 242 212 266C211 290 203 306 202 330C200 370 206 408 212 444C209 474 207 500 212 532C216 560 220 580 217 596C213 606 204 612 208 618C221 623 238 620 241 612C244 594 241 570 244 540C249 506 249 480 248 450C252 415 257 380 260 348Z";
const SYM = { acht: "!", gut: "✓", alt: "○", leer: "–" };

/** Die Figur: Umriss, Organe, Blutbahnen und je Bereich ein anklickbarer Punkt mit Beschriftung. */
export function figur(d, gewaehlt) {
  const puls = d.geraete.find((g) => g.key === "puls")?.letzte_90?.median || 60, m = masse(d), u = m.vorhanden ? umriss(m) : null;      // eigene Masse, sonst die Standardfigur
  const form = u ? u.d : KOERPER, kopf = u ? u.kopf : { cx: 260, cy: 62, rx: 31, ry: 40 };
  return html`<svg class="gf" viewBox="0 0 520 636" role="group" aria-label="Körper mit anklickbaren Bereichen" style="--schlag:${(60 / puls).toFixed(2)}s">
    <defs>
      <linearGradient id="gf-haut" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="gf-h1"/><stop offset="1" class="gf-h2"/></linearGradient>
      <clipPath id="gf-form"><ellipse cx="${kopf.cx}" cy="${kopf.cy.toFixed(1)}" rx="${kopf.rx.toFixed(1)}" ry="${kopf.ry.toFixed(1)}"/><path d="${form}"/><path d="${form}" transform="translate(520 0) scale(-1 1)"/></clipPath>
      <pattern id="gf-raster" width="12" height="12" patternUnits="userSpaceOnUse"><path d="M12 0H0V12" class="gf-gitter"/></pattern>
    </defs>
    <ellipse class="gf-boden" cx="260" cy="619" rx="92" ry="9"/>
    <g clip-path="url(#gf-form)">
      <rect x="120" y="10" width="280" height="620" fill="url(#gf-haut)"/><rect x="120" y="10" width="280" height="620" fill="url(#gf-raster)"/>
      <g class="gf-bahn"><path d="M270 196C262 230 261 270 261 320M261 320C248 380 234 440 230 600M261 320C274 380 288 440 292 600M268 178C240 150 206 146 192 168C180 220 164 280 148 352M268 178C292 150 316 148 328 168C340 220 356 280 372 352M264 176L260 60"/></g>
      <g class="gf-fluss"><path d="M270 196C262 230 261 270 261 320M261 320C248 380 234 440 230 600M261 320C274 380 288 440 292 600M268 178C240 150 206 146 192 168C180 220 164 280 148 352M268 178C292 150 316 148 328 168C340 220 356 280 372 352M264 176L260 60"/></g>
      <g class="gf-organ ${gewaehlt === "schlaf" ? "an" : ""}"><path d="M236 52C234 34 246 26 259 28C274 25 287 36 284 52C283 64 270 66 260 64C249 67 238 63 236 52Z"/><path class="gf-falte" d="M260 29V62M244 44C249 40 253 44 256 48M276 44C271 40 267 44 264 48"/></g>
      <g class="gf-lunge"><path d="M252 154C236 148 222 168 220 198C219 212 230 212 250 206ZM268 154C284 148 298 168 300 198C301 212 290 212 284 208Z"/></g>
      <g class="gf-organ ${gewaehlt === "bauch" ? "an" : ""}"><path d="M218 226C230 216 256 218 272 226C262 244 240 252 222 252C214 246 214 234 218 226Z"/></g>
      <g class="gf-organ ${gewaehlt === "niere" ? "an" : ""}"><path d="M236 264C228 262 226 276 230 286C234 292 241 288 239 280C237 275 241 268 236 264ZM284 264C292 262 294 276 290 286C286 292 279 288 281 280C283 275 279 268 284 264Z"/></g>
      <g class="gf-organ ${gewaehlt === "stoffwechsel" ? "an" : ""}"><path d="M238 298C246 290 276 290 284 298C290 312 280 326 260 328C240 326 230 312 238 298Z"/></g>
      <g class="gf-herz"><path d="M274 206C262 198 259 188 263 181C267 175 273 177 275 182C278 176 286 176 288 183C290 192 283 200 274 206Z"/></g>
    </g>
    ${Object.keys(BEREICHE).map((k) => {
      const l = lage(k, d), { b } = l, links = b.seite === "l", lx = links ? 150 : 370, kante = links ? 118 : 402;
      return html`<g class="gf-punkt ${l.stufe} ${k === gewaehlt ? "an" : ""}" role="button" tabindex="0" data-bereich="${k}" aria-pressed="${String(k === gewaehlt)}" aria-label="${b.name}: ${l.text}">
        <path class="gf-linie" d="M${b.x} ${b.y}L${lx} ${b.ly}H${kante + (links ? 4 : -4)}"/>
        <rect x="${links ? 0 : kante}" y="${b.ly - 20}" width="118" height="40" fill="transparent"/>
        <circle class="gf-halo" cx="${b.x}" cy="${b.y}" r="13"/><circle class="gf-kern" cx="${b.x}" cy="${b.y}" r="8"/><text class="gf-sym" x="${b.x}" y="${b.y + 3.8}" text-anchor="middle">${SYM[l.stufe]}</text>
        <text class="gf-name" x="${links ? kante - 4 : kante + 4}" y="${b.ly - 1}" text-anchor="${links ? "end" : "start"}">${b.name}</text>
        <text class="gf-text" x="${links ? kante - 4 : kante + 4}" y="${b.ly + 13}" text-anchor="${links ? "end" : "start"}">${l.punkte ? l.text : l.stufe === "gut" ? "unauffällig" : l.text}</text></g>`;
    })}</svg>`;
}
