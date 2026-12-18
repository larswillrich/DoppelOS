// Graph-Explorer mit Rein- und Rauszoomen. Der ganze Graph liegt im Browser. Sichtbar ist immer eine Stufe: die Landkarte oder
// ein Knoten mit seinen Abhängigkeiten. Klick geht eine Stufe tiefer, Esc, Doppelklick ins Leere, Brotkrume oder Browser-Zurück
// wieder hinaus. Mausrad, +/− und 0 zoomen frei innerhalb der Stufe; die Übersichtskarte unten rechts zeigt, wo man ist.
// Jede Stufe hat eine eigene Adresse (#/graph?e=ID), die Stufen liegen in Z.stufen.
import { api, post, html, zeichne, aktuell, datum, dokLink, dokOeffnen, fristZeile, typSym, melde } from "/app.js";
import { stil, fcoseLaden, kurz, farbe } from "/gstil.js";
import { T, tr } from "/sprache.js";

const norm = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const GROSS = 500;
const MAX_STUFE = 300;          // Mehr bleibt nicht bedienbar; der Rest steht in der Liste rechts, Filter grenzen ein
const LANGSAM = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1;

let D = null;      // Graphdaten: knoten Map, adj Map
const Z = {        // Bleibt beim Seitenwechsel erhalten
  stufen: [], top: 300, typen: null, fam: null, seit: "", ich: false, nurFristen: false, persona: "alle", zeit: "alles", stand: "",
  pfad: null, kante: null, sprung: false, voll: false,
};
let cy = null, stand = null, laeuft = false, wartend = null, basisZoom = 1, durchlauf = 0, hoverAn = null, labelTimer = 0, detailGrenze = -1, letzterPlan = null;
const fokusId = () => (Z.stufen.length ? Z.stufen[Z.stufen.length - 1] : null);

async function laden() {
  const g = await api("graph");
  const knoten = new Map(g.knoten.map((k) => [k.id, { ...k, s: norm(k.n) }]));
  const adj = new Map(g.knoten.map((k) => [k.id, []]));
  for (const e of g.kanten) {
    adj.get(e.s)?.push({ o: e.t, e });
    adj.get(e.t)?.push({ o: e.s, e });
  }
  const nachId = (l) => new Map((l || []).filter((f) => knoten.has(f.id)).map((f) => [f.id, f]));
  const ordnungRoh = g.ordnung;                  // Vergleiche laufen über die deutschen Namen, gezeigt werden die übersetzten
  g.ordnung = ordnungRoh.map(([b, u]) => [T(b, "kat"), u.map((x) => T(x, "kat"))]);
  g.familien = g.familien.map((x) => T(x));
  D = { ...g, ordnungRoh, knoten, adj, fam: nachId(g.familie), weitere: nachId(g.weitere_familie) };
  if (!Z.typen) Z.typen = new Set(g.typen);
  if (!Z.fam) Z.fam = new Set(g.familien.map((_, i) => i));
}

// ---------------------------------------------------------------- Filter
// Wem gehört's? (graph: persona.py) alle | <Personen-ID> | gemeinsam | keine. Du und deine Familie (auch die weitere) bleiben immer sichtbar.
function personaPasst(k) {
  if (Z.persona === "alle" || k.id === D.ich || D.fam.has(k.id) || D.weitere.has(k.id)) return true;
  const p = k.p || [];
  if (Z.persona === "keine") return !p.length;
  if (Z.persona === "gemeinsam") return p.length >= 2;
  return p.includes(Number(Z.persona));
}
// Zeit (zeit.py): «alles» (Früheres eingeklappt), «heute» (nur Laufendes), «stand» (was zum Stichtag Z.stand lief)
const tagAnfang = (x) => (!x ? "" : x.length === 4 ? `${x}-01-01` : x.length === 7 ? `${x}-01` : x.slice(0, 10));
const tagEnde = (x) => (!x ? "" : x.length === 4 ? `${x}-12-31` : x.length === 7 ? `${x}-31` : x.slice(0, 10));
function zeitPasst(k) {
  if (k.id === D.ich || D.fam.has(k.id) || D.weitere.has(k.id) || Z.zeit === "alles") return true;
  if (Z.zeit === "heute") return k.zs !== "e";
  if (!k.zv) return false;
  const bis = k.zb ? tagEnde(k.zb) : k.zs === "e" ? k.l || "" : "9999";
  return tagAnfang(k.zv) <= Z.stand && bis >= Z.stand;
}
const knotenPasst = (k) => Z.typen.has(k.t) && (!Z.seit || k.l >= Z.seit) && (Z.ich || k.id !== D.ich) && (!Z.nurFristen || k.f > 0)
  && personaPasst(k) && zeitPasst(k);
const frueherZeigen = () => Z.zeit === "alles";            // nur dann gibt es eingeklappte «früher»-Knoten

// Kurzangaben aus Zugehörigkeit (persona.py), Zeit (zeit.py) und Firmengruppe (gruppen.py) für Tooltips
const personName = (id) => (id === D.ich ? T("dir") : (D.knoten.get(id)?.n || "").split(" ")[0]);
const jahr = (x) => (x ? String(x).slice(0, 4) : "");
const monat = (x) => (!x ? "" : x.length >= 7 ? `${x.slice(5, 7)}/${x.slice(0, 4)}` : x.slice(0, 4));
function zeitText(k) {
  if (!k?.zs || k.zs === "u") return "";
  const v = jahr(k.zv);
  if (k.zs === "b") return tr`endet ${k.zb ? monat(k.zb) : "bald"}`;
  if (k.zs === "a") return k.zb ? tr`läuft${v ? tr` seit ${v}` : ""} bis ${monat(k.zb)}` : tr`aktuell${v ? tr` seit ${v}` : ""}`;
  return tr`früher${v || k.zb ? ` ${v || "?"}–${jahr(k.zb) || "?"}` : ""}`;
}
function zusatzInfo(id) {
  const k = D.knoten.get(Number(id));
  if (!k || k.id === D.ich) return "";
  const teile = [];
  if (k.p?.length && !D.fam.has(k.id)) teile.push(k.pr ? tr`${k.pr} von ${k.p.map(personName).join(" & ")}` : tr`gehört zu ${k.p.map(personName).join(" & ")}`);
  const z = zeitText(k);
  if (z && !D.fam.has(k.id)) teile.push(z);
  if (k.gr) teile.push(tr`Gruppe ${k.gr}`);
  return teile.length ? ` · ${teile.join(" · ")}` : "";
}
const kantePasst = (e) => e.fam.some((f) => Z.fam.has(f)) && (!Z.seit || e.l >= Z.seit);

function nachbarn(id) {
  return (D.adj.get(id) || [])
    .filter(({ o, e }) => kantePasst(e) && knotenPasst(D.knoten.get(o)))
    .sort((a, b) => b.e.n - a.e.n || D.knoten.get(b.o).d - D.knoten.get(a.o).d);
}

const weitere = (id, ohne) => (D.adj.get(id) || []).reduce((n, { o, e }) => n + (o !== ohne && kantePasst(e) && knotenPasst(D.knoten.get(o)) ? 1 : 0), 0);

// Kürzester Weg. Knoten mit vielen Verbindungen kosten mehr, damit der Weg etwas erklärt, statt nur über Sammelknoten zu laufen.
function wegSuchen(a, b) {
  const dist = new Map([[a, 0]]), von = new Map(), fertig = new Set();
  const offen = [a];
  while (offen.length) {
    let bi = 0;
    for (let i = 1; i < offen.length; i++) if (dist.get(offen[i]) < dist.get(offen[bi])) bi = i;
    const u = offen.splice(bi, 1)[0];
    if (u === b) break;
    if (fertig.has(u)) continue;
    fertig.add(u);
    for (const { o, e } of D.adj.get(u) || []) {
      if (fertig.has(o) || !kantePasst(e)) continue;
      if (o !== b && o === D.ich && !Z.ich) continue;
      const nd = dist.get(u) + 1 + Math.log2(1 + D.knoten.get(o).d);
      if (nd < (dist.get(o) ?? Infinity)) { dist.set(o, nd); von.set(o, { u, e }); offen.push(o); }
    }
  }
  if (!von.has(b)) return null;
  const glieder = [];
  for (let x = b; x !== a; x = von.get(x).u) glieder.unshift({ von: von.get(x).u, nach: x, e: von.get(x).e });
  return glieder;
}

// ---------------------------------------------------------------- Stufen planen
// Eine Regel für alle Kugeln: Die Größe wächst mit der Zahl der Verbindungen (Wurzel, damit 1600 nicht alles erdrückt).
// f und basis passen sie an die Ansicht an, max nur dort, wo sonst Nachbarn übereinanderlägen.
const kugel = (d, f = 5.5, basis = 12, max = Infinity) => Math.min(max, basis + f * Math.sqrt(d || 0));
// Familie zählt nicht nach Dokumenten: Personen unter Familie & Freunde › Familie sind immer zu sehen, auf der Landkarte wie in Stufen
const istFamilie = (k) => k?.t === "Person" && D.ordnungRoh[k.b]?.[0] === "Familie & Freunde" && D.ordnungRoh[k.b][1][k.u] === "Familie";
const kantenId = (e) => `${e.s}-${e.t}`;
const kantenEl = (e, classes = "") => ({ group: "edges", classes: e.z ? `${classes} zusammen` : classes, data: { id: kantenId(e), source: String(e.s), target: String(e.t), lab: T(e.lab), n: e.n, w: Math.min(5, 0.8 + Math.log2(e.n)), a: e.s, b: e.t } });

// Ringe um den Fokus: je Beziehungsart ein Sektor, die wichtigsten Verbindungen innen. Leicht breit, weil Beschriftungen breit sind.
function ringe(items, innen = 0) {      // innen: zusätzlicher Abstand, wenn ein innerer Ring mit wichtigen Nachbarn davor liegt
  const pos = new Map(), labels = [], n = items.length, SX = 1.22;
  if (!n) return { pos, labels };
  if (n <= 16) {
    const r = Math.max(210, n * 30) + innen;
    [...items].sort((a, b) => String(a.g).localeCompare(String(b.g))).forEach((it, i) => {
      const a = -Math.PI / 2 + (i / n) * 2 * Math.PI;
      pos.set(it.key, { x: r * SX * Math.cos(a), y: r * Math.sin(a) });
    });
    return { pos, labels };
  }
  const gruppen = new Map();
  for (const it of items) { if (!gruppen.has(it.g)) gruppen.set(it.g, []); gruppen.get(it.g).push(it); }
  const liste = [...gruppen.entries()].sort((a, b) => b[1].length - a[1].length);
  const LUECKE = 0.07, frei = 2 * Math.PI - LUECKE * liste.length;
  let a = -Math.PI / 2;
  for (const [g, l] of liste) {
    const w = (frei * l.length) / n;
    let i = 0, k = 0, rmax = 190 + innen;
    while (i < l.length) {
      const r = 200 + innen + k * 86, platz = Math.max(1, Math.floor((w * r) / 58)), m = Math.min(platz, l.length - i);
      for (let j = 0; j < m; j++) {
        const w2 = a + (w * (j + 0.5)) / m;
        pos.set(l[i + j].key, { x: r * SX * Math.cos(w2), y: r * Math.sin(w2) });
      }
      i += m; rmax = r; k++;
    }
    const mitte = a + w / 2;
    labels.push({ g, n: l.length, x: (rmax + 56) * SX * Math.cos(mitte), y: (rmax + 56) * Math.sin(mitte) });
    a += w + LUECKE;
  }
  return { pos, labels };
}

// Große Stufen als Baum wie die Landkarte: je Lebensbereich ein Sektor, darin ein Sammelknoten je Unterkategorie
// («Mietverträge · 12»), die Einträge in Reihen dahinter. Unterkategorien mit weniger als STUFE_GRUPPE Einträgen bleiben einzeln.
const STUFE_GRUPPE = 3;
function stufenBaum(aussen, rStart, fid) {
  const SX = 1.22, R_G = rStart + 150, R_L = R_G + 190, ZEILE_S = 64, SLOT_S = 54, LUECKE_S = 0.08;
  const bereiche = new Map();
  for (const x of aussen) {
    const k = D.knoten.get(x.o), b = k.b ?? 0, u = k.u ?? 0;
    if (!bereiche.has(b)) bereiche.set(b, new Map());
    if (!bereiche.get(b).has(u)) bereiche.get(b).set(u, []);
    bereiche.get(b).get(u).push(x);
  }
  // Platzbedarf: Sammelknoten mit Einträgen in höchstens drei Reihen, einzelne Einträge je ein Platz auf dem Ring der Sammelknoten
  const bedarf = (l) => (l.length >= STUFE_GRUPPE ? Math.max(130 / R_G, (Math.ceil(l.length / 3) * SLOT_S) / R_L) : (l.length * 75) / R_G);
  let summe = 0;
  for (const m of bereiche.values()) for (const l of m.values()) summe += bedarf(l);
  const frei = 2 * Math.PI - LUECKE_S * bereiche.size, dehnen = frei / Math.max(summe, 1e-6), weiter = Math.max(1, summe / frei);
  const rG = R_G * weiter, rL = R_L * weiter;
  const pol = (r, w) => ({ x: r * SX * Math.cos(w), y: r * Math.sin(w) });
  const seite = (w) => (Math.cos(w) > 0.3 ? "rechts" : Math.cos(w) < -0.3 ? "links" : Math.sin(w) < 0 ? "oben" : "unten");
  const pos = new Map(), labels = [], gruppenEls = [], gruppeVonO = new Map();
  let a = -Math.PI / 2 + LUECKE_S / 2;
  for (const b of [...bereiche.keys()].sort((x, y) => x - y)) {
    const start = a, farbe = bereichFarbe(b), [bName, uNamen] = D.ordnung[b] || ["Sonstiges", ["Sonstiges"]];
    let n = 0;
    for (const u of [...bereiche.get(b).keys()].sort((x, y) => x - y)) {
      const l = bereiche.get(b).get(u), w = bedarf(l) * dehnen;
      n += l.length;
      if (l.length >= STUFE_GRUPPE) {
        const gid = `sg-${b}-${u}`, mitte = a + w / 2;
        let frueher = frueherZeigen() ? l.filter((x) => D.knoten.get(x.o).zs === "e" && !istFamilie(D.knoten.get(x.o))) : [];
        if (frueher.length < 2) frueher = [];
        const jetzt = l.filter((x) => !frueher.includes(x));
        pos.set(gid, pol(rG, mitte));
        gruppenEls.push({ group: "nodes", classes: `unter stufengruppe ${seite(mitte)}`, grabbable: false, data: { id: gid, label: `${uNamen[u] ?? "Sonstiges"} · ${l.length}`,
          g: Math.min(60, 18 + Math.sqrt(l.length) * 4), farbe, gb: b, gu: u, tipp: tr`${bName} › ${uNamen[u] ?? "Sonstiges"}: ${l.length} Einträge. Klick oder Hineinzoomen zeigt sie.` } });
        gruppenEls.push({ group: "edges", classes: "ast", data: { id: `sa-${gid}`, source: String(fid), target: gid, farbe, w: Math.min(5, 1.5 + Math.sqrt(l.length) * 0.5) } });
        let i = 0, reihe = 0;
        while (i < jetzt.length) {
          const r = rL + reihe * ZEILE_S, platz = Math.max(1, Math.floor((w * r) / SLOT_S)), m = Math.min(platz, jetzt.length - i);
          for (let j = 0; j < m; j++) { pos.set(String(jetzt[i + j].o), pol(r, a + (w * (j + 0.5)) / m)); gruppeVonO.set(jetzt[i + j].o, { gid, rl: i + j, b, u, farbe }); }
          i += m; reihe++;
        }
        if (frueher.length) {                     // Früheres eingeklappt hinter «früher · N»
          const frId = `sf-${gid}`, rF = rL + reihe * ZEILE_S + 20;
          pos.set(frId, pol(rG + 0.45 * (rL - rG), mitte));             // direkt hinter dem Sammelknoten, die Einträge außen
          gruppenEls.push({ group: "nodes", classes: "frueher", grabbable: false, data: { id: frId, label: tr`früher · ${frueher.length}`, g: 24, gb: b, gu: u,
            tipp: tr`Früher (${frueher.length}): ${frueher.slice(0, 8).map((x) => D.knoten.get(x.o).n).join(", ")}${frueher.length > 8 ? " …" : ""}. Klick klappt auf.` } });
          gruppenEls.push({ group: "edges", classes: "zweig", data: { id: `sa-${frId}`, source: gid, target: frId, farbe } });
          let j0 = 0, rr = 1;
          while (j0 < frueher.length) {
            const r = rF + rr * ZEILE_S, platz = Math.max(1, Math.floor((w * r) / SLOT_S)), m = Math.min(platz, frueher.length - j0);
            for (let j = 0; j < m; j++) { pos.set(String(frueher[j0 + j].o), pol(r, a + (w * (j + 0.5)) / m)); gruppeVonO.set(frueher[j0 + j].o, { gid: frId, frueh: true, b, u, farbe }); }
            j0 += m; rr++;
          }
        }
      } else {
        l.forEach((x, j) => pos.set(String(x.o), pol(rG, a + (w * (j + 0.5)) / l.length)));
      }
      a += w;
    }
    const mitte = (start + a) / 2;
    labels.push({ g: bName, n, x: (rG + 100) * SX * Math.cos(mitte), y: (rG + 100) * Math.sin(mitte) });
    a += LUECKE_S;
  }
  return { pos, labels, gruppenEls, gruppeVonO };
}

