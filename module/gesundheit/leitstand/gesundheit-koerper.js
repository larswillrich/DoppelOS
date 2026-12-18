// Gesundheit: Körperumriss aus den gespeicherten Körpermassen und die Ansicht «Körpermasse».
// Alle Zahlen kommen aus /api/gesundheit/uebersicht (Gruppe «Körpermasse», Eintrag mit daten.art = "koerper"); hier stehen nur Verhältnisse als Ersatz.
import { html } from "/app.js";
import { T, tr, DATUM, ENGLISCH, ZAHL } from "/sprache.js";

const cm = (x) => `${Number(x.toFixed(1)).toLocaleString(ZAHL)} cm`;
const dez = (s) => (ENGLISCH ? s : s.replace(".", ","));
const MITTEL = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** Körpermasse des jüngsten Messtags: {key: {wert (Mittel), einzel, name, notiz, quelle, zeit}}, dazu Grösse und Messung aus den Aufnahmen. */
export function masse(d) {
  const je = {};
  for (const g of d.messgroessen.filter((x) => x.gruppe === "Körpermasse")) {
    const tagZ = g.letzter.zeit.slice(0, 10), ws = g.werte.filter((w) => w.wert != null && w.zeit.slice(0, 10) === tagZ);
    if (ws.length) je[g.key] = { key: g.key, name: g.name, wert: MITTEL(ws.map((w) => w.wert)), einzel: ws.map((w) => w.wert), notiz: ws.map((w) => w.notiz).filter(Boolean).at(-1) || "", quelle: ws.at(-1).quelle, zeit: tagZ };
  }
  const groesse = d.messgroessen.find((g) => g.key === "groesse")?.letzter, bild = Object.values(d.eintraege).flat().find((e) => e.daten?.art === "koerper");
  return { je, groesse, bild: bild?.daten, eintrag: bild, vorhanden: Boolean(groesse?.wert && (Object.keys(je).length || bild)) };
}

/** Masse der Figur in cm. Gemessene Breiten gehen vor, Umfänge werden zu Durchmessern, der Rest folgt üblichen Verhältnissen zur Grösse. */
function proportionen(m) {
  const H = m.groesse.wert, b = m.bild?.breiten || {}, h = m.bild?.hoehen || {}, u = (k, f = 1) => (m.je[k] ? (m.je[k].wert / Math.PI) * f : null), w = (k) => m.je[k]?.wert;
  return { H, kopf: b.kopf || u("umfang_kopf", 0.85) || 0.083 * H, kinn: h.kinn || 0.872 * H, hals: b.hals || u("umfang_hals") || 0.064 * H,
    schulterH: h.schulter || 0.82 * H, gelenk: b.schultergelenk || 0.21 * H, schulter: b.schulter || 0.24 * H,
    brust: b.brust || u("umfang_brust") || 0.175 * H, brustH: h.brust || 0.74 * H, taille: b.taille || u("umfang_taille", 1.15) || 0.165 * H, tailleH: h.taille || 0.63 * H,
    huefte: b.huefte || u("umfang_huefte", 1.18) || 0.19 * H, huefteH: h.huefte || 0.47 * H, schritt: w("schrittlaenge") || 0.46 * H,
    schenkel: b.oberschenkel || u("umfang_oberschenkel") || 0.095 * H, wade: b.wade || u("umfang_wade") || 0.066 * H, knoechel: u("umfang_knoechel", 0.9) || 0.035 * H,
    oberarm: u("umfang_oberarm") || 0.055 * H, unterarm: u("umfang_unterarm") || 0.046 * H, handgelenk: u("umfang_handgelenk") || 0.03 * H,
    arm: w("armlaenge") || 0.32 * H, hand: 0.1 * H, fuss: w("fussbreite") || 0.053 * H };
}