function planStufe(id, dokumente) {
  const vorfahren = new Set(Z.stufen), k = D.knoten.get(id), istIch = id === D.ich;
  // Du stehst nicht im Ring, sondern groß über dem geöffneten Eintrag, sobald ihr verbunden seid
  const ichE = !istIch ? (D.adj.get(id) || []).find((x) => x.o === D.ich) : null;
  // Deine engste Familie (Ehe, Eltern, Geschwister, Kinder; graph.familie) kommt immer mit dir: in deiner Stufe und in jeder,
  // in der du vorkommst, auch wenn sie mit dem geöffneten Eintrag selbst nicht verbunden ist
  const kernListe = istIch || ichE ? [...D.fam.keys()].filter((f) => f !== id) : [];
  const kern = new Set(kernListe);
  const alle = nachbarn(id).filter((x) => x.o !== D.ich);
  const vorher = Z.stufen[Z.stufen.length - 2];
  if (vorher != null && vorher !== D.ich && !alle.some((x) => x.o === vorher)) {   // Der Weg zurück bleibt sichtbar, auch wenn ein Filter ihn ausschlösse
    const v = D.adj.get(id).find((x) => x.o === vorher);
    if (v) alle.unshift(v);
  }
  for (const f of kernListe) {        // Familie, die ein Filter ausschlösse, bleibt trotzdem
    const v = !alle.some((x) => x.o === f) && (D.adj.get(id) || []).find((x) => x.o === f);
    if (v) alle.unshift(v);
  }
  const immer = (o) => kern.has(o) || istFamilie(D.knoten.get(o));
  const fam = alle.filter((x) => immer(x.o));
  const zeig = [...fam, ...alle.filter((x) => !immer(x.o)).slice(0, Math.max(0, MAX_STUFE - fam.length))];
  const sichtbar = new Set(zeig.map((x) => x.o));
  const zusatz = kernListe.filter((f) => !sichtbar.has(f));       // Familie ohne eigene Verbindung zum Eintrag: kommt über dich
  // Knotenpunkte: Nachbarn, die selbst mit vielen anderen Nachbarn verbunden sind. Gewicht: wie viele der übrigen Nachbarn sie
  // verbinden, plus wie wichtig sie insgesamt sind; ihre Querverbindungen erscheinen, sobald die Maus über ihnen liegt
  const innenGrad = new Map(zeig.map(({ o }) => [o, (D.adj.get(o) || []).reduce((n, { o: b, e }) => n + (b !== id && sichtbar.has(b) && kantePasst(e) ? 1 : 0), 0)]));
  const gewicht = (x) => innenGrad.get(x.o) + 1.5 * Math.sqrt(D.knoten.get(x.o).d);
  const famInnen = [...zeig.filter((x) => kern.has(x.o)).map((x) => x.o), ...zusatz].sort((a, b) => kernListe.indexOf(a) - kernListe.indexOf(b));
  const platz = Math.max(istIch ? 4 : 2, 10 - (ichE ? 1 : 0) - famInnen.length);
  const knotenpunkte = zeig.length < 8 ? [] : zeig.filter((x) => !kern.has(x.o) && innenGrad.get(x.o) >= 3).sort((a, b) => gewicht(b) - gewicht(a)).slice(0, Math.min(ichE ? 5 : 6, platz));
  const kp = new Set([...knotenpunkte.map((x) => x.o), ...famInnen]);
  // Innerer Ring: du oben, deine Familie links und rechts neben dir, die übrigen Knotenpunkte darunter
  const ring = [...(ichE ? [D.ich] : []), ...famInnen, ...knotenpunkte.map((x) => x.o)], nRing = ring.length;
  const rInnen = nRing <= 1 ? 175 : Math.max(205, nRing * 36);
  const plaetze = [0];
  for (let i = 1; plaetze.length < nRing; i++) { plaetze.push(i); if (plaetze.length < nRing) plaetze.push(nRing - i); }
  const items = [...zeig.filter((x) => !kp.has(x.o)).map((x) => ({ key: String(x.o), g: D.ordnung[D.knoten.get(x.o).b]?.[0] ?? "Sonstiges" })), ...dokumente.map((_, i) => ({ key: `dok-${i}`, g: T("Dokumente") }))];
  // Viele Nachbarn: als Baum mit Sammelknoten je Unterkategorie, sonst wie bisher in Sektoren
  const aussen = zeig.filter((x) => !kp.has(x.o)), baumStufe = aussen.length >= 12 && !dokumente.length;
  const { pos, labels, gruppenEls = [], gruppeVonO = new Map() } = baumStufe ? stufenBaum(aussen, nRing ? rInnen : 110, id) : ringe(items, nRing ? rInnen + 115 - 200 : 0);
  pos.set(String(id), { x: 0, y: 0 });
  ring.forEach((o, i) => { const w = -Math.PI / 2 + (plaetze[i] / Math.max(1, nRing)) * 2 * Math.PI; pos.set(String(o), { x: rInnen * 1.22 * Math.cos(w), y: rInnen * Math.sin(w) }); });

  const els = [], kantenIds = new Set();
  const kante = (el) => { if (!kantenIds.has(el.data.id)) { kantenIds.add(el.data.id); els.push(el); } };
  const rolle = (o) => T(D.fam.get(o)?.rolle);
  // Geht es um dich oder deine Familie, ist sie kräftig gezeichnet; bei allem anderen (z.B. einer Versicherung) dezent
  const familieImFokus = istIch || D.fam.has(id);
  const familienKante = (e, o, extra = "") => { const el = kantenEl(e, `familienkante ${extra} ${familieImFokus ? "" : "dezent"}`.trim()); el.data.lab = rolle(o) || T(e.lab); return el; };
  els.push({ group: "nodes", classes: `fokus${k.u ? " ueber" : ""}${D.fam.has(id) ? " kern" : ""}`, data: { id: String(id), label: kurz(k.n, 42), t: k.t, g: kugel(k.d, 4, 30, 130),
    tipp: tr`${k.n}${D.fam.has(id) ? ` · ${rolle(id)}` : ""} · ${k.d} Verbindungen` } });
  const nah = items.length <= 14 ? "nah" : "";
  const mehrVon = new Map(zeig.map((x) => [x.o, weitere(x.o, id)]));
  // Reihenfolge für die Beschriftung: der Weg zurück, Familie, dann was am meisten dahinter hat. Auswahl in labelsNachZoom.
  const rang = new Map([...zeig].sort((a, b) => Number(vorfahren.has(b.o)) - Number(vorfahren.has(a.o)) || Number(immer(b.o)) - Number(immer(a.o)) || mehrVon.get(b.o) * b.e.n - mehrVon.get(a.o) * a.e.n || b.e.n - a.e.n).map((x, i) => [x.o, i]));
  els.push(...gruppenEls);
  for (const { o, e } of zeig) {
    const n = D.knoten.get(o), mehr = mehrVon.get(o);
    const hub = kp.has(o), ig = innenGrad.get(o), gr = gruppeVonO.get(o);
    const klassen = [n.u ? "ueber" : "", vorfahren.has(o) ? "eltern" : "", hub ? "hub" : "", kern.has(o) ? "kern" : "", gr && istFamilie(n) ? "immer" : "",
      gr?.frueh && !vorfahren.has(o) ? "frueh zu" : ""].filter(Boolean).join(" ");
    els.push({ group: "nodes", classes: klassen, data: { id: String(o), r: hub ? -1 : rang.get(o), label: mehr ? `${kurz(n.n, 28)}  +${mehr}` : kurz(n.n, 32), t: n.t,
      g: hub ? kugel(n.d, 4, 22, 110) : kugel(n.d, 3, 10, 56), ...(gr ? { gb: gr.b, gu: gr.u, ...(gr.frueh ? { fr: gr.gid } : { rl: gr.rl }) } : {}),
      tipp: `${n.n}${kern.has(o) ? ` · ${rolle(o)}` : ""}${gr ? ` · ${T(e.lab)}` : ""}${ig ? tr` · mit ${ig} der übrigen Nachbarn verbunden (Maus darüber zeigt sie)` : ""}${mehr ? tr` · noch ${mehr} weitere Verbindungen` : T(" · Endpunkt")}` } });
    if (gr && !vorfahren.has(o)) {           // Im Baum hängt der Eintrag an seinem Sammelknoten; die eigentliche Beziehung zeigt der Hover
      els.push({ group: "edges", classes: "zweig", data: { id: `sz-${o}`, source: gr.gid, target: String(o), farbe: gr.farbe } });
      kante(kantenEl(e, "verdeckt"));
    } else kante(istIch && kern.has(o) ? familienKante(e, o, "hubkante") : kantenEl(e, hub ? "hubkante" : nah));
  }
  if (ichE) {
    const ich = D.knoten.get(D.ich), iid = String(D.ich);
    els.push({ group: "nodes", classes: `ich${vorfahren.has(D.ich) ? " eltern" : ""}`, data: { id: iid, label: kurz(ich.n, 40), t: ich.t, g: kugel(ich.d, 4, 22, 120),
      tipp: tr`Du und ${k.n}${rolle(id) ? ` (${rolle(id)})` : ""}: ${ichE.e.lab}, ${ichE.e.n} ${T(ichE.e.n === 1 ? "Beleg" : "Belege", "anzahl")}. Maus darüber zeigt, mit welchen Nachbarn du ebenfalls verbunden bist; Klick öffnet deine Stufe.` } });
    kante(D.fam.has(id) ? familienKante(ichE.e, id, "ichstufe") : kantenEl(ichE.e, "ichstufe"));
    for (const f of zusatz) {       // Familie, die nur über dich hierher gehört
      const n = D.knoten.get(f);
      els.push({ group: "nodes", classes: "hub kern", data: { id: String(f), r: -1, label: kurz(n.n, 32), t: n.t, g: kugel(n.d, 4, 22, 110),
        tipp: tr`${n.n} · ${rolle(f)} · gehört über dich hierher, mit ${k.n} selbst nicht verbunden` } });
    }
    for (const f of famInnen) {     // Deine Linie zu jedem aus deiner Familie, beschriftet mit der Rolle
      const v = (D.adj.get(D.ich) || []).find((x) => x.o === f);
      if (v) kante(familienKante(v.e, f));
    }
  }
  // Verwandtschaft innerhalb deiner Familie (z.B. Geschwister ↔ Mutter): ohne Beschriftung; außerhalb der Familie erst beim Hover
  const familieDa = [...famInnen, ...(D.fam.has(id) ? [id] : [])];
  for (const a of familieDa) for (const { o: b, e } of D.adj.get(a) || []) {
    if (e.s === a && b !== D.ich && familieDa.includes(b) && ["kind von", "geschwister von", "verheiratet mit", "verlobt mit"].includes(e.lab)) kante(kantenEl(e, familieImFokus ? "familienkante innen" : "familienkante innen verdeckt"));
  }
  // Querverbindungen zwischen den Nachbarn: verdeckt, bis die Maus über einem der beiden liegt
  let quer = 0;
  for (const o of sichtbar) for (const { o: b, e } of D.adj.get(o)) {
    if (quer < 5000 && e.s === o && b !== id && sichtbar.has(b) && kantePasst(e)) { kante(kantenEl(e, "quer verdeckt")); quer++; }
  }
  if (ichE) for (const { o, e } of D.adj.get(D.ich) || []) if (sichtbar.has(o) && kantePasst(e)) kante(kantenEl(e, "quer verdeckt"));
  dokumente.forEach((d, i) => {
    els.push({ group: "nodes", classes: "dok", data: { id: `dok-${i}`, r: zeig.length + i, label: kurz(d.pfad.split("/").pop(), 30), g: 15, pfad: d.pfad, tipp: tr`Dokument öffnen: ${d.pfad.split("/").pop()}` } });
    els.push({ group: "edges", classes: "dokkante", data: { id: `dk-${i}`, source: String(id), target: `dok-${i}`, w: 1, lab: "" } });
  });
  labels.forEach((l, i) => {
    pos.set(`fam-${i}`, { x: l.x, y: l.y });
    els.push({ group: "nodes", classes: "famlabel", data: { id: `fam-${i}`, label: `${l.g} (${l.n})`, g: 1 } });
  });
  return { els, pos, gezeigt: zeig.length, gesamt: alle.length + (ichE ? 1 : 0), dokumente: dokumente.length };
}

// ---------------------------------------------------------------- Landkarte als Hierarchie
// Du in der Mitte, auf dem inneren Ring die Lebensbereiche, auf dem mittleren ihre Unterkategorien, außen die Einträge in Reihen.
// Feste Anordnung statt Kräftemodell: Jeder Bereich bekommt einen Kreisausschnitt, so viel Platz, wie Name und Einträge brauchen.
const BEREICH_FARBEN = ["#f06595", "#4dabf7", "#7950f2", "#12b886", "#fab005", "#15aabf", "#fa5252", "#fd7e14",
  "#82c91e", "#3b5bdb", "#be4bdb", "#b07d48", "#868e96", "#c2255c", "#adb5bd"];
const bereichFarbe = (b) => BEREICH_FARBEN[b % BEREICH_FARBEN.length];
const GROSSE_EINTRAEGE = 15;      // So viele der am stärksten vernetzten Einträge sind auf der Landkarte immer da, groß
const R_BEREICH = 680, R_UNTER = 1150, R_BLATT = 1550, ZEILE = 78, SLOT = 68, LUECKE = 0.06;

function planKarte() {
  const alle = [...D.knoten.values()].filter((k) => k.id !== D.ich && knotenPasst(k));
  if (!alle.length) return { els: [], pos: new Map(), fitPos: new Map(), karte: true };
  // Deine engste Familie (graph.familie) steht nicht im Baum, sondern auf einem eigenen Kreis direkt um dich
  const kern = [...D.fam.keys()].filter((f) => f !== D.ich);
  const kernSet = new Set(kern);
  // Weitere Familie (graph.erweiterte_familie) auf einem zweiten Kreis, jeweils außen an ihrem Familienmitglied statt im Baum
  const zweit = [...D.weitere.values()].filter((f) => kernSet.has(f.ueber));
  const zweitSet = new Set(zweit.map((f) => f.id));
  const rangListe = alle.filter((k) => !kernSet.has(k.id) && !zweitSet.has(k.id)).sort((a, b) => b.d - a.d || b.m - a.m), rang = new Map(rangListe.map((k, i) => [k.id, i]));
  const gezeigt = new Set([...rangListe.slice(0, Z.top), ...rangListe.filter(istFamilie)].map((k) => k.id));
  // Firmengruppen (gruppen.py): Gesellschaften eines Konzerns erscheinen als ein Eintrag, vertreten durch die am stärksten vernetzte
  const gruppeVon = new Map(), mitglieder = new Map();
  for (const k of rangListe) if (k.gr) { if (!mitglieder.has(k.gr)) mitglieder.set(k.gr, []); mitglieder.get(k.gr).push(k); }
  for (const [name, l] of mitglieder) {
    if (l.length < 2 || !l.some((k) => gezeigt.has(k.id))) continue;
    const vertreter = l[0];                                   // rangListe ist nach Verbindungen sortiert
    l.forEach((k) => gezeigt.delete(k.id));
    gezeigt.add(vertreter.id);
    gruppeVon.set(vertreter.id, { name, n: l.length, d: l.reduce((s, k) => s + k.d, 0), namen: l.map((k) => k.n) });
  }
  const blatt = (k, gross) => {                                // Beschriftung, Größe und Tooltip eines Eintrags auf der Landkarte
    const gr = gruppeVon.get(k.id);
    if (gr) return { label: kurz(`${gr.name} (${gr.n})`, 34), g: gross ? kugel(gr.d) : kugel(gr.d, 5.5, 12, SLOT - 4), gruppe: gr.name,
      tipp: tr`${gr.name}: ${gr.n} Gesellschaften – ${gr.namen.slice(0, 6).join(", ")}${gr.n > 6 ? " …" : ""}${zusatzInfo(k.id)}. Klick öffnet die größte.` };
    return { label: kurz(k.n), g: gross ? kugel(k.d) : kugel(k.d, 5.5, 12, SLOT - 4), tipp: gross ? tr`${k.n} · ${k.d} Verbindungen` : k.n };
  };
  const baum = new Map();                    // Bereich → Unterkategorie → { gesamt, blaetter }
  for (const k of alle) {                    // gezählt wird alles, auch deine Familie
    if (!baum.has(k.b)) baum.set(k.b, new Map());
    const b = baum.get(k.b);
    if (!b.has(k.u)) b.set(k.u, { gesamt: 0, blaetter: [] });
    b.get(k.u).gesamt++;
  }
  for (const k of rangListe) if (gezeigt.has(k.id)) baum.get(k.b).get(k.u).blaetter.push(k);
  const bereiche = [...baum.keys()].sort((a, b) => a - b);
  for (const b of bereiche) baum.set(b, new Map([...baum.get(b).entries()].sort((x, y) => x[0] - y[0])));
  // Winkelbedarf je Unterkategorie: ihr Name auf dem mittleren Ring und ihre Einträge in höchstens drei Reihen
  const bedarf = (u) => Math.max(175 / R_UNTER, (Math.ceil(u.blaetter.length / 3) * SLOT) / R_BLATT);
  let summe = 0;
  for (const b of bereiche) for (const u of baum.get(b).values()) summe += bedarf(u);
  const frei = 2 * Math.PI - LUECKE * bereiche.length, dehnen = frei / summe, weiter = Math.max(1, summe / frei);
  const rB = R_BEREICH * weiter, rU = R_UNTER * weiter, rL = R_BLATT * weiter;
  const pol = (r, w) => ({ x: r * Math.cos(w), y: r * Math.sin(w) });
  const seite = (w) => (Math.cos(w) > 0.3 ? "rechts" : Math.cos(w) < -0.3 ? "links" : Math.sin(w) < 0 ? "oben" : "unten");    // Beschriftung zeigt nach außen

  const els = [], pos = new Map(), fitPos = new Map(), grossEl = new Map();
  const ich = D.knoten.get(D.ich);
  if (ich) {
    els.push({ group: "nodes", classes: "ich", grabbable: false, data: { id: String(ich.id), label: kurz(ich.n, 40), t: ich.t, g: kugel(ich.d),
      tipp: tr`${ich.n}, das bist du. Klick öffnet alle deine Verbindungen, nach Lebensbereichen sortiert.` } });
    pos.set(String(ich.id), { x: 0, y: 0 }); fitPos.set(String(ich.id), { x: 0, y: 0 });
  }
  const kernPlatz = kern.length;            // wird unten auf den Kreis gesetzt, sobald der Radius der Bereiche feststeht
  let a = -Math.PI / 2 + LUECKE / 2;
  const bKnoten = [];
  for (const b of bereiche) {
    const [bName, uNamen] = D.ordnung[b], farbe = bereichFarbe(b), start = a, grosseB = [];
    let gesamtB = 0;
    for (const [u, info] of baum.get(b)) {
      const w = bedarf(info) * dehnen, uId = `u${b}-${u}`;
      gesamtB += info.gesamt;
      pos.set(uId, pol(rU, a + w / 2)); fitPos.set(uId, pos.get(uId));
      els.push({ group: "nodes", classes: `unter ${seite(a + w / 2)}`, grabbable: false, data: { id: uId, label: `${uNamen[u]} · ${info.gesamt}`, g: Math.min(70, 18 + Math.sqrt(info.gesamt) * 2.6),
        farbe, gb: b, gu: u, tipp: tr`${bName} › ${uNamen[u]}: ${info.gesamt} Einträge${info.blaetter.length < info.gesamt ? tr`, die ${info.blaetter.length} wichtigsten auf der Karte` : ""}. Klick zoomt hinein.` } });
      els.push({ group: "edges", classes: "ast", data: { id: `a-${uId}`, source: `b${b}`, target: uId, farbe, w: 2.5 } });
      // Die am stärksten vernetzten Einträge stehen groß zwischen Bereich und Unterkategorien, der Rest in Reihen außen
      let reihen = info.blaetter.filter((k) => rang.get(k.id) >= GROSSE_EINTRAEGE);
      info.blaetter.filter((k) => rang.get(k.id) < GROSSE_EINTRAEGE).forEach((k) => grosseB.push(k));
      // Früheres (zeit.py) hängt eingeklappt an einem eigenen Knoten «früher · N», Klick klappt es auf
      let frueher = frueherZeigen() ? reihen.filter((k) => k.zs === "e" && !istFamilie(k)) : [];
      if (frueher.length < 2) frueher = [];
      reihen = reihen.filter((k) => !frueher.includes(k));
      info.blaetter = [...info.blaetter.filter((k) => rang.get(k.id) < GROSSE_EINTRAEGE), ...reihen];
      let i = info.blaetter.length - reihen.length, reihe = 0;
      while (i < info.blaetter.length) {
        const r = rL + reihe * ZEILE, platz = Math.max(1, Math.floor((w * r) / SLOT)), m = Math.min(platz, info.blaetter.length - i);
        for (let j = 0; j < m; j++) {
          const k = info.blaetter[i + j], id = String(k.id);
          pos.set(id, pol(r, a + (w * (j + 0.5)) / m));
          els.push({ group: "nodes", classes: [k.u ? "ueber" : "", istFamilie(k) ? "immer" : "", gruppeVon.has(k.id) ? "konzern" : ""].filter(Boolean).join(" "),
            data: { id, t: k.t, ...blatt(k, false), r: rang.get(k.id), rl: i + j, gb: b, gu: u } });
          els.push({ group: "edges", classes: "zweig", data: { id: `z-${id}`, source: uId, target: id, farbe } });
        }
        i += m; reihe++;
      }
      if (frueher.length) {
        const frId = `fr-${uId}`, rF = rL + reihe * ZEILE + 20;
        pos.set(frId, pol(rU + 0.5 * (rL - rU), a + w / 2));           // direkt hinter der Unterkategorie, die Einträge außen
        els.push({ group: "nodes", classes: "frueher", grabbable: false, data: { id: frId, label: tr`früher · ${frueher.length}`, g: 24, gb: b, gu: u,
          tipp: tr`Früher (${frueher.length}): ${frueher.slice(0, 8).map((k) => k.n).join(", ")}${frueher.length > 8 ? " …" : ""}. Klick klappt auf.` } });
        els.push({ group: "edges", classes: "zweig", data: { id: `z-${frId}`, source: uId, target: frId, farbe } });
        let j0 = 0, rr = 1;
        while (j0 < frueher.length) {
          const r = rF + rr * ZEILE, platz = Math.max(1, Math.floor((w * r) / SLOT)), m = Math.min(platz, frueher.length - j0);
          for (let j = 0; j < m; j++) {
            const k = frueher[j0 + j], id = String(k.id);
            pos.set(id, pol(r, a + (w * (j + 0.5)) / m));
            els.push({ group: "nodes", classes: "frueh zu ehemalig", data: { id, t: k.t, ...blatt(k, false), r: rang.get(k.id), fr: frId, gb: b, gu: u } });
            els.push({ group: "edges", classes: "zweig", data: { id: `z-${id}`, source: frId, target: id, farbe } });
          }
          j0 += m; rr++;
        }
      }
      for (const k of info.blaetter.slice(0, info.blaetter.length - reihen.length)) {     // Große Einträge: Platz kommt unten
        const id = String(k.id), rl = info.blaetter.indexOf(k);
        grossEl.set(id, els.length);
        els.push({ group: "nodes", classes: `gross${k.u ? " ueber" : ""}${gruppeVon.has(k.id) ? " konzern" : ""}`, data: { id, t: k.t, ...blatt(k, true), r: rang.get(k.id), rl, gb: b, gu: u } });
        els.push({ group: "edges", classes: "zweig", data: { id: `z-${id}`, source: uId, target: id, farbe } });
      }
      a += w;
    }
    if (grosseB.length) {
      const rG = (rB + rU) / 2, mitte = (start + a) / 2, schritt = Math.max((a - start) / grosseB.length, 480 / rG);
      grosseB.forEach((k, i) => {
        const p2 = pol(rG, mitte + (i - (grosseB.length - 1) / 2) * schritt);
        pos.set(String(k.id), p2); fitPos.set(String(k.id), p2);
        if (i % 2) els[grossEl.get(String(k.id))].classes += " oben";     // Namen abwechselnd darunter und darüber
      });
    }
    const bId = `b${b}`;
    bKnoten.push({ bId, winkel: (start + a) / 2 });
    els.push({ group: "nodes", classes: "bereich", grabbable: false, data: { id: bId, label: `${bName} · ${gesamtB}`, g: Math.min(160, 40 + Math.sqrt(gesamtB) * 3.8),
      farbe, gb: b, tipp: tr`${bName}: ${gesamtB} Einträge in ${baum.get(b).size} Unterkategorien. Klick zoomt hinein.` } });
    if (ich) els.push({ group: "edges", classes: "ast", data: { id: `a-${bId}`, source: String(ich.id), target: bId, farbe, w: 5 } });
    a += LUECKE;
  }
  // Bereiche mit wenig Inhalt lägen sonst dicht an dicht: Mindestabstand auf dem inneren Ring, dann wieder um ihre Mitte zentrieren
  const abstand = Math.min(240 / rB, (2 * Math.PI) / Math.max(1, bKnoten.length));
  const soll = bKnoten.map((x) => x.winkel), ist = [...soll];
  for (let i = 1; i < ist.length; i++) ist[i] = Math.max(ist[i], ist[i - 1] + abstand);
  for (let runde = 0; runde < 3; runde++) {
    const versatz = ist.reduce((s, w, i) => s + (w - soll[i]), 0) / Math.max(1, ist.length);
    for (let i = 0; i < ist.length; i++) ist[i] -= versatz;
    for (let i = ist.length - 2; i >= 0; i--) ist[i] = Math.min(ist[i], ist[i + 1] - abstand);
    for (let i = 1; i < ist.length; i++) ist[i] = Math.max(ist[i], ist[i - 1] + abstand);
  }
  const bEls = new Map(els.filter((x) => x.classes === "bereich").map((x) => [x.data.id, x]));
  bKnoten.forEach((x, i) => { pos.set(x.bId, pol(rB, ist[i])); fitPos.set(x.bId, pos.get(x.bId)); bEls.get(x.bId).classes += Math.cos(ist[i]) >= 0 ? " rechts" : " links"; });   // Bereiche: Name immer seitlich, oben und unten stoßen sonst zwei aneinander
  // Deine Familie: gleichmäßig auf einem Kreis zwischen dir und den Bereichen, Ehe oben, die Rolle an der Linie zu dir
  if (ich && kernPlatz) {
    const rF = rB * 0.5, rW = rB * 0.78, schritt = Math.min(0.17, 95 / rW);
    kern.forEach((f, i) => {
      const k = D.knoten.get(f), w = -Math.PI / 2 + (i / kernPlatz) * 2 * Math.PI, id = String(f), rolle = T(D.fam.get(f).rolle);
      const dazu = zweit.filter((x) => x.ueber === f);            // weitere Familie dieses Mitglieds: kleiner Fächer weiter außen
      dazu.forEach((x, j) => {
        const n = D.knoten.get(x.id), wx = w + (j - (dazu.length - 1) / 2) * schritt, xid = String(x.id);
        pos.set(xid, pol(rW, wx)); fitPos.set(xid, pos.get(xid));
        els.push({ group: "nodes", classes: `weitere ${seite(wx)}${n.u ? " ueber" : ""}${x.verstorben ? " verstorben" : ""}`, grabbable: false,
          data: { id: xid, r: 3, label: kurz(n.n, 30), t: n.t, g: kugel(n.d, 4, 14, 60), tipp: tr`${n.n} · ${x.rolle} · ${n.d} Verbindungen` } });
        const v = (D.adj.get(f) || []).find((y) => y.o === x.id);
        const el = v ? kantenEl(v.e, "familienkante weiter") : { group: "edges", classes: "familienkante weiter", data: { id: `w${f}-${x.id}`, source: id, target: xid } };
        el.data.lab = T(x.kurz); els.push(el);
      });
      pos.set(id, pol(rF, w)); fitPos.set(id, pos.get(id));
      els.push({ group: "nodes", classes: `kern${k.u ? " ueber" : ""}`, grabbable: false, data: { id, label: kurz(k.n, 34), t: k.t, g: kugel(k.d),
        tipp: tr`${k.n} · ${rolle} · ${k.d} Verbindungen. Klick öffnet die Stufe.` } });
      const v = (D.adj.get(D.ich) || []).find((x) => x.o === f);
      if (v) { const el = kantenEl(v.e, "familienkante"); el.data.lab = rolle; els.push(el); }
    });
    const gesehen = new Set();               // Verwandtschaft untereinander (Eltern verheiratet, Geschwister ↔ Mutter …)
    for (const f of kern) for (const { o, e } of D.adj.get(f) || []) {
      const id = kantenId(e);
      if (kernSet.has(o) && !gesehen.has(id) && ["kind von", "geschwister von", "verheiratet mit", "verlobt mit"].includes(e.lab)) { gesehen.add(id); els.push(kantenEl(e, "familienkante innen")); }
    }
  }
  // Querverbindungen, gebündelt je nach Zoom: Bänder zwischen Bereichen, dann zwischen Unterkategorien, hineingezoomt die einzelnen
  // Beziehungen. Alle laufen im Bogen durch die Mitte, damit sie sich nicht mit den Ästen des Baums verwechseln lassen.
  const bogen = (A, B, zug = 0.72) => {
    const dx = B.x - A.x, dy = B.y - A.y, L2 = dx * dx + dy * dy || 1, L = Math.sqrt(L2);
    const T = { x: ((A.x + B.x) / 2) * (1 - zug), y: ((A.y + B.y) / 2) * (1 - zug) };
    return { cpd: ((T.y - A.y) * dx - (T.x - A.x) * dy) / L, cpw: Math.min(0.95, Math.max(0.05, ((T.x - A.x) * dx + (T.y - A.y) * dy) / L2)) };
  };
  const zaehlB = new Map(), zaehlU = new Map();
  for (const e of D.kanten) {
    if (e.s === D.ich || e.t === D.ich || !kantePasst(e)) continue;
    const ks = D.knoten.get(e.s), kt = D.knoten.get(e.t);
    if (!ks || !kt || !knotenPasst(ks) || !knotenPasst(kt)) continue;
    if (ks.b !== kt.b) { const k = ks.b < kt.b ? `${ks.b}|${kt.b}` : `${kt.b}|${ks.b}`; zaehlB.set(k, (zaehlB.get(k) || 0) + 1); }
    const us = `u${ks.b}-${ks.u}`, ut = `u${kt.b}-${kt.u}`;
    if (us !== ut) { const k = us < ut ? `${us}|${ut}` : `${ut}|${us}`; zaehlU.set(k, (zaehlU.get(k) || 0) + 1); }
  }
  const baender = (zaehl, art, anzahl, breit) => {
    const liste = [...zaehl.entries()].filter(([, n]) => n >= 3).sort((x, y) => y[1] - x[1]).slice(0, anzahl);
    const max = liste[0]?.[1] || 1;
    for (const [k, n] of liste) {
      const [x, y] = k.split("|"), idX = art === "b" ? `b${x}` : x, idY = art === "b" ? `b${y}` : y;
      if (!pos.has(idX) || !pos.has(idY)) continue;
      const name = (id) => (art === "b" ? D.ordnung[Number(id.slice(1))][0] : (() => { const [bb, uu] = id.slice(1).split("-").map(Number); return D.ordnung[bb][1][uu]; })());
      els.push({ group: "edges", classes: `band band-${art}`, data: { id: `band-${k}`, source: idX, target: idY, n, band: k, art,
        w: 1.2 + breit * Math.sqrt(n / max), ...bogen(pos.get(idX), pos.get(idY)),
        tipp: tr`${name(idX)} ↔ ${name(idY)}: ${n} Beziehungen. Klick zeigt sie.` } });
    }
  };
  baender(zaehlB, "b", 30, 10);
  baender(zaehlU, "u", 70, 6);
  const mitQuer = new Set([...gezeigt, ...kern, ...zweitSet]);
  const familieKanten = new Set(els.filter((x) => x.group === "edges" && String(x.classes).includes("familienkante")).map((x) => x.data.id));
  for (const id of mitQuer) for (const { o, e } of D.adj.get(id) || []) {
    if (e.s === id && mitQuer.has(o) && kantePasst(e) && !familieKanten.has(kantenId(e)) && pos.has(String(e.s)) && pos.has(String(e.t))) {
      const el = kantenEl(e, "quer2");
      Object.assign(el.data, bogen(pos.get(String(e.s)), pos.get(String(e.t)), 0.45));
      els.push(el);
    }
  }
  return { els, pos, fitPos, karte: true };
}