/** Linke Körperhälfte als Pfad (rechts wird gespiegelt), Kopf als Ellipse und Ankerpunkte für Massbänder. Koordinaten: Mitte mx, Boden yb, s Einheiten je cm. */
export function umriss(m, { mx = 260, yb = 618, hoch = 596 } = {}) {
  const p = proportionen(m), s = hoch / p.H, X = (dx) => mx + dx * s, Y = (z) => yb - z * s;
  const winkel = (12 * Math.PI) / 180, ax = -(p.schulter / 2 - p.oberarm / 2), az = p.schulterH - 6, sn = Math.sin(winkel), cs = Math.cos(winkel);
  const arm = (t, breite, seite) => [ax - sn * t + seite * cs * breite / 2 * -1, az - cs * t + seite * sn * breite / 2];   // seite 1 = aussen, -1 = innen
  const L = p.arm, kx = p.huefte / 4 + 0.3, knie = p.wade * 0.92;
  const pkt = [[-p.hals / 2, p.kinn + 2], [-p.hals / 2, p.kinn - 3], [-p.hals / 2 - 1.5, p.schulterH + 4.5], [-p.gelenk / 2 + 1, p.schulterH + 1.5], [-p.schulter / 2 + 0.5, p.schulterH - 3], [-p.schulter / 2, p.schulterH - 9],
    arm(0.25 * L, p.oberarm, 1), arm(0.52 * L, p.unterarm * 0.95, 1), arm(0.65 * L, p.unterarm, 1), arm(L, p.handgelenk, 1), arm(L + 0.45 * p.hand, 0.5 * p.hand, 1), arm(L + p.hand, 0.15 * p.hand, 1),
    arm(L + p.hand, 0.15 * p.hand, -1), arm(L + 0.5 * p.hand, 0.42 * p.hand, -1), arm(L, p.handgelenk, -1), arm(0.65 * L, p.unterarm, -1), arm(0.52 * L, p.unterarm * 0.95, -1),
    [-p.brust / 2 - 0.6, p.schulterH - 12], [-p.brust / 2, p.brustH], [-p.taille / 2, p.tailleH], [-p.huefte / 2, p.huefteH], [-p.huefte / 2 + 0.3, p.schritt - 5],
    [-(kx + knie / 2), 0.275 * p.H], [-(kx + 0.6 + p.wade / 2), 0.2 * p.H], [-(kx + 0.3 + p.knoechel / 2), 0.045 * p.H], [-(kx + 0.3 + p.fuss / 2 + 1.5), 0.012 * p.H], [-(kx + 0.3 + p.fuss / 2 + 1), 0],
    [-(kx + 0.3 - p.fuss / 2 + 1), 0], [-(kx + 0.3 - p.knoechel / 2), 0.05 * p.H], [-(kx + 0.6 - p.wade / 2), 0.2 * p.H], [-(kx - knie / 2), 0.28 * p.H], [-(p.huefte / 2 - 0.3 - p.schenkel), p.schritt - 5], [0, p.schritt]]
    .map(([dx, z]) => [X(dx), Y(z)]);
  let weg = `M${mx} ${Y(p.kinn + 2).toFixed(1)}L${pkt[0][0].toFixed(1)} ${pkt[0][1].toFixed(1)}`;
  for (let i = 0; i < pkt.length - 1; i++) {      // Catmull-Rom: weiche Kurve durch alle Punkte
    const a = pkt[Math.max(i - 1, 0)], b1 = pkt[i], c = pkt[i + 1], e = pkt[Math.min(i + 2, pkt.length - 1)];
    weg += `C${(b1[0] + (c[0] - a[0]) / 6).toFixed(1)} ${(b1[1] + (c[1] - a[1]) / 6).toFixed(1)} ${(c[0] - (e[0] - b1[0]) / 6).toFixed(1)} ${(c[1] - (e[1] - b1[1]) / 6).toFixed(1)} ${c[0].toFixed(1)} ${c[1].toFixed(1)}`;
  }
  const armMitte = (t) => [ax - sn * t, az - cs * t], band = (dx0, dx1, z) => ({ x0: X(dx0), x1: X(dx1), y: Y(z) });
  const amArm = (t, breite) => { const [x, z] = armMitte(t); return band(-(x - breite / 2), -(x + breite / 2), z); };     // rechter Arm (gespiegelt)
  const schenkelX = -(p.huefte / 2 - 0.3), beinX = -(kx + 0.6);
  return { d: `${weg}Z`, s, X, Y, p, kopf: { cx: mx, cy: Y((p.H + p.kinn) / 2 - 0.5), rx: (p.kopf / 2) * 1.07 * s, ry: ((p.H - p.kinn) / 2) * s + 1 },
    hand: { x: X(-armMitte(L)[0]), y: Y(armMitte(L)[1]) }, schulterPunkt: { x: X(-ax), y: Y(az + 4) },
    anker: { umfang_kopf: band(-p.kopf / 2 * 1.07, p.kopf / 2 * 1.07, p.H - (p.H - p.kinn) * 0.36), umfang_hals: band(-p.hals / 2, p.hals / 2, p.kinn - 3), umfang_brust: band(-p.brust / 2, p.brust / 2, p.brustH),
      umfang_taille: band(-p.taille / 2, p.taille / 2, p.tailleH), umfang_huefte: band(-p.huefte / 2, p.huefte / 2, p.huefteH), umfang_oberschenkel: band(schenkelX, schenkelX + p.schenkel, p.schritt - 6),
      umfang_wade: band(beinX - p.wade / 2, beinX + p.wade / 2, 0.2 * p.H), umfang_knoechel: band(-(kx + 0.3) - p.knoechel / 2, -(kx + 0.3) + p.knoechel / 2, 0.045 * p.H),
      umfang_oberarm: amArm(0.25 * L, p.oberarm), umfang_unterarm: amArm(0.65 * L, p.unterarm), umfang_handgelenk: amArm(L, p.handgelenk),
      schulterbreite: band(-p.schulter / 2, p.schulter / 2, p.schulterH - 6), fuss: band(kx + 0.3 - p.fuss / 2 + 1, kx + 0.3 + p.fuss / 2 + 1, 0) } };
}