// «früher · N» auf- und zuklappen; aufgeklappt fährt die Kamera auf die früheren Einträge
function frueherKlappen(n) {
  const blaetter = cy.nodes().filter((x) => x.data("fr") === n.id());
  const auf = blaetter.some((x) => x.hasClass("zu"));
  hoverAus();
  cy.batch(() => { blaetter.toggleClass("zu", !auf); n.toggleClass("offen", auf); });
  if (auf) {
    const pos = new Map([[n.id(), n.position()], ...blaetter.map((x) => [x.id(), x.position()])]);
    cy.stop();
    fahren(ansichtFuer(pos, 2.5, 140, 30), 450);
  }
  labelsPlanen(true);
}

// Kamera auf einen Bereich oder eine Unterkategorie samt allem darunter
function gruppeZeigen(n) {
  const b = n.data("gb"), u = n.data("gu"), pos = new Map();
  cy.nodes().forEach((x) => { if (x.data("gb") === b && (u == null || x.data("gu") === u)) pos.set(x.id(), x.position()); });
  if (!pos.size) return;
  hoverAus();                    // Die Kamera fährt los, unter der Maus liegt gleich etwas anderes
  cy.stop();
  fahren(ansichtFuer(pos, 3, 140, 30), 520);
}

function planWeg() {
  const kette = [Z.pfad[0].von, ...Z.pfad.map((x) => x.nach)], pos = new Map(), els = [];
  kette.forEach((id, i) => {
    const k = D.knoten.get(id);
    pos.set(String(id), { x: i * 230, y: i % 2 ? 70 : 0 });
    els.push({ group: "nodes", classes: k.u ? "ueber" : "", data: { id: String(id), r: i, label: kurz(k.n), t: k.t, g: kugel(k.d, 3, 16, 90), tipp: tr`${k.n} · ${k.d} Verbindungen` } });
  });
  Z.pfad.forEach((g) => els.push(kantenEl(g.e, "pfad")));
  return { els, pos, weg: true };
}

// ---------------------------------------------------------------- Übergänge
function ansichtFuer(pos, maxZoom = 1.2, randX = 15, randY = 15) {      // rand: Bildschirmplatz für Beschriftungen
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const p of pos.values()) { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); }
  x0 -= 95; x1 += 95; y0 -= 45; y1 += 55;
  const b = cy.width(), h = cy.height(), oben = 44;
  const zoom = Math.min((b - 2 * randX) / Math.max(1, x1 - x0), (h - oben - 2 * randY) / Math.max(1, y1 - y0), maxZoom);
  return { zoom, pan: { x: b / 2 - ((x0 + x1) / 2) * zoom, y: oben + (h - oben) / 2 - ((y0 + y1) / 2) * zoom } };
}

const fahren = (ziel, dauer) => {
  if (!LANGSAM || !dauer) { cy.viewport(ziel); return Promise.resolve(); }
  return cy.animation({ zoom: ziel.zoom, pan: ziel.pan }, { duration: dauer * LANGSAM, easing: "ease-in-out-cubic" }).play().promise().catch(() => {});
};
const panAuf = (p, zoom) => ({ x: cy.width() / 2 - p.x * zoom, y: cy.height() / 2 - p.y * zoom });
const pause = (ms) => new Promise((r) => setTimeout(r, ms * LANGSAM));

function einblenden(n, ms) {
  if (!LANGSAM) return;
  n.style("opacity", 0);
  n.animate({ style: { opacity: 1 } }, { duration: ms, complete: () => n.removeStyle("opacity") });
}

function setzeGross(gross) {
  const r = cy.renderer();           // Bei sehr vielen Knoten beim Bewegen vereinfachen, sonst alles zeichnen
  r.hideEdgesOnViewport = gross; r.textureOnViewport = gross;
  if (gross !== setzeGross.war) {
    cy.style().selector("node").style("min-zoomed-font-size", gross ? 11 : 6).update();
    setzeGross.war = gross;
  }
}

// art: "rein", "raus" oder null (ohne Kamerafahrt). von: Knoten, von dem die Bewegung ausgeht.
async function uebergang(art, von) {
  if (!cy) return;
  const lauf = ++durchlauf, id = fokusId();
  laeuft = true;
  const fertigMachen = () => { laeuft = false; nachAnsicht(); const w = wartend; wartend = null; if (w !== null) hashGeaendert(w); };
  hoverAus();
  const zurueck = document.getElementById("gzurueck");
  if (zurueck) zurueck.hidden = true;
  let dokumente = [];
  if (id != null && !Z.pfad && !nachbarn(id).some((x) => !Z.stufen.includes(x.o))) {
    const d = await api("entitaet?id=" + id).catch(() => null);      // Endpunkt: Tiefer geht es nur noch in die Dokumente
    if (lauf !== durchlauf || !cy) return;
    dokumente = d?.neueste_dokumente || [];
  }
  const plan = Z.pfad ? planWeg() : id == null ? planKarte() : planStufe(id, dokumente);
  cy.minZoom(0.02);
  const alt = cy.elements();
  const quelle = von != null ? cy.getElementById(String(von)) : cy.collection();
  const ziel = art === "rein" ? cy.getElementById(String(id)) : quelle;
  const anker = ziel.nonempty() ? { ...ziel.position() } : null;
  const zoomAlt = cy.zoom();

  if (art && LANGSAM && alt.length && alt.length < 900) {            // Erst auf den Knoten zufahren bzw. die Umgebung ausblenden
    alt.not(ziel).animate({ style: { opacity: 0 } }, { duration: 170 });
    if (art === "rein" && anker) await fahren({ zoom: Math.min(zoomAlt * 1.6, 2.4), pan: panAuf(anker, Math.min(zoomAlt * 1.6, 2.4)) }, 240);
    else await pause(170);
    if (lauf !== durchlauf || !cy) return;
    cy.stop(true); alt.stop(true);
  }

  cy.batch(() => {
    cy.elements().remove(); cy.add(plan.els);
    cy.nodes().forEach((n) => { const k = D.knoten.get(Number(n.id())); if (k?.zs === "e" && k.id !== D.ich && !D.fam.has(k.id)) n.addClass("ehemalig"); });
  });
  setzeGross(!!plan.karte && plan.els.filter((x) => x.group === "nodes").length > GROSS);
  const pos = plan.pos, rahmen = plan.fitPos || pos;     // Landkarte: eingepasst wird auf Bereiche und Unterkategorien
  const ansicht = !rahmen.size ? { zoom: 1, pan: { x: cy.width() / 2, y: cy.height() / 2 } } : plan.karte ? ansichtFuer(rahmen, 1.2, 150, 30) : ansichtFuer(rahmen);
  const zaehl = cy.nodes().length;
  const knoten = cy.nodes();
  letzterPlan = plan; detailGrenze = -1;
  detailNachZoom(1);                                                  // Schon für das Ziel der Kamerafahrt ausdünnen …
  labelsNachZoom({ zoom: ansicht.zoom, pan: ansicht.pan, pos });      // … und beschriften

  if (art === "rein" && anker && LANGSAM && zaehl < 700) {
    // Neue Knoten wachsen aus dem angeklickten heraus; Positionen bleiben relativ zu ihm, die Kamera fährt mit
    knoten.forEach((n) => {
      const p = pos.get(n.id());
      if (!p) return;
      n.position({ ...anker });
      if (!n.same(cy.getElementById(String(id)))) einblenden(n, 300);
      n.animate({ position: { x: anker.x + p.x, y: anker.y + p.y } }, { duration: 420, easing: "ease-out-cubic" });
    });
    await fahren({ zoom: ansicht.zoom, pan: { x: ansicht.pan.x - anker.x * ansicht.zoom, y: ansicht.pan.y - anker.y * ansicht.zoom } }, 420);
    if (lauf !== durchlauf || !cy) return;
    cy.batch(() => { knoten.stop(true); knoten.forEach((n) => { const p = pos.get(n.id()); if (p) n.position(p); n.removeStyle("opacity"); }); });
    cy.viewport(ansicht);
  } else if (art === "raus" && LANGSAM && zaehl < 2800) {
    // Der Knoten, aus dem wir kommen, bleibt an seinem Platz auf dem Bildschirm; die Kamera fährt zurück
    knoten.forEach((n) => { const p = pos.get(n.id()); if (p) n.position(p); });
    const dort = quelle.length ? pos.get(String(von)) : null;
    const z0 = Math.min(ansicht.zoom * 2.2, 2.4);
    cy.viewport(dort ? { zoom: z0, pan: panAuf(dort, z0) } : { zoom: ansicht.zoom * 0.8, pan: ansicht.pan });
    if (zaehl < 700) knoten.forEach((n) => einblenden(n, 320));
    await fahren(ansicht, 460);
    if (lauf !== durchlauf || !cy) return;
    knoten.removeStyle("opacity");
  } else {
    knoten.forEach((n) => { const p = pos.get(n.id()); if (p) n.position(p); });
    cy.viewport(ansicht);
  }

  basisZoom = ansicht.zoom;
  cy.minZoom(id == null && !Z.pfad ? 0.02 : basisZoom * 0.2);
  hervorheben();
  infoZeigen(plan);
  fertigMachen();
}

function infoZeigen(plan) {
  const el = document.getElementById("ginfo");
  if (!el || !plan || !cy) return;
  const gesamt = cy.nodes("[r]").length, voll = cy.nodes("[r]").not(".weg, .punkt").length;
  const mehr = voll < gesamt ? " · Hineinzoomen zeigt mehr" : "";
  if (plan.karte) {
    const eint = cy.nodes("[rl]"), sichtbar = eint.not(".weg").length, unterSichtbar = cy.nodes(".unter").not(".weg").length;
    el.textContent = !plan.els.length ? T("Mit diesen Filtern bleibt nichts übrig.")
      : !unterSichtbar ? tr`${cy.nodes(".bereich").length} Lebensbereiche · Hineinzoomen zeigt Unterkategorien`
      : tr`${cy.nodes(".unter").length} Unterkategorien · ${sichtbar} von ${eint.length} Einträgen sichtbar${sichtbar < eint.length ? " · Hineinzoomen zeigt mehr" : ""} · Klick auf einen Eintrag öffnet ihn`;
  }
  else if (plan.weg) el.textContent = tr`${cy.nodes().length} Knoten auf dem Weg`;
  else {
    const teile = [tr`Stufe ${Z.stufen.length}`, tr`${voll} von ${plan.gesamt} Verbindungen im Detail${mehr}`];
    if (plan.gezeigt < plan.gesamt) teile.push(T("Rest in der Liste rechts, Filter grenzen ein"));
    if (plan.dokumente) teile.push(tr`Endpunkt: ${plan.dokumente} Dokumente`);
    teile.push(T("Esc oder Doppelklick ins Leere: eine Stufe zurück"));
    el.textContent = teile.join(" · ");
  }
}

function hervorheben() {
  if (!cy) return;
  cy.batch(() => {
    cy.edges().removeClass("gewaehlt");
    if (Z.kante) cy.getElementById(Z.kante).addClass("gewaehlt");
  });
}

// ---------------------------------------------------------------- Zoom, Hervorheben, Übersicht
function zoomUm(f) {
  if (!cy) return;
  const z = Math.max(cy.minZoom(), Math.min(cy.maxZoom(), cy.zoom() * f));
  cy.stop();
  cy.animate({ zoom: { level: z, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } } }, { duration: 200 * LANGSAM, easing: "ease-out-cubic" });
}

function einpassen() {
  if (!cy || !cy.nodes().length) return;
  cy.stop();
  const karte = letzterPlan?.fitPos?.size, rahmen = karte ? letzterPlan.fitPos : new Map(cy.nodes().map((n) => [n.id(), n.position()]));
  fahren(karte ? ansichtFuer(rahmen, 1.2, 150, 30) : ansichtFuer(rahmen, 1.6), 320);
}

// Schrift bleibt am Bildschirm gleich groß, egal wie weit gezoomt ist. Beschriftet wird, was sich nicht mit einer wichtigeren
// Beschriftung überschneidet: Sektornamen und Fokus immer, dann der Weg zurück, dann nach Rang (data r). Hineinzoomen schafft
// Platz, also erscheinen mehr Namen; Hinauszoomen nimmt sie wieder weg, statt sie übereinander zu schieben.
// ziel: {zoom, pan, pos} beschriftet für eine Ansicht, die erst nach der Kamerafahrt erreicht wird.
function labelsPlanen(sofort) { clearTimeout(labelTimer); labelTimer = setTimeout(() => { detailNachZoom(); labelsNachZoom(); }, sofort ? 0 : 90); }