const LINKS = ["umfang_kopf", "umfang_hals", "umfang_brust", "umfang_taille", "umfang_huefte", "umfang_oberschenkel", "umfang_wade", "umfang_knoechel"];
const RECHTS = ["schulterbreite", "ruecken_schulter", "umfang_oberarm", "umfang_unterarm", "armlaenge", "umfang_handgelenk", "rumpflaenge", "schrittlaenge", "fusslaenge", "fussbreite"];
const KURZ = { umfang_kopf: "Kopf", umfang_hals: "Hals", umfang_brust: "Brust", umfang_taille: "Taille", umfang_huefte: "Hüfte", umfang_oberschenkel: "Oberschenkel", umfang_wade: "Wade", umfang_knoechel: "Knöchel",
  umfang_oberarm: "Oberarm", umfang_unterarm: "Unterarm", umfang_handgelenk: "Handgelenk", schulterbreite: "Schulterbreite", ruecken_schulter: "Rücken bis Schulter", armlaenge: "Armlänge", rumpflaenge: "Rumpflänge",
  schrittlaenge: "Schrittlänge", fusslaenge: "Fusslänge", fussbreite: "Fussbreite" };
/** Urteil der Nachmessung aus dem Anfang der Notiz. */
export const urteil = (notiz) => { const t = (notiz || "").toLowerCase(); return t.startsWith("bestätigt") ? ["gut", "bestätigt"] : t.startsWith("plausibel") ? ["gut", "plausibel"] : t.startsWith("ungeprüft") ? ["leer", "ungeprüft"] : t ? ["acht", t.startsWith("unsicher") ? "unsicher" : "eher zu hoch"] : ["leer", ""]; };