// Detail folgt dem Zoom, wie bei einer Straßenkarte. Herausgezoomt nur die wichtigsten Knoten (data r klein), hineingezoomt
// alles. Landkarte: der Rest ist ausgeblendet, behält aber seinen Platz. Stufe: der Rest bleibt als leiser Punkt im Sektor
// stehen, ohne Linie und Namen. Fokus, Weg zurück und Sektornamen sind immer da.
function detailNachZoom(rel) {
  if (!cy || Z.pfad || (laeuft && rel == null)) return;
  rel ??= cy.zoom() / basisZoom;
  if (fokusId() == null) {        // Landkarte: erst nur Bereiche, dann Unterkategorien, dann je Unterkategorie die wichtigsten Einträge
    const zeigU = rel >= 0.72, k = !zeigU || rel < 1.2 ? 0 : Math.floor((rel - 1.2) * 7) + 1;
    const band = rel < 1.15 ? "b" : rel < 1.9 ? "u" : "e", schluessel = `${zeigU}|${k}|${band}`;
    if (schluessel === detailGrenze) return;
    detailGrenze = schluessel;
    cy.batch(() => {
      cy.nodes(".unter").toggleClass("weg", !zeigU);
      cy.nodes("[rl]").forEach((n) => { n.toggleClass("weg", n.data("rl") >= k && !n.hasClass("gross") && !n.hasClass("immer")); });
      cy.edges(".band-b").toggleClass("weg", band !== "b");
      cy.edges(".band-u").toggleClass("weg", band !== "u");
      cy.edges(".quer2").toggleClass("weg", band !== "e");
    });
    infoZeigen(letzterPlan);
    return;
  }
  if (cy.nodes(".stufengruppe").nonempty()) {     // Stufe als Baum: herausgezoomt nur Sammelknoten, hineingezoomt ihre Einträge
    const k = rel < 1.15 ? 0 : Math.floor((rel - 1.15) * 6) + 1, schluessel = `s|${k}`;
    if (schluessel === detailGrenze) return;
    detailGrenze = schluessel;
    cy.batch(() => cy.nodes("[rl]").forEach((n) => { n.toggleClass("weg", n.data("rl") >= k && !n.hasClass("eltern") && !n.hasClass("immer")); }));
    infoZeigen(letzterPlan);
    return;
  }
  const karte = false, kand = cy.nodes("[r]").not(".fokus, .eltern");
  const basis = karte ? 60 : 30;
  const grenze = kand.length <= basis * 1.4 ? Infinity : Math.max(12, Math.round(basis * rel * rel));
  if (grenze === detailGrenze) return;
  detailGrenze = grenze;
  const klasse = karte ? "weg" : "punkt";
  cy.batch(() => {
    kand.forEach((n) => { n.toggleClass(klasse, n.data("r") >= grenze); });
    if (!karte) cy.edges().forEach((e) => { e.toggleClass("weg", e.source().hasClass("punkt") || e.target().hasClass("punkt")); });
  });
  infoZeigen(letzterPlan);
}

function labelsNachZoom(ziel) {
  if (!cy || hoverAn || (laeuft && !ziel)) return;
  const z = ziel ? ziel.zoom : cy.zoom(), pan = ziel ? ziel.pan : cy.pan(), B = cy.width(), H = cy.height();
  const posVon = (n) => (ziel && ziel.pos.get(n.id())) || n.position();
  const ZELLE = 64, zellen = new Map();
  const zellenVon = (b, f) => { for (let gx = Math.floor(b[0] / ZELLE); gx <= Math.floor(b[2] / ZELLE); gx++) for (let gy = Math.floor(b[1] / ZELLE); gy <= Math.floor(b[3] / ZELLE); gy++) if (f(`${gx},${gy}`) === false) return false; return true; };
  const frei = (b) => zellenVon(b, (k) => !(zellen.get(k) || []).some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]));
  const belegen = (b) => zellenVon(b, (k) => { if (!zellen.has(k)) zellen.set(k, []); zellen.get(k).push(b); });
  const amSchirm = (n) => { const p = posVon(n); return [p.x * z + pan.x, p.y * z + pan.y]; };
  const seiteVon = (n) => ["rechts", "links", "oben"].find((c) => n.hasClass(c)) || "unten";
  const unterKnoten = (n, breite, px, seite = seiteVon(n)) => {        // Fläche der Beschriftung am Bildschirm, je nach Seite
    const [x, y] = amSchirm(n), r = (n.data("g") * z) / 2 + 5, h = px / 2 + 3;
    if (seite === "rechts") return [x + r, y - h, x + r + breite, y + h];
    if (seite === "links") return [x - r - breite, y - h, x - r, y + h];
    if (seite === "oben") return [x - breite / 2, y - r - 2 * h, x + breite / 2, y - r];
    return [x - breite / 2, y + r - 1, x + breite / 2, y + r - 1 + 2 * h];
  };
  const schrift = (n, px, maxB, gewicht) => {
    const quer = n.hasClass("rechts") ? 6 : n.hasClass("links") ? -6 : 0, hoch = quer ? 0 : n.hasClass("oben") ? -3 : 3;
    n.style({ "font-size": px / z, "font-weight": gewicht, "text-outline-width": 2.5 / z, "text-margin-x": quer / z, "text-margin-y": hoch / z, "text-max-width": maxB / z });
  };
  const rel = z / basisZoom;
  cy.batch(() => {
    cy.nodes(".famlabel").forEach((n) => {          // Sektornamen: immer, mittig, als Hindernis für alles andere
      const [x, y] = amSchirm(n), w = n.data("label").length * 7.6 + 10;
      n.style("font-size", 13 / z);
      belegen([x - w / 2, y - 11, x + w / 2, y + 11]);
    });
    // Immer beschriftet: der geöffnete Eintrag, du, die Bereiche und deine Familie. Die Familie sucht sich eine freie Seite.
    const immer = cy.nodes(".fokus, .ich, .bereich, .kern").not(".weg");
    immer.forEach((n) => { const [x, y] = amSchirm(n), r = (n.data("g") * z) / 2 + 4; belegen([x - r, y - r, x + r, y + r]); });
    immer.sort((a, b) => Number(a.hasClass("kern") && !a.hasClass("fokus")) - Number(b.hasClass("kern") && !b.hasClass("fokus"))).forEach((n) => {
      const breite = Math.min(260, n.data("label").length * 8.6) + 14;
      if (n.hasClass("kern") && !n.hasClass("fokus")) {
        const seite = [...new Set([seiteVon(n), "unten", "oben", "rechts", "links"])].find((sd) => frei(unterKnoten(n, breite, 16, sd))) || seiteVon(n);
        if (seite !== seiteVon(n)) { n.removeClass("rechts links oben"); if (seite !== "unten") n.addClass(seite); }
      }
      schrift(n, n.hasClass("fokus") || n.hasClass("kern") ? 14 : 15, 260, 700);
      n.removeClass("stumm");
      belegen(unterKnoten(n, breite, 16));
    });
    let n = 0;
    const prio = (n) => (n.hasClass("gross") || n.hasClass("hub") ? -2e3 + (n.data("r") ?? 0) : n.hasClass("unter") ? -1 : n.data("r") ?? 1e9);
    cy.nodes().not(".famlabel, .fokus, .ich, .bereich, .kern").sort((a, b) => prio(a) - prio(b)).forEach((k) => {
      const [sx, sy] = amSchirm(k), wichtig = k.data("r") < 8 || k.hasClass("eltern") || k.hasClass("unter");
      let zeigen = false;
      if (!k.hasClass("weg") && !k.hasClass("punkt") && !k.hasClass("zu") && n < 90 && sx > -80 && sx < B + 80 && sy > -40 && sy < H + 40) {
        const breite = Math.min(160, k.data("label").length * (wichtig ? 7.8 : 7.1)) + 12, px = wichtig ? 13 : 12;
        // Große Einträge weichen aus: erst die vorgesehene Seite, dann die anderen
        const seiten = k.hasClass("gross") ? [...new Set([seiteVon(k), "unten", "oben", "rechts", "links"])] : [seiteVon(k)];
        for (const seite of seiten) {
          const box = unterKnoten(k, breite, px, seite);
          if (!frei(box)) continue;
          belegen(box); zeigen = true; n++;
          if (seite !== seiteVon(k)) { k.removeClass("rechts links oben"); if (seite !== "unten") k.addClass(seite); }
          break;
        }
      }
      if (zeigen) { k.removeClass("stumm"); schrift(k, wichtig ? 13 : 12, 160, wichtig ? 650 : 500); }
      else if (!k.hasClass("stumm")) { k.addClass("stumm"); k.removeStyle("font-size font-weight text-outline-width text-margin-x text-margin-y text-max-width"); }
    });
    cy.edges(".nah").toggleClass("ohnelab", !ziel && rel < 0.7);     // Beziehungsnamen an den Linien nur, solange Platz ist
    cy.edges(".nah, .pfad, .gewaehlt, .ichstufe, .familienkante").style({ "font-size": 11 / z, "text-outline-width": 2.5 / z });
  });
}

function zoomAnzeige() {
  if (!cy) return;
  const rel = cy.zoom() / basisZoom;
  const p = document.getElementById("gprozent");
  if (p) p.textContent = `${Math.round(rel * 100)} %`;
  const z = document.getElementById("gzurueck");
  if (z) z.hidden = laeuft || !(Z.stufen.length || Z.pfad) || rel > 0.55;
}

function nachAnsicht() { labelsNachZoom(); zoomAnzeige(); miniPlanen(); }

function hoverZeigen(n) {
  if (laeuft || n.hasClass("famlabel") || cy.nodes().length < 3) return;
  hoverAus();
  // Die Mitte einer Baum-Stufe ist mit jedem Eintrag verbunden; ihre direkten Linien (sonst verdeckt, der Baum zeigt die Ordnung)
  // ergäben beim Hover ein Spinnennetz ohne Information. Am einzelnen Eintrag zeigt der Hover seine Linie weiter.
  if (n.hasClass("fokus") && n.connectedEdges(".verdeckt").length) return;
  const nb = n.closedNeighborhood().not(".famlabel");
  const fs = Math.max(11, 12 / cy.zoom());
  cy.batch(() => {
    cy.elements().not(nb).addClass("hdim");
    nb.addClass("hnah");
    if (nb.edges().length <= 12) nb.edges().addClass("hlab");
    n.addClass("hpunkt");
    nb.nodes().style("font-size", fs);
    nb.edges().style("font-size", Math.max(10, 11 / cy.zoom()));
  });
  hoverAn = n;
}

function hoverAus() {
  if (!hoverAn || !cy) { hoverAn = null; return; }
  hoverAn = null;
  cy.batch(() => {
    const betroffen = cy.elements(".hnah");
    cy.elements(".hdim, .hnah, .hpunkt, .hlab").removeClass("hdim hnah hpunkt hlab");
    betroffen.removeStyle("font-size");
  });
  labelsPlanen(true);
}

// Übersichtskarte: alle Knoten als Punkte, das Rechteck ist der sichtbare Ausschnitt. Klicken oder Ziehen verschiebt die Ansicht.
const mini = { el: null, geplant: false, f: 1, ox: 0, oy: 0 };
function miniPlanen() {
  if (mini.geplant || !mini.el) return;
  mini.geplant = true;
  requestAnimationFrame(miniZeichnen);
}

function miniZeichnen() {
  mini.geplant = false;
  const c = mini.el;
  if (!cy || !c || !c.isConnected) return;
  const knoten = cy.nodes().not(".famlabel");
  c.hidden = knoten.length < 8;
  if (c.hidden) return;
  const dpr = devicePixelRatio || 1, B = c.clientWidth, H = c.clientHeight;
  if (c.width !== Math.round(B * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(B * dpr); c.height = Math.round(H * dpr); }
  const ctx = c.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, B, H);
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  const pos = knoten.map((n) => { const p = n.position(); x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); return p; });
  const R = 10, f = Math.min((B - 2 * R) / Math.max(1, x1 - x0), (H - 2 * R) / Math.max(1, y1 - y0));
  const ox = R + (B - 2 * R - (x1 - x0) * f) / 2 - x0 * f, oy = R + (H - 2 * R - (y1 - y0) * f) / 2 - y0 * f;
  Object.assign(mini, { f, ox, oy });
  const kanten = cy.edges();
  if (kanten.length < 4000) {
    ctx.strokeStyle = farbe("--kante"); ctx.globalAlpha = 0.55; ctx.lineWidth = 0.5; ctx.beginPath();
    kanten.forEach((e) => { const a = e.source().position(), b = e.target().position(); ctx.moveTo(a.x * f + ox, a.y * f + oy); ctx.lineTo(b.x * f + ox, b.y * f + oy); });
    ctx.stroke(); ctx.globalAlpha = 1;
  }
  const farben = {}, fb = (t) => (farben[t] ??= (t && farbe(`--t-${t}`)) || farbe("--leise"));
  knoten.forEach((n, i) => {
    const p = pos[i];
    ctx.fillStyle = fb(n.data("t"));
    ctx.beginPath(); ctx.arc(p.x * f + ox, p.y * f + oy, Math.max(1.3, Math.min(5, n.data("g") * f * 0.5)), 0, 2 * Math.PI); ctx.fill();
  });
  const ex = cy.extent(), akzent = farbe("--akzent");
  const rx = Math.max(1, ex.x1 * f + ox), ry = Math.max(1, ex.y1 * f + oy);
  const rw = Math.min(B - 1, ex.x2 * f + ox) - rx, rh = Math.min(H - 1, ex.y2 * f + oy) - ry;
  if (rw > 0 && rh > 0 && (rw < B - 4 || rh < H - 4)) {
    ctx.fillStyle = akzent; ctx.globalAlpha = 0.1; ctx.fillRect(rx, ry, rw, rh);
    ctx.globalAlpha = 1; ctx.strokeStyle = akzent; ctx.lineWidth = 1.5; ctx.strokeRect(rx, ry, rw, rh);
  }
}

function miniEinrichten(c) {
  mini.el = c;
  const hin = (ev) => {
    if (!cy) return;
    const r = c.getBoundingClientRect(), z = cy.zoom();
    const mx = (ev.clientX - r.left - mini.ox) / mini.f, my = (ev.clientY - r.top - mini.oy) / mini.f;
    cy.stop();
    cy.pan({ x: cy.width() / 2 - mx * z, y: cy.height() / 2 - my * z });
  };
  c.addEventListener("pointerdown", (ev) => { c.setPointerCapture(ev.pointerId); c.classList.add("zieht"); hin(ev); c.onpointermove = hin; });
  const los = () => { c.onpointermove = null; c.classList.remove("zieht"); };
  c.addEventListener("pointerup", los);
  c.addEventListener("pointercancel", los);
  c.addEventListener("wheel", (ev) => { ev.preventDefault(); zoomUm(ev.deltaY < 0 ? 1.25 : 0.8); }, { passive: false });
}

function vollUmschalten() {
  Z.voll = !Z.voll;
  const seite = document.querySelector(".gseite");
  if (!seite || !cy) return;
  const mitte = { x: (cy.width() / 2 - cy.pan().x) / cy.zoom(), y: (cy.height() / 2 - cy.pan().y) / cy.zoom() };
  seite.classList.toggle("voll", Z.voll);
  document.getElementById("gvoll")?.setAttribute("aria-pressed", Z.voll);
  requestAnimationFrame(() => {
    if (!cy) return;
    cy.resize();
    cy.pan({ x: cy.width() / 2 - mitte.x * cy.zoom(), y: cy.height() / 2 - mitte.y * cy.zoom() });
    miniPlanen();
  });
}

function aufbauen(el) {
  fcoseLaden();
  if (cy) cy.destroy();
  setzeGross.war = undefined;
  cy = cytoscape({ container: el, style: stil(), minZoom: 0.02, maxZoom: 4, boxSelectionEnabled: false });
  cy.on("tap", "node", (ev) => {
    if (laeuft) return;
    const d = ev.target.data();
    if (d.pfad) return dokOeffnen(d.pfad);
    if (ev.target.hasClass("frueher")) return frueherKlappen(ev.target);
    if (ev.target.hasClass("bereich") || ev.target.hasClass("unter")) return gruppeZeigen(ev.target);
    const id = Number(d.id);
    if (id === fokusId() && !Z.pfad) return;
    geh(id);
  });
  cy.on("tap", "edge", (ev) => {
    if (laeuft) return;
    if (ev.target.data("band")) return bandZeigen(ev.target);
    if (ev.target.data("a") != null) kanteZeigen(ev.target.data("a"), ev.target.data("b"));
  });
  cy.on("mouseover", "edge.band", (ev) => ev.target.addClass("bandan"));
  cy.on("mouseout", "edge.band", (ev) => ev.target.removeClass("bandan"));
  cy.on("tap", (ev) => { if (ev.target === cy && Z.kante) { Z.kante = null; hervorheben(); detailZeichnen(); } });
  cy.on("dbltap", (ev) => { if (ev.target === cy && !laeuft) rauszoomen(); });
  cy.on("mouseover", "node, edge", (ev) => {
    el.style.cursor = "pointer";
    const t = ev.target.data("tipp") || ev.target.data("lab");
    if (t) el.dataset.tipp = t + (ev.target.isNode() && !ev.target.data("gruppe") ? zusatzInfo(ev.target.id()) : "");
    if (ev.target.isNode()) hoverZeigen(ev.target);
  });
  cy.on("mouseout", "node, edge", (ev) => { el.style.cursor = ""; delete el.dataset.tipp; if (ev.target.isNode()) hoverAus(); });
  cy.on("grab", "node", () => { el.style.cursor = "grabbing"; });
  cy.on("dragfree", "node", (ev) => {      // Verschobene Knoten behalten ihren Platz auf der Landkarte
    labelsPlanen();
  });
  cy.on("viewport add remove position", miniPlanen);
  cy.on("viewport", () => { if (!laeuft) labelsPlanen(); });
  let schriftGeplant = false;
  cy.on("zoom", () => {
    delete el.dataset.tipp;      // Unter dem Mauszeiger liegt nach dem Zoomen etwas anderes
    if (schriftGeplant) return;
    schriftGeplant = true;
    requestAnimationFrame(() => {
      schriftGeplant = false;
      if (!cy) return;
      if (!laeuft) zoomAnzeige();
    });
  });
}

// ---------------------------------------------------------------- Bewegen
const geh = (id) => { location.hash = `#/graph?e=${id}`; };
function rauszoomen() {
  if (Z.stufen.length > 1) geh(Z.stufen[Z.stufen.length - 2]);
  else if (Z.stufen.length || Z.pfad) location.hash = "#/graph";
}

function hashGeaendert(q) {
  if (laeuft) { wartend = q; return; }
  let e = Number(q.get("e")) || null;
  if (e && !D.knoten.has(e)) e = null;
  const war = fokusId(), warWeg = !!Z.pfad, sprung = Z.sprung;
  Z.sprung = false;
  if (e === war && !warWeg) return;
  Z.kante = null; Z.pfad = null;
  let art;
  if (e == null) { Z.stufen = []; art = "raus"; }
  else {
    const i = Z.stufen.indexOf(e);
    if (i >= 0) { Z.stufen.length = i + 1; art = "raus"; }
    else { if (sprung || warWeg) Z.stufen = [e]; else Z.stufen.push(e); art = "rein"; }
  }
  brotZeichnen();
  detailZeichnen();
  uebergang(art, war);
}