/** Die Ansicht: Figur mit Massbändern und Beschriftung, Tabelle mit Nachmessung, Aufnahmen. */
export function koerperbild(d, quelle) {
  const m = masse(d);
  if (!m.vorhanden) return "";
  const B = 660, mx = B / 2, u = umriss(m, { mx, yb: 628, hoch: 580 }), a = u.anker, H = m.groesse.wert, yKopf = u.Y(H);
  const zeilenL = LINKS.filter((k) => m.je[k]), zeilenR = RECHTS.filter((k) => m.je[k]);
  const ziel = { ruecken_schulter: { x: u.X(u.p.gelenk / 4), y: u.Y(u.p.schulterH - 2) }, armlaenge: { x: (u.schulterPunkt.x + u.hand.x) / 2 + 9, y: (u.schulterPunkt.y + u.hand.y) / 2 }, rumpflaenge: { x: mx + 4, y: (u.Y(u.p.schulterH) + u.Y(u.p.schritt)) / 2 },
    schrittlaenge: { x: mx + 4, y: u.Y(u.p.schritt / 2) }, fusslaenge: { x: a.fuss.x1, y: a.fuss.y - 3 }, fussbreite: { x: (a.fuss.x0 + a.fuss.x1) / 2, y: a.fuss.y + 3 } };
  // Beschriftungen gleichmässig verteilen, aber in der Reihenfolge der Körperhöhe
  const spalte = (keys, links) => {
    const roh = keys.map((k) => ({ k, y: (a[k] || ziel[k]).y })).sort((x, y) => x.y - y.y), ab = 31;
    roh.forEach((r, i) => { r.ly = Math.max(r.y, i ? roh[i - 1].ly + ab : 40); });
    for (let i = roh.length - 1; i >= 0; i--) roh[i].ly = Math.min(roh[i].ly, i === roh.length - 1 ? 622 : roh[i + 1].ly - ab);
    return roh.map(({ k, ly }) => {
      const e = m.je[k], [stufe, wort] = urteil(e.notiz), bandE = a[k], px = bandE ? (links ? bandE.x0 : bandE.x1) : ziel[k].x, py = (bandE || ziel[k]).y, kante = links ? 168 : B - 168;
      return html`<g class="gk-mass ${stufe}"><title>${e.name}: ${e.einzel.map(cm).join(T(" und "))}${e.notiz ? `. ${e.notiz}` : ""}</title>
        <path class="gk-linie" d="M${px.toFixed(1)} ${py.toFixed(1)}L${kante + (links ? 22 : -22)} ${ly}H${kante + (links ? 6 : -6)}"/><circle class="gk-punkt" cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="2.6"/>
        <text class="gk-name" x="${kante}" y="${ly - 3}" text-anchor="${links ? "end" : "start"}">${KURZ[k]}</text>
        <text class="gk-wert" x="${kante}" y="${ly + 11}" text-anchor="${links ? "end" : "start"}">${cm(e.wert)}${wort && stufe !== "gut" ? html`<tspan class="gk-urteil"> · ${wort}</tspan>` : ""}</text></g>`;
    });
  };
  const band = (k) => { const e = a[k], rx = (e.x1 - e.x0) / 2, ry = Math.max(2, Math.min(7, rx * 0.2)); return m.je[k] ? html`<g class="gk-band"><path class="hinten" d="M${e.x0.toFixed(1)} ${e.y.toFixed(1)}A${rx.toFixed(1)} ${ry} 0 0 1 ${e.x1.toFixed(1)} ${e.y.toFixed(1)}"/><path d="M${e.x0.toFixed(1)} ${e.y.toFixed(1)}A${rx.toFixed(1)} ${ry} 0 0 0 ${e.x1.toFixed(1)} ${e.y.toFixed(1)}"/></g>` : ""; };
  const strecke = (x0, y0, x1, y1) => html`<path class="gk-strecke" d="M${x0.toFixed(1)} ${y0.toFixed(1)}L${x1.toFixed(1)} ${y1.toFixed(1)}"/><circle class="gk-ende" cx="${x0.toFixed(1)}" cy="${y0.toFixed(1)}" r="2"/><circle class="gk-ende" cx="${x1.toFixed(1)}" cy="${y1.toFixed(1)}" r="2"/>`;
  const taille = m.je.umfang_taille?.wert, waage = d.geraete.find((g) => g.key === "gewicht"), akte = d.messgroessen.find((g) => g.key === "gewicht")?.letzter,
    gew = [waage && { v: waage.letzter_wert, zeit: waage.letzte, art: "Waage" }, akte?.wert && { v: akte.wert, zeit: akte.zeit, art: d.quellen[akte.quelle]?.geprueft === "selbstangabe" ? "eigene Angabe" : "Befund" }].filter(Boolean).sort((x, y) => x.zeit.localeCompare(y.zeit)).at(-1),      // das jüngste Gewicht, egal woher
    gewicht = gew?.v, alle = [...LINKS, ...RECHTS].filter((k) => m.je[k]);
  const nach = m.bild?.nachmessung || {}, dateien = (m.bild?.ordner && d.dateien?.[m.bild.ordner]) || [], bilder = dateien.filter((n) => /\.(jpe?g|png)$/i.test(n)), andere = dateien.filter((n) => !bilder.includes(n));
  const url = (n) => `/modul-datei/gesundheit?name=${encodeURIComponent(n)}`;
  return html`<div class="panelkopf"><h2>Körpermasse</h2><span class="leise-text klein">Stand ${new Date(`${(Object.values(m.je)[0] || m.groesse).zeit.slice(0, 10)}T12:00`).toLocaleDateString(DATUM)}. Die Figur ist aus deinen Massen gezeichnet. Umfänge sind Schätzungen aus Fotos, keine Messungen mit dem Massband.</span></div>
    <div class="gk"><svg class="gk-bild" viewBox="0 0 ${B} 648" role="img" aria-label="Körperumriss mit ${alle.length} Massen, Grösse ${cm(H)}">
      <defs><linearGradient id="gk-haut" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="gf-h1"/><stop offset="1" class="gf-h2"/></linearGradient></defs>
      <ellipse class="gf-boden" cx="${mx}" cy="630" rx="96" ry="8"/>
      <g class="gk-koerper"><ellipse cx="${u.kopf.cx}" cy="${u.kopf.cy.toFixed(1)}" rx="${u.kopf.rx.toFixed(1)}" ry="${u.kopf.ry.toFixed(1)}"/><path d="${u.d}"/><path d="${u.d}" transform="translate(${B} 0) scale(-1 1)"/></g>
      ${Object.keys(a).filter((k) => k.startsWith("umfang_")).map(band)}
      ${m.je.schulterbreite ? strecke(a.schulterbreite.x0, a.schulterbreite.y, a.schulterbreite.x1, a.schulterbreite.y) : ""}${m.je.armlaenge ? strecke(u.schulterPunkt.x, u.schulterPunkt.y, u.hand.x, u.hand.y) : ""}
      ${m.je.rumpflaenge ? strecke(mx + 4, u.Y(u.p.schritt + m.je.rumpflaenge.wert), mx + 4, u.Y(u.p.schritt)) : ""}${m.je.schrittlaenge ? strecke(mx + 4, u.Y(u.p.schritt) + 4, mx + 4, u.Y(0)) : ""}
      <g class="gk-hoehe"><path d="M${mx - 128} ${yKopf.toFixed(1)}V${u.Y(0)}M${mx - 134} ${yKopf.toFixed(1)}h12M${mx - 134} ${u.Y(0)}h12"/><text x="${mx - 128}" y="${(yKopf - 22).toFixed(1)}" text-anchor="middle">Grösse</text><text class="gk-wert" x="${mx - 128}" y="${(yKopf - 8).toFixed(1)}" text-anchor="middle">${cm(H)}</text></g>
      ${spalte(zeilenL, true)}${spalte(zeilenR, false)}</svg>
      <div class="gk-seite"><div class="gk-zahlen">
          <div><span class="klein leise-text">Grösse</span><b class="zahlen">${cm(H)}</b></div>
          ${taille ? html`<div><span class="klein leise-text">Taille zu Grösse</span><b class="zahlen">${dez((taille / H).toFixed(2))}</b><span class="klein leise-text">unter 0,5 gilt als günstig</span></div>` : ""}
          ${gewicht ? html`<div><span class="klein leise-text">BMI</span><b class="zahlen">${dez((gewicht / (H / 100) ** 2).toFixed(1))}</b><span class="klein leise-text">bei ${Number(gewicht.toFixed(1)).toLocaleString(ZAHL)} kg (${gew.art}, ${new Date(`${gew.zeit.slice(0, 10)}T12:00`).toLocaleDateString(DATUM)})</span></div>` : ""}</div>
        ${m.groesse.notiz ? html`<p class="klein">${m.groesse.notiz}</p>` : ""}
        <div class="gs-rahmen gk-tabelle"><table><thead><tr><th>Mass</th><th class="rechts">Wert</th><th class="rechts">Nachmessung</th><th>Beurteilung</th></tr></thead><tbody>${alle.map((k) => { const e = m.je[k], [stufe, wort] = urteil(e.notiz);
          return html`<tr title="${e.notiz}"><td>${e.name}</td><td class="rechts zahlen"><b>${cm(e.wert)}</b>${e.einzel.length > 1 ? html`<div class="klein leise-text">${e.einzel.map((x) => Number(x.toFixed(1)).toLocaleString(ZAHL)).join(" / ")}</div>` : ""}</td><td class="rechts zahlen">${nach[k] ? tr`ca. ${cm(nach[k])}` : "–"}</td><td><span class="gk-marke ${stufe}">${wort || "–"}</span></td></tr>`; })}</tbody></table></div>
        <p class="klein leise-text">Wert: Mittel der Durchgänge vom selben Tag, darunter die Einzelwerte. Nachmessung: eigene Auswertung der Videos, bei Umfängen auf etwa ±5 cm genau. ${m.eintrag ? quelle(m.eintrag.quelle) : ""}</p>
        ${dateien.length ? html`<details class="gs-zu"><summary>Aufnahmen und Dateien (${dateien.length})</summary><p class="klein leise-text">Liegen nur auf diesem Mac neben der Gesundheitsdatenbank, nicht im Drive.</p>
          <div class="gk-aufnahmen">${bilder.map((n) => html`<a href="${url(n)}" target="_blank" rel="noopener noreferrer" title="${n.split("/").pop()}"><img loading="lazy" src="${url(n)}" alt="${n.split("/").pop()}"></a>`)}</div>
          <div class="gk-dateien">${andere.map((n) => html`<a href="${url(n)}" target="_blank" rel="noopener noreferrer">${n.split("/").pop()} ↗</a>`)}</div></details>` : ""}</div></div>`;
}