function brotZeichnen() {
  const el = document.getElementById("gbrot");
  if (!el) return;
  const krume = (id, text, letzte) => (letzte ? html`<b class="krume">${text}</b>` : html`<a class="krume" href="${id == null ? "#/graph" : `#/graph?e=${id}`}">${text}</a>`);
  zeichne(el, html`
    <button class="knopf mini" type="button" id="graus" ${Z.stufen.length || Z.pfad ? "" : html`disabled`} title="Eine Stufe zurück (Esc)">← Zurück</button>
    <nav class="brot" aria-label="Stufen">
      ${krume(null, "Landkarte", !Z.stufen.length && !Z.pfad)}
      ${Z.pfad ? html`<span class="leise-text">›</span>${krume(0, "Verbindung", true)}` : ""}
      ${Z.stufen.map((id, i) => html`<span class="leise-text">›</span>${krume(id, kurz(D.knoten.get(id).n, 24), i === Z.stufen.length - 1)}`)}
    </nav>`);
}

// ---------------------------------------------------------------- Details
const detailEl = () => document.getElementById("detail");

function nachbarListe(id) {
  const gruppen = new Map();
  for (const x of nachbarn(id)) {
    if (!gruppen.has(x.e.h)) gruppen.set(x.e.h, []);
    gruppen.get(x.e.h).push(x);
  }
  const zeile = ({ o, e }) => {
    const k = D.knoten.get(o);
    return html`<div class="nachbar">${typSym(k.t)}
      <button class="linkknopf" type="button" data-zu-knoten="${o}" title="Hineinzoomen">${k.n}</button>
      <button class="linkknopf belege zahlen" type="button" data-kante-a="${e.s}" data-kante-b="${e.t}" title="Belege: ${e.lab}">${e.n} ${T(e.n === 1 ? "Beleg" : "Belege", "anzahl")}</button></div>`;
  };
  return [...gruppen.entries()].sort((a, b) => b[1].length - a[1].length).map(([f, l], i) => html`
    <details ${i < 2 ? html`open` : ""}><summary>${D.familien[f]} (${l.length})</summary>${l.slice(0, 150).map(zeile)}
      ${l.length > 150 ? html`<p class="leise-text klein">${l.length - 150} weitere, über die Suche erreichbar.</p>` : ""}</details>`);
}

function bereichListe() {
  const zahl = new Map();
  for (const k of D.knoten.values()) if (k.id !== D.ich && knotenPasst(k)) zahl.set(k.b, (zahl.get(k.b) || 0) + 1);
  return [...zahl.entries()].sort((a, b) => a[0] - b[0]).map(([b, n]) => html`<div class="nachbar">
    <i class="bereichpunkt" style="background:${bereichFarbe(b)}"></i>
    <button class="linkknopf" type="button" data-bereich="${b}" title="Auf der Landkarte hineinzoomen">${D.ordnung[b][0]}</button><span class="belege leise-text zahlen">${n}</span></div>`);
}

// Wichtige Kontakte (graph.wichtige_kontakte): je Lebensbereich die Personen mit den meisten Dokumenten der letzten 12 Monate
function kontaktListe() {
  const je = new Map();
  for (const x of D.kontakte || []) { if (!je.has(x.bereich)) je.set(x.bereich, []); je.get(x.bereich).push(x); }
  return [...je].map(([b, l]) => html`<div class="za-titel">${T(b, "kat")}</div>${l.map((x) => html`<div class="nachbar">${typSym("Person")}<div>
    <button class="linkknopf" type="button" data-fokus="${x.id}" title="Öffnen">${x.name}</button>${x.rolle || x.stelle ? html`<div class="leise-text klein">${[T(x.rolle), x.stelle].filter(Boolean).join(" · ")}</div>` : ""}</div>
    <span class="belege leise-text zahlen" title="${x.dokumente} Dokumente seit einem Jahr, zuletzt ${datum(x.zuletzt)}">${x.dokumente}</span></div>`)}`);
}

function ueberblick() {
  const alle = [...D.knoten.values()];
  const mitFristen = alle.filter((k) => k.f && k.id !== D.ich).sort((a, b) => b.u - a.u || b.f - a.f).slice(0, 12);
  const zentral = alle.filter((k) => k.id !== D.ich).sort((a, b) => b.d - a.d).slice(0, 12);
  const liste = (l, wert) => l.map((k) => html`<div class="nachbar">${typSym(k.t)}<button class="linkknopf" type="button" data-fokus="${k.id}">${k.n}</button><span class="belege leise-text zahlen">${wert(k)}</span></div>`);
  return html`
    <div class="gruppe">
      <h2>So geht es</h2>
      <p class="klein"><b>Die Landkarte ist ein Baum:</b> du in der Mitte, direkt um dich deine engste Familie (die Rolle steht an der Linie), weiter außen an ihnen die weitere Familie, darum deine Lebensbereiche, darin Unterkategorien, außen die einzelnen Einträge. <b>Je näher du zoomst, desto mehr:</b> erst Bereiche, dann Unterkategorien, dann die wichtigsten Einträge jeder Unterkategorie.</p>
      <p class="klein"><b>Klick</b> auf einen Bereich oder eine Unterkategorie fährt hinein, Klick auf einen Eintrag öffnet ihn mit allen Verbindungen. Wo du vorkommst, kommt deine Familie mit. <b>Graue Bögen durch die Mitte</b> sind Querverbindungen: von weitem zwischen Bereichen, näher zwischen Unterkategorien, ganz nah zwischen einzelnen Einträgen. Je dicker, desto mehr Beziehungen; Klick auf einen Bogen listet sie rechts auf. <b>Maus über einen Eintrag</b> zeigt alle seine Beziehungen. <b>+12</b> am Namen heißt: 12 weitere Verbindungen warten dahinter.</p>
      <p class="klein"><b>Zoomen</b> mit Mausrad, Trackpad, <kbd>+</kbd> <kbd>−</kbd> oder den Knöpfen unten rechts, <kbd>0</kbd> passt ein, <kbd>F</kbd> Vollbild. <b>Zurück</b> mit <kbd>Esc</kbd>, Doppelklick ins Leere oder der Leiste oben.</p>
    </div>
    ${D.fam.size ? html`<div class="gruppe"><h3>Deine Familie</h3>${[...D.fam.values()].map((f) => { const k = D.knoten.get(f.id); return html`<div class="nachbar">${typSym(k.t)}
      <button class="linkknopf" type="button" data-fokus="${f.id}" title="Öffnen">${k.n}</button><span class="belege leise-text">${f.rolle}</span></div>`; })}</div>` : ""}
    ${D.weitere.size ? html`<div class="gruppe"><h3>Weitere Familie</h3>${[...D.weitere.values()].map((f) => html`<div class="nachbar">${typSym("Person")}
      <div><button class="linkknopf" type="button" data-fokus="${f.id}" title="Öffnen">${f.name}</button><div class="leise-text klein">${f.rolle}</div></div></div>`)}</div>` : ""}
    ${D.kontakte?.length ? html`<div class="gruppe"><h3>Wichtige Kontakte</h3><p class="klein leise-text">Mit wem du in den letzten 12 Monaten am meisten zu tun hattest, je Lebensbereich; die Zahl sind die Dokumente.</p>${kontaktListe()}</div>` : ""}
    ${D.ich != null ? html`<div class="gruppe"><h3>Dein Lebenslauf</h3><div class="lebenslauf" data-person="${D.ich}"><div class="laden klein">Lade …</div></div></div>` : ""}
    <div class="gruppe"><h3>Lebensbereiche</h3>${bereichListe()}</div>
    <div class="gruppe"><h3>Offene Fristen</h3>${liste(mitFristen, (k) => (k.u ? `▲ ${k.u} / ${k.f}` : k.f))}</div>
    <div class="gruppe"><h3>Am stärksten vernetzt</h3>${liste(zentral, (k) => k.d)}</div>`;
}

async function detailZeichnen() {
  const el = detailEl();
  if (!el) return;
  if (Z.pfad) return wegZeichnen();
  if (Z.kante) return;
  if (fokusId() == null) {
    zeichne(el, ueberblick());
    el.querySelectorAll(".lebenslauf[data-person]").forEach((x) => lebenslaufZeigen(x, Number(x.dataset.person)));
    return;
  }
  const id = fokusId(), k = D.knoten.get(id);
  const anfrage = (stand = {});
  zeichne(el, html`<div class="enname">${typSym(k.t)}<div><h2>${k.n}</h2><span class="leise-text klein">${k.t}</span></div></div><div class="laden">Lade …</div>`);
  let d;
  try { d = await api("entitaet?id=" + id); } catch (e) { if (stand === anfrage) zeichne(el, html`<div class="fehlerbox">Nicht geladen: ${e.message}</div>`); return; }
  if (stand !== anfrage) return;
  // Eigenschaften mit Stelle (im Namen), Stand, Zahl der Belege und Link zum neuesten Beleg (graph.eigenschaften)
  const eig = d.eigenschaften_liste || Object.entries(d.eigenschaften).map(([name, wert]) => ({ name, wert }));
  const paar = (x) => html`<dt>${T(x.name, "eig")}</dt><dd>${x.wert}${x.datum || x.pfad ? html`<div class="leise-text klein">${
    x.datum ? tr`Stand ${datum(x.datum)}` : ""}${x.belege > 1 ? tr` · ${x.belege} Belege` : ""}${x.pfad ? html` · ${dokLink(x.pfad, "Beleg")}` : ""}</div>` : ""}</dd>`;
  zeichne(el, html`
    <div class="enname">${typSym(k.t)}<div><h2>${k.n}</h2><span class="leise-text klein zahlen">${k.t} · ${k.d} Verbindungen · ${d.dokumente_gesamt} Dokumente${k.l ? tr` · zuletzt ${datum(k.l)}` : ""}</span></div></div>
    ${einordnung(k, d)}
    ${id !== D.ich ? html`<div class="gruppe"><h3>Zeitleiste</h3><div class="zeitleiste" data-id="${id}"><div class="laden klein">Lade …</div></div></div>` : ""}
    ${id === D.ich || D.fam.has(id) ? html`<div class="gruppe"><h3>Lebenslauf</h3><div class="lebenslauf" data-person="${id}"><div class="laden klein">Lade …</div></div></div>` : ""}
    ${d.offene_fristen.length ? html`<details ${d.offene_fristen.length <= 3 ? html`open` : ""}><summary><b>Offene Fristen (${d.offene_fristen.length})</b></summary>${d.offene_fristen.slice(0, 40).map(fristZeile)}</details>` : ""}
    ${eig.length ? html`<div class="gruppe"><h3>Eigenschaften</h3><dl class="eig">${eig.slice(0, 10).map(paar)}</dl>
      ${eig.length > 10 ? html`<details><summary>${eig.length - 10} weitere</summary><dl class="eig">${eig.slice(10).map(paar)}</dl></details>` : ""}</div>` : ""}
    <div class="gruppe"><h3>Verbindungen</h3>${nachbarListe(id)}</div>
    <div class="gruppe"><h3>Neueste Dokumente${d.dokumente_gesamt > d.neueste_dokumente.length ? tr` (${d.neueste_dokumente.length} von ${d.dokumente_gesamt})` : ""}</h3>
      ${d.neueste_dokumente.map((x) => html`<div class="zeile">${dokLink(x.pfad)}${x.zusammenfassung ? html`<div class="zus">${x.zusammenfassung}</div>` : ""}
        <div class="meta zahlen"><span>${x.typ}</span><span>${datum(x.datum)}</span>${x.rolle ? html`<span>${x.rolle}</span>` : ""}</div></div>`)}
    </div>`);
  el.scrollTop = 0;
  el.querySelectorAll(".lebenslauf[data-person]").forEach((x) => lebenslaufZeigen(x, Number(x.dataset.person)));
  el.querySelectorAll(".zeitleiste[data-id]").forEach((x) => zeitleisteZeigen(x, Number(x.dataset.id)));
}

// Kopfzeilen der Details: wem es gehört, ob aktuell oder ehemalig, zu welcher Firmengruppe
function einordnung(k, d) {
  const teile = [];
  if (D.fam.has(k.id)) teile.push(html`<span class="marke-pille familie">${D.fam.get(k.id).rolle}</span>`);
  else if (D.weitere.has(k.id)) teile.push(html`<span class="marke-pille familie">${D.weitere.get(k.id).rolle}</span>`);
  else if (d.gehoert_zu?.personen?.length) teile.push(html`<span class="marke-pille">${d.gehoert_zu.rolle ? tr`${d.gehoert_zu.rolle} von ${(k.p || []).map(personName).join(" & ")}` : tr`gehört zu ${(k.p || []).map(personName).join(" & ")}`}</span>`);
  const z = zeitText(k);
  if (z && !D.fam.has(k.id)) teile.push(html`<span class="marke-pille ${{ e: "ehemalig", b: "bald" }[k.zs] || "aktuell"}" title="${d.zeit?.grund || ""}">${z}${k.zk ? " ✎" : ""}</span>`);
  if (d.gruppe) teile.push(html`<details class="marke-gruppe"><summary><span class="marke-pille">Gruppe ${d.gruppe.name} (${d.gruppe.mitglieder.length})</span></summary>
    <div class="klein leise-text">${d.gruppe.mitglieder.join(" · ")}</div></details>`);
  if (k.id !== D.ich && !D.fam.has(k.id)) teile.push(zeitKorrektur(k));
  return teile.length ? html`<div class="einordnung">${teile}</div>` : "";
}

// Zeit korrigieren: Noras Angabe geht jeder Regel vor (zeit.korrigieren, im Leitstand gespeichert)
function zeitKorrektur(k) {
  const m = (x) => (!x ? "" : x.length === 4 ? `${x}-01` : x.slice(0, 7));
  const wahl = (wert, text) => html`<option value="${wert}" ${{ a: "aktuell", b: "endet_bald", e: "ehemalig", u: "unklar" }[k.zs] === wert ? html`selected` : ""}>${text}</option>`;
  return html`<details class="zeit-korrektur"><summary class="linkknopf klein">${k.zk ? "Zeit (von dir korrigiert) ändern" : "Stimmt das? Zeit korrigieren"}</summary>
    <div class="zk-form" data-id="${k.id}">
      <select name="status" aria-label="Status">${wahl("aktuell", "läuft")}${wahl("endet_bald", "endet bald")}${wahl("ehemalig", "früher (beendet)")}${wahl("unklar", "unklar")}</select>
      <label class="klein">von <input type="month" name="von" value="${m(k.zv)}"></label>
      <label class="klein">bis <input type="month" name="bis" value="${m(k.zb)}"></label>
      <input type="text" name="notiz" maxlength="200" placeholder="Notiz (optional)" aria-label="Notiz">
      <div class="knopfreihe"><button type="button" class="knopf mini" data-zeit-speichern="${k.id}">Speichern</button>
        ${k.zk ? html`<button type="button" class="knopf mini leise" data-zeit-regel="${k.id}">Wieder automatisch</button>` : ""}</div>
    </div></details>`;
}

async function zeitSpeichern(id, form) {
  const daten = form ? { id, status: form.querySelector("[name=status]").value, von: form.querySelector("[name=von]").value || null,
    bis: form.querySelector("[name=bis]").value || null, notiz: form.querySelector("[name=notiz]").value } : { id, status: null };
  try {
    const r = await post("zeit_korrektur", daten), k = D.knoten.get(id), z = r.zeit || {};
    Object.assign(k, { zs: { aktuell: "a", endet_bald: "b", ehemalig: "e", unklar: "u" }[z.status] || "u", zv: z.von || "", zb: z.bis || "", zk: form ? 1 : 0 });
    melde(form ? "Zeit gespeichert – deine Angabe gilt vor den Regeln." : "Wieder automatisch aus den Dokumenten.");
    if (!laeuft) uebergang(null);
    detailZeichnen();
  } catch (e) { melde(tr`Nicht gespeichert: ${e.message}`); }
}

// Zeitleiste eines Eintrags: Zeitraum als Band, Dokumente als Punkte nach Art, Geld je Monat als Balken, Fristen als Fähnchen
const ZL_ARTEN = { anfang: "Beginn", aenderung: "Änderung", angebot: "Angebot/Antrag", ende: "Ende", post: "Post", geld: "Geld" };
async function zeitleisteZeigen(el, id) {
  let z;
  try { z = await api("zeitleiste?id=" + id); } catch { el.closest(".gruppe")?.remove(); return; }
  if (!el.isConnected) return;
  const ev = z.ereignisse || [], fr = z.fristen || [];
  if (ev.length + fr.length < 2) { el.closest(".gruppe")?.remove(); return; }
  const tag = (d) => Date.parse(d) / 864e5, heute = new Date().toISOString().slice(0, 10);
  const start = Math.min(...ev.map((x) => tag(x.datum)), ...fr.map((x) => tag(x.datum)), z.von ? tag(tagAnfang(z.von)) : Infinity);
  const ende = Math.max(tag(heute), ...fr.map((x) => tag(x.datum)), z.bis ? tag(tagEnde(z.bis)) : -Infinity);
  const rand = Math.max(20, (ende - start) * 0.03), a = start - rand, spanne = ende + rand - a;
  const x = (d) => `${(((tag(d) - a) / spanne) * 100).toFixed(2)}%`;
  const geld = new Map();
  for (const e of ev.filter((e) => e.art === "geld")) geld.set(e.datum.slice(0, 7), (geld.get(e.datum.slice(0, 7)) || 0) + 1);
  const maxG = Math.max(1, ...geld.values());
  const j0 = new Date(a * 864e5).getFullYear() + 1, j1 = new Date((a + spanne) * 864e5).getFullYear();
  const schritt = Math.max(1, Math.ceil((j1 - j0 + 1) / 7)), jahre = [];
  for (let j = j0; j <= j1; j += schritt) jahre.push(j);
  const band = z.von ? html`<i class="zl-band ${z.status || ""}" style="left:${x(tagAnfang(z.von))};width:calc(${x(z.bis && z.status !== "aktuell" ? tagEnde(z.bis) : heute)} - ${x(tagAnfang(z.von))})" data-tipp="${zeitText(D.knoten.get(id)) || ""}"></i>` : "";
  zeichne(el, html`<div class="zl">
    <div class="zl-spur zl-zeitraum">${band}</div>
    <div class="zl-spur zl-punkte">${ev.filter((e) => e.art !== "geld").map((e) => html`<button type="button" class="zl-punkt art-${e.art}" style="left:${x(e.datum)}"
      data-pfad="${e.pfad}" data-tipp="${datum(e.datum)} · ${T(ZL_ARTEN[e.art])}: ${e.titel}${e.zus ? ` – ${e.zus}` : ""}" aria-label="${e.titel}"></button>`)}</div>
    ${geld.size ? html`<div class="zl-spur zl-geld">${[...geld].map(([mo, n]) => html`<i class="zl-balken" style="left:${x(mo + "-01")};height:${Math.max(3, (n / maxG) * 22)}px"
      data-tipp="${mo.slice(5)}/${mo.slice(0, 4)}: ${n} ${n === 1 ? "Geld-Dokument" : "Geld-Dokumente"} (Rechnung, Lohn, Auszug …)"></i>`)}</div>` : ""}
    ${fr.length ? html`<div class="zl-spur zl-fristen">${fr.map((f) => html`<i class="zl-frist ${f.status === "offen" && f.datum >= heute ? "kommt" : ""}" style="left:${x(f.datum)}"
      data-tipp="${datum(f.datum)} · ${f.art}: ${f.was}">⚑</i>`)}</div>` : ""}
    <i class="zl-heute" style="left:${x(heute)}" data-tipp="heute"></i>
    <div class="zl-achse zahlen">${jahre.map((j) => html`<span style="left:${x(`${j}-01-01`)}">${j}</span>`)}</div>
  </div>
  <div class="zl-legende klein">${Object.entries(ZL_ARTEN).filter(([art]) => art === "geld" ? geld.size : ev.some((e) => e.art === art)).map(([art, t]) => html`<span><i class="zl-punkt art-${art}"></i>${t}</span>`)}
    ${fr.length ? html`<span><i class="zl-frist kommt">⚑</i>Frist/Termin</span>` : ""}</div>`);
}

// Lebenslauf als Zeitstrahl: Arbeit, Wohnen, Ausbildung, je Eintrag ein Balken über die Jahre (zeit.py lebenslauf)
async function lebenslaufZeigen(el, pid) {
  let l = [];
  try { l = await api("lebenslauf?id=" + pid); } catch { l = []; }
  if (!el.isConnected) return;
  if (!l.length) { el.closest(".gruppe")?.remove(); return; }
  const heute = new Date().getFullYear(), j = (x) => (x ? Number(String(x).slice(0, 4)) : null);
  const start = Math.min(...l.map((x) => j(x.von) ?? j(x.bis) ?? heute)), spanne = Math.max(1, heute - start + 1);
  const zeile = (x) => {
    const v = j(x.von) ?? j(x.bis) ?? heute, b = x.aktuell ? heute : Math.max(v, j(x.bis) ?? v);
    return html`<div class="za-zeile" title="${x.name}: ${v}${b !== v || x.aktuell ? `–${x.aktuell ? T("heute") : b}` : ""}">
      <button class="linkknopf za-name" type="button" data-fokus="${x.id}">${kurz(x.name, 26)}</button>
      <span class="za-spur"><i class="za-balken${x.aktuell ? " aktuell" : ""}" style="left:${((v - start) / spanne) * 100}%;width:${Math.max(2.5, ((b - v + 1) / spanne) * 100)}%"></i></span>
      <span class="za-jahre zahlen">${v}${b !== v || x.aktuell ? `–${x.aktuell ? T("heute") : String(b).slice(2)}` : ""}</span></div>`;
  };
  const arten = [["arbeit", "Arbeit"], ["wohnen", "Wohnen"], ["ausbildung", "Ausbildung"]];
  zeichne(el, html`<div class="zeitachse">${arten.map(([a, titel]) => { const z = l.filter((x) => x.art === a); return z.length ? html`<div class="za-titel">${titel}</div>${z.map(zeile)}` : ""; })}
    <div class="za-achse zahlen"><span>${start}</span><span>${heute}</span></div></div>`);
}

function belegText(a, b, gezeigt) {
  const n = D.adj.get(a)?.find((x) => x.o === b)?.e.n ?? gezeigt;
  return n > gezeigt ? tr`Die ${gezeigt} neuesten von ${n} Belegen` : `${n} ${T(n === 1 ? "Beleg" : "Belege", "anzahl")}`;
}

// Was steckt hinter einem Band? Alle Beziehungen zwischen den beiden Gruppen, die stärksten zuerst.
function bandZeigen(kante) {
  const { art, band } = kante.data(), [x, y] = band.split("|");
  const gruppe = (k) => (art === "b" ? String(k.b) : `u${k.b}-${k.u}`);
  const name = (g) => (art === "b" ? D.ordnung[Number(g)][0] : (() => { const [b, u] = g.slice(1).split("-").map(Number); return `${D.ordnung[b][0]} › ${D.ordnung[b][1][u]}`; })());
  const treffer = [];
  for (const e of D.kanten) {
    if (e.s === D.ich || e.t === D.ich || !kantePasst(e)) continue;
    const ks = D.knoten.get(e.s), kt = D.knoten.get(e.t);
    if (!ks || !kt || !knotenPasst(ks) || !knotenPasst(kt)) continue;
    const gs = gruppe(ks), gt = gruppe(kt);
    if (gs === x && gt === y) treffer.push([ks, kt, e]);
    else if (gs === y && gt === x) treffer.push([kt, ks, e]);
  }
  treffer.sort((p, q) => q[2].n - p[2].n);
  Z.kante = null; hervorheben();
  cy.edges(".gewaehlt").removeClass("gewaehlt");
  kante.addClass("gewaehlt");
  const eintrag = (k) => html`${typSym(k.t)}<button class="linkknopf" type="button" data-zu-knoten="${k.id}" title="Öffnen">${kurz(k.n, 40)}</button>`;
  zeichne(detailEl(), html`
    <div class="gruppe"><button class="linkknopf klein" type="button" data-details>← Zurück zur Übersicht</button>
      <h2>${name(x)} ↔ ${name(y)}</h2><span class="leise-text klein zahlen">${treffer.length} Beziehungen zwischen den beiden Gruppen</span></div>
    <div class="gruppe">${treffer.slice(0, 80).map(([a, b, e]) => html`<div class="bandzeile">
      <div class="nachbar">${eintrag(a)}</div><div class="nachbar">${eintrag(b)}</div>
      <button class="linkknopf belege klein" type="button" data-kante-a="${e.s}" data-kante-b="${e.t}">${e.lab} · ${e.n} ${T(e.n === 1 ? "Beleg" : "Belege", "anzahl")}</button></div>`)}
      ${treffer.length > 80 ? html`<p class="leise-text klein">${treffer.length - 80} weitere, schwächere Beziehungen.</p>` : ""}</div>`);
  detailEl().scrollTop = 0;
}

async function kanteZeigen(a, b) {
  const ka = D.knoten.get(a), kb = D.knoten.get(b);
  Z.kante = `${a}-${b}`;
  if (cy.getElementById(Z.kante).empty()) Z.kante = `${b}-${a}`;
  hervorheben();
  const el = detailEl();
  const anfrage = (stand = {});
  zeichne(el, html`<div class="laden">Lade Belege …</div>`);
  let rows;
  try { rows = await api(`kante?a=${a}&b=${b}`); } catch (e) { if (stand === anfrage) zeichne(el, html`<div class="fehlerbox">Nicht geladen: ${e.message}</div>`); return; }
  if (stand !== anfrage) return;
  zeichne(el, html`
    <div class="gruppe"><button class="linkknopf klein" type="button" data-details>← Zurück zu den Details</button>
      <h2>${ka.n} ↔ ${kb.n}</h2><span class="leise-text klein zahlen">${belegText(a, b, rows.length)}</span></div>
    ${rows.map((r) => html`<div class="zeile"><div><b>${r.typ}</b> <span class="leise-text klein">${r.familie}</span></div>
      <div class="klein">${r.von_name} → ${r.nach_name}</div>
      ${r.details ? html`<div class="zus">${r.details}</div>` : ""}
      <div class="meta zahlen">${r.von || r.bis ? html`<span>gültig ${datum(r.von)}–${datum(r.bis)}</span>` : ""}<span>${datum(r.datum)}</span></div>
      ${dokLink(r.pfad)}</div>`)}`);
  el.scrollTop = 0;
}

function wegZeichnen() {
  const g = Z.pfad;
  const k0 = D.knoten.get(g[0].von);
  zeichne(detailEl(), html`
    <div class="gruppe"><h2>Verbindung über ${g.length} ${T(g.length === 1 ? "Schritt" : "Schritte", "anzahl")}</h2>
      <p class="klein leise-text">Der Weg meidet stark vernetzte Sammelknoten, damit er etwas erklärt.</p></div>
    <div class="kette">
      <div class="nachbar">${typSym(k0.t)}<button class="linkknopf" type="button" data-fokus="${k0.id}">${k0.n}</button></div>
      ${g.map((x) => { const k = D.knoten.get(x.nach); return html`
        <div class="glied"><button class="linkknopf klein" type="button" data-kante-a="${x.e.s}" data-kante-b="${x.e.t}">↓ ${x.e.lab}, ${x.e.n} ${T(x.e.n === 1 ? "Beleg" : "Belege", "anzahl")}</button></div>
        <div class="nachbar">${typSym(k.t)}<button class="linkknopf" type="button" data-fokus="${k.id}">${k.n}</button></div>`; })}
    </div>`);
}

// ---------------------------------------------------------------- Auswahlfeld
function auswahlfeld(input, liste, gewaehlt) {
  let treffer = [], an = -1, timer;
  const zu = () => { liste.hidden = true; an = -1; };
  const zeigen = () => {
    if (!treffer.length) {
      zeichne(liste, html`<div class="leer klein" style="padding:6px 8px">Kein Treffer im Graph.</div>`);
    } else {
      zeichne(liste, treffer.map((k, i) => html`<button type="button" class="${i === an ? "an" : ""}" data-id="${k.id}">${typSym(k.t)}<span>${kurz(k.n, 44)}</span><span class="zahl zahlen">${k.d}</span></button>`));
    }
    liste.hidden = false;
  };
  const lokal = (q) => {
    const n = norm(q);
    const l = [];
    for (const k of D.knoten.values()) {
      const p = k.s.indexOf(n);
      if (p >= 0) l.push([p === 0 ? 0 : 1, -k.d, k]);
    }
    return l.sort((a, b) => a[0] - b[0] || a[1] - b[1]).slice(0, 12).map((x) => x[2]);
  };
  input.addEventListener("input", () => {
    const q = input.value.trim();
    clearTimeout(timer);
    if (q.length < 2) return zu();
    treffer = lokal(q); an = -1; zeigen();
    if (treffer.length < 3) {      // Nummern und Aliasse kennt nur der Server
      timer = setTimeout(async () => {
        const r = await api("entitaet_suche?q=" + encodeURIComponent(q)).catch(() => []);
        if (input.value.trim() !== q) return;
        const ids = new Set(treffer.map((k) => k.id));
        for (const x of r) if (!ids.has(x.id) && D.knoten.has(x.id)) treffer.push(D.knoten.get(x.id));
        zeigen();
      }, 200);
    }
  });
  input.addEventListener("keydown", (ev) => {
    if (liste.hidden) return;
    if (ev.key === "ArrowDown") { an = Math.min(treffer.length - 1, an + 1); zeigen(); ev.preventDefault(); }
    else if (ev.key === "ArrowUp") { an = Math.max(0, an - 1); zeigen(); ev.preventDefault(); }
    else if (ev.key === "Enter") { const k = treffer[Math.max(0, an)]; if (k) { ev.preventDefault(); zu(); gewaehlt(k, input); } }
    else if (ev.key === "Escape") { ev.stopPropagation(); zu(); }
  });
  liste.addEventListener("mousedown", (ev) => {     // mousedown kommt vor blur
    const b = ev.target.closest("button[data-id]");
    if (b) { ev.preventDefault(); zu(); gewaehlt(D.knoten.get(Number(b.dataset.id)), input); }
  });
  input.addEventListener("blur", () => setTimeout(zu, 120));
}

// ---------------------------------------------------------------- Seite
function geltend() {
  const zaehl = {};
  for (const k of D.knoten.values()) zaehl[k.t] = (zaehl[k.t] || 0) + 1;
  return zaehl;
}

// Zeit: Alles (Früheres eingeklappt) · Heute (nur Laufendes) · Stand am (Regler über die Jahre)
function zeitSteuerung() {
  const jahre = [...D.knoten.values()].map((k) => Number(jahr(k.zv))).filter((j) => j > 1950);
  if (!jahre.length) return "";
  const bis = new Date().getFullYear(), von = Math.max(Math.min(...jahre), bis - 40), jetzt = Number(Z.stand.slice(0, 4)) || bis;
  const knopf = (wert, text) => html`<button type="button" class="chip" data-zeit="${wert}" aria-pressed="${String(Z.zeit === wert)}"><span>${text}</span></button>`;
  return html`<div class="gruppe"><h3>Zeit</h3><div class="chips" id="gzeit">${knopf("alles", "Alles")}${knopf("heute", "Heute")}${knopf("stand", "Stand am …")}</div>
    ${Z.zeit === "stand" ? html`<label class="filterreihe klein">Mitte <b class="zahlen" id="gstandtext">${jetzt}</b>
      <input type="range" id="gstand" min="${von}" max="${bis}" step="1" value="${jetzt}" aria-label="Stichtag (Jahr)"></label>` : ""}
    <p class="klein leise-text">${Z.zeit === "alles" ? "Früheres steckt eingeklappt in «früher · N»." : Z.zeit === "heute" ? "Nur Laufendes und was bald endet." : "Nur, was zum Stichtag lief."}</p></div>`;
}

// Wem gehört's? Ein Knopf je Person mit eigenen Einträgen, dazu Gemeinsames und Einträge ohne Zuordnung
function personaChips() {
  const zahl = new Map(), alle = [...D.knoten.values()].filter((k) => k.id !== D.ich && !D.fam.has(k.id));
  if (!alle.some((k) => k.p)) return "";
  for (const k of alle) for (const pid of k.p || []) zahl.set(pid, (zahl.get(pid) || 0) + 1);
  const knopf = (wert, text, n) => html`<button type="button" class="chip" data-persona="${wert}" aria-pressed="${String(String(Z.persona) === String(wert))}"><span>${text}${n != null ? ` ${n}` : ""}</span></button>`;
  const personen = [D.ich, ...D.fam.keys()].filter((pid) => zahl.get(pid));
  return html`<div class="gruppe"><h3>Wem gehört's?</h3><div class="chips" id="gpersona">
    ${knopf("alle", "Alle")}
    ${personen.map((pid) => knopf(pid, pid === D.ich ? "Mir" : `${personName(pid)}${D.fam.get(pid) ? ` (${T(D.fam.get(pid).rolle)})` : ""}`, zahl.get(pid)))}
    ${knopf("gemeinsam", "Gemeinsam", alle.filter((k) => (k.p || []).length >= 2).length)}
    ${knopf("keine", "Niemand Bestimmtes", alle.filter((k) => k.p && !k.p.length).length)}</div></div>`;
}

function raster(main) {
  const zaehl = geltend();
  const jahr = new Date().getFullYear();
  zeichne(main, html`
    <div class="gseite${Z.voll ? " voll" : ""}">
      <aside class="grail" aria-label="Filter">
        <div class="gruppe">
          <h3>Finden</h3>
          <input type="search" id="gsuche" placeholder="Name oder Nummer …" autocomplete="off" aria-label="Im Graph suchen">
          <div class="vorschlaege"><div class="vorschlagliste" id="gliste" hidden></div></div>
        </div>
        <div class="gruppe">
          <h3>Landkarte</h3>
          <div class="filterreihe">
            <select id="gtop" aria-label="Höchstens so viele Knoten, ganz hineingezoomt" title="Ganz hineingezoomt erscheinen höchstens so viele Knoten">${[60, 120, 300, 800, 2600].map((n) => html`<option value="${n}" ${n === Z.top ? html`selected` : ""}>${n === 2600 ? "Alle Knoten" : tr`Bis ${n} Knoten`}</option>`)}</select>
            <button class="knopf" type="button" id="gkarte">Zeigen</button>
          </div>
        </div>
        <div class="gruppe">
          <h3>Typen</h3>
          <div class="chips" id="gtypen">${D.typen.map((t) => html`<button type="button" class="chip" data-typ="${t}" aria-pressed="${String(Z.typen.has(t))}">${typSym(t)}<span>${t} ${zaehl[t] || 0}</span></button>`)}</div>
          <p class="klein leise-text"><i class="ring" style="vertical-align:-1px"></i> roter Ring: überfällige Frist</p>
        </div>
        <div class="gruppe">
          <h3>Beziehungen</h3>
          <div class="chips" id="gfam">${D.familien.map((f, i) => html`<button type="button" class="chip" data-fam="${i}" aria-pressed="${String(Z.fam.has(i))}"><span>${f}</span></button>`)}</div>
        </div>
        <div id="gzeitbox">${zeitSteuerung()}</div>
        ${personaChips()}
        <div class="gruppe">
          <h3>Eingrenzen</h3>
          <label class="filterreihe klein">Aktiv seit
            <select id="gseit" aria-label="Aktiv seit"><option value="">immer</option>${[0, 1, 2, 3, 5].map((n) => html`<option value="${jahr - n}" ${String(jahr - n) === Z.seit ? html`selected` : ""}>${jahr - n}</option>`)}</select></label>
          <label class="schalter klein"><input type="checkbox" id="gfristen" ${Z.nurFristen ? html`checked` : ""}> Nur mit offenen Fristen</label>
          <label class="schalter klein"><input type="checkbox" id="gich" ${Z.ich ? html`checked` : ""}> Mich auch als Nachbar zeigen</label>

        </div>
        <div class="gruppe">
          <h3>Wie hängen zwei Dinge zusammen?</h3>
          <input type="search" id="pa" placeholder="Von …" autocomplete="off" aria-label="Von"><div class="vorschlaege"><div class="vorschlagliste" id="pal" hidden></div></div>
          <input type="search" id="pb" placeholder="Nach …" autocomplete="off" aria-label="Nach"><div class="vorschlaege"><div class="vorschlagliste" id="pbl" hidden></div></div>
          <p class="klein leise-text" id="pmeld"></p>
        </div>
      </aside>
      <div class="gflaeche">
        <div id="cy" aria-label="Knowledge Graph"></div>
        <div class="gwerkzeug" id="gbrot"></div>
        <div class="ginfo zahlen" id="ginfo"></div>
        <button class="knopf gzurueck" type="button" id="gzurueck" hidden>↑ Eine Stufe zurück</button>
        <div class="gzoom" id="gzoom" role="toolbar" aria-label="Zoom">
          <button type="button" data-zoom="rein" title="Hineinzoomen (+)" aria-label="Hineinzoomen"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M8 3v10M3 8h10"/></svg></button>
          <button type="button" data-zoom="fit" id="gprozent" class="zahlen prozent" title="Einpassen (0)" aria-label="Zoomstufe, klicken zum Einpassen">100 %</button>
          <button type="button" data-zoom="raus" title="Hinauszoomen (−)" aria-label="Hinauszoomen"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M3 8h10"/></svg></button>
          <span class="trenner" aria-hidden="true"></span>
          <button type="button" data-zoom="fit" title="Alles einpassen (0)" aria-label="Alles einpassen"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/></svg></button>
          <button type="button" data-zoom="voll" id="gvoll" aria-pressed="${String(Z.voll)}" title="Vollbild (F)" aria-label="Vollbild"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="12" height="10" rx="2"/><path d="M5.5 3v10M10.5 3v10" stroke-opacity=".45"/></svg></button>
        </div>
        <canvas class="gmini" id="gmini" title="Übersicht: klicken oder ziehen, um die Ansicht zu verschieben"></canvas>
      </div>
      <aside class="gdetail" id="detail" aria-label="Details"></aside>
    </div>`);
}

export async function seiteGraph(main, q, t) {
  zeichne(main, html`<div class="laden">Lade Graph …</div>`);
  await laden();
  if (!aktuell(t)) return;
  raster(main);
  durchlauf++; laeuft = false; wartend = null;
  aufbauen(document.getElementById("cy"));
  miniEinrichten(document.getElementById("gmini"));

  let e = Number(q.get("e")) || null;
  if (e && !D.knoten.has(e)) e = null;
  Z.kante = null;
  if (e) {
    const i = Z.stufen.indexOf(e);
    if (i >= 0 && !Z.pfad) Z.stufen.length = i + 1; else Z.stufen = [e];
    Z.pfad = null;
  } else if (!Z.pfad) Z.stufen = [];
  brotZeichnen();
  uebergang(null);
  detailZeichnen();

  const neuFiltern = () => { Z.kante = null; if (!laeuft) uebergang(null); detailZeichnen(); };
  auswahlfeld(document.getElementById("gsuche"), document.getElementById("gliste"), (k, i) => {
    i.value = "";
    if (k.id !== fokusId() || Z.pfad) { Z.sprung = true; geh(k.id); }
  });
  let pa = null, pb = null;
  const wegPruefen = () => {
    if (!pa || !pb) return;
    const m = document.getElementById("pmeld");
    if (pa.id === pb.id) { m.textContent = T("Bitte zwei verschiedene Einträge wählen."); return; }
    const g = wegSuchen(pa.id, pb.id);
    if (!g) { m.textContent = T("Keine Verbindung mit den aktuellen Filtern. Beziehungen wieder einschalten oder den eigenen Knoten zeigen."); return; }
    m.textContent = "";
    Z.pfad = g; Z.stufen = []; Z.kante = null;
    history.replaceState(null, "", "#/graph");
    brotZeichnen();
    uebergang(null);
    detailZeichnen();
  };
  auswahlfeld(document.getElementById("pa"), document.getElementById("pal"), (k, i) => { i.value = k.n; pa = k; wegPruefen(); });
  auswahlfeld(document.getElementById("pb"), document.getElementById("pbl"), (k, i) => { i.value = k.n; pb = k; wegPruefen(); });

  main.querySelector(".grail").addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.id === "gkarte") {
      Z.top = Number(document.getElementById("gtop").value);
      if (location.hash !== "#/graph") location.hash = "#/graph";
      else { Z.pfad = null; Z.stufen = []; brotZeichnen(); neuFiltern(); }
    } else if (b.dataset.typ) {
      const x = b.dataset.typ; Z.typen.has(x) ? Z.typen.delete(x) : Z.typen.add(x);
      b.setAttribute("aria-pressed", Z.typen.has(x));
      neuFiltern();
    } else if (b.dataset.fam != null) {
      const x = Number(b.dataset.fam); Z.fam.has(x) ? Z.fam.delete(x) : Z.fam.add(x);
      b.setAttribute("aria-pressed", Z.fam.has(x));
      neuFiltern();
    } else if (b.dataset.zeit) {
      Z.zeit = b.dataset.zeit;
      if (Z.zeit === "stand" && !Z.stand) Z.stand = `${new Date().getFullYear() - 3}-07-01`;
      zeichne(document.getElementById("gzeitbox"), zeitSteuerung());
      neuFiltern();
    } else if (b.dataset.persona != null) {
      Z.persona = b.dataset.persona;
      main.querySelectorAll("[data-persona]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.persona === Z.persona));
      neuFiltern();
    }
  });
  main.querySelector(".grail").addEventListener("input", (ev) => {        // Jahreszahl läuft beim Ziehen mit, gefiltert wird beim Loslassen
    if (ev.target.id === "gstand") document.getElementById("gstandtext").textContent = ev.target.value;
  });
  main.querySelector(".grail").addEventListener("change", (ev) => {
    const id = ev.target.id;
    if (id === "gseit") Z.seit = ev.target.value;
    else if (id === "gfristen") Z.nurFristen = ev.target.checked;
    else if (id === "gich") Z.ich = ev.target.checked;
    else if (id === "gstand") { Z.stand = `${ev.target.value}-07-01`; }
    else return;
    neuFiltern();
  });
  document.getElementById("gbrot").addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.id === "graus") rauszoomen();
  });

  document.getElementById("gzoom").addEventListener("click", (ev) => {
    const w = ev.target.closest("button")?.dataset.zoom;
    if (w === "rein") zoomUm(1.4);
    else if (w === "raus") zoomUm(1 / 1.4);
    else if (w === "fit") einpassen();
    else if (w === "voll") vollUmschalten();
  });
  document.getElementById("gzurueck").addEventListener("click", rauszoomen);

  detailEl().addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    const d = b.dataset;
    if (d.zuKnoten) geh(Number(d.zuKnoten));
    else if (d.fokus) { Z.sprung = true; geh(Number(d.fokus)); }
    else if (d.bereich != null && cy && fokusId() == null && !Z.pfad) { const n = cy.getElementById(`b${d.bereich}`); if (n.nonempty()) gruppeZeigen(n); }
    else if (d.pfad) dokOeffnen(d.pfad);
    else if (d.zeitSpeichern) zeitSpeichern(Number(d.zeitSpeichern), b.closest(".zk-form"));
    else if (d.zeitRegel) zeitSpeichern(Number(d.zeitRegel), null);
    else if (d.kanteA) kanteZeigen(Number(d.kanteA), Number(d.kanteB));
    else if ("details" in d) { Z.kante = null; hervorheben(); detailZeichnen(); }
  });

  // Capture: läuft vor dem globalen Esc, das die Dokument-Schublade schließt. Offene Schublade oder Eingabefeld gehen vor.
  const taste = (ev) => {
    if (document.getElementById("schublade").classList.contains("offen") || !document.getElementById("spot").hidden) return;
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName) || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (ev.key === "Escape") rauszoomen();
    else if (ev.key === "+" || ev.key === "=") zoomUm(1.4);
    else if (ev.key === "-" || ev.key === "_") zoomUm(1 / 1.4);
    else if (ev.key === "0") einpassen();
    else if (ev.key === "f" || ev.key === "F") vollUmschalten();
    else return;
    ev.preventDefault();
  };
  document.addEventListener("keydown", taste, true);

  const ende = () => { clearTimeout(labelTimer); document.removeEventListener("keydown", taste, true); durchlauf++; laeuft = false; hoverAn = null; mini.el = null; if (cy) { cy.destroy(); cy = null; } };
  ende.hash = hashGeaendert;     // Navigation innerhalb der Seite: Kamerafahrt statt Neuaufbau
  return ende;
}
