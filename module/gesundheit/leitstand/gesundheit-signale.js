// Signalnetz: Gerät → Basissignal → Ergebnis. Auswählen hebt den ganzen Weg hervor und erklärt, was die Kombination bringt.
// Inhalte: /api/gesundheit/signale (gesundheitssignale.py), der Stand kommt aus den Werten der Gesundheitsseite.
import { html, zeichne } from "/app.js";
import { TAG, tag, tMs, zahl, gwert, wertText, marke } from "./gesundheit-basis.js";
import { T, tr } from "/sprache.js";

const WEGE = { apple: "kommt über Apple Health", withings: "steht nur in der Withings-App", labor: "kommt mit dem Laborbericht", hand: "trägst du von Hand ein" };
const STAND = { da: ["✓", "aktuell"], alt: ["!", "veraltet"], ohne: ["–", "noch keine Daten"] };
const SPALTEN = [["geraete", "Gerät"], ["signale", "Basissignal"], ["ergebnisse", "Ergebnis"]];
const zeichen = (s) => html`<i class="gn-z ${s}" aria-hidden="true">${STAND[s][0]}</i>`;

export function signalnetz(el, netz, d, plan) {
  if (!netz) { el.remove(); return { ende() {} }; }
  const geraet = Object.fromEntries(d.geraete.map((g) => [g.key, g])), labor = Object.fromEntries(d.messgroessen.map((g) => [g.key, g]));
  const eintraege = Object.values(d.eintraege).flat().filter((e) => e.von), heute = tMs(d.heute);
  const offenerKauf = new Set(plan.punkte.filter((p) => !p.erledigt).map((p) => p.schluessel));

  // ---- Werte und Stand
  const wert = (w) => {
    const art = w[0], k = w.slice(2), leer = { name: k === "rr_sys" ? "Blutdruck" : netz.namen[w] };
    if (art === "g") {
      const g = geraet[k];
      if (!g) return leer;
      const hoch = k === "rr_sys" && (g.letzter_wert >= g.grenze || geraet.rr_dia?.letzter_wert >= geraet.rr_dia?.grenze);
      return k === "rr_sys" ? { ...leer, text: `${zahl(g.letzter_wert)}/${zahl(geraet.rr_dia?.letzter_wert)} mmHg`, zeit: g.letzte, reihe: "druck", marke: hoch ? "hoch" : "" } : { ...leer, text: gwert(g, g.letzter_wert), zeit: g.letzte, reihe: k };
    }
    if (art === "l") {
      const g = labor[k];
      return g ? { ...leer, text: wertText(g.letzter), marke: g.letzter.markierung, zeit: g.letzter.zeit, reihe: new Set(g.werte.filter((x) => x.wert != null).map((x) => x.zeit.slice(0, 10))).size > 1 ? `l:${k}` : null } : leer;
    }
    const e = eintraege.filter((x) => (art === "e" ? x.daten?.art === k : x.titel.startsWith(k))).sort((a, b) => b.von.localeCompare(a.von))[0];
    return e ? { ...leer, text: e.status || "erfasst", zeit: e.von } : leer;
  };
  const standVon = (zeit, frist) => (!zeit ? "ohne" : heute - tMs(zeit) <= frist * TAG ? "da" : "alt");
  const N = {};
  for (const s of netz.signale) {
    const frist = s.frist || 90, werte = (s.werte || []).map(wert), zeiten = werte.map((w) => w.zeit).filter(Boolean).sort();
    for (const w of werte) w.stand = standVon(w.zeit, frist);
    N[s.schluessel] = { ...s, art: "signale", messwerte: werte, zuletzt: zeiten.at(-1), stand: standVon(zeiten.at(-1), frist) };
  }
  for (const g of netz.geraete) N[g.schluessel] = { ...g, art: "geraete", fehlt: offenerKauf.has(g.plan) };
  for (const e of netz.ergebnisse) {
    const st = e.haupt.map((k) => N[k].stand), da = st.filter((x) => x === "da").length;
    N[e.schluessel] = { ...e, dazu: e.dazu || [], art: "ergebnisse", stand: da === st.length ? "da" : st.every((x) => x === "ohne") ? "ohne" : "alt",
      lage: da === st.length ? "Grundlage aktuell" : da ? tr`${da} von ${st.length} Hauptsignalen aktuell` : st.every((x) => x === "ohne") ? "noch keine Grundlage" : "Grundlage veraltet" };
  }
  const kanten = [...netz.signale.flatMap((s) => Object.keys(s.geraete).map((g) => ({ a: g, b: s.schluessel, haupt: true, stand: s.geraete[g] === "withings" ? "ohne" : N[s.schluessel].stand }))),
    ...netz.ergebnisse.flatMap((e) => [...e.haupt.map((s) => [s, true]), ...(e.dazu || []).map((s) => [s, false])].map(([s, haupt]) => ({ a: s, b: e.schluessel, haupt, stand: N[s].stand })))];
  for (const k of kanten) if (N[k.a].art === "geraete" && N[k.a].fehlt) k.stand = "ohne";      // noch nicht gekauft: alte Werte stammen von einem anderen Gerät

  // ---- Reihenfolge: jeder Knoten rückt in die Nähe seiner Verbindungen, das hält die Linien lesbar
  const folge = Object.fromEntries(SPALTEN.map(([k]) => [k, netz[k].map((x) => x.schluessel)]));
  const platz = () => Object.fromEntries(Object.values(folge).flatMap((ks) => ks.map((k, i) => [k, (i + 0.5) / ks.length])));
  for (let i = 0; i < 12; i++) for (const sp of ["ergebnisse", "signale"]) {
    const p = platz(), mitte = (k) => { const ns = kanten.filter((x) => x.a === k || x.b === k).map((x) => [p[x.a === k ? x.b : x.a], x.haupt ? 3 : 1]); return ns.reduce((s, [y, g]) => s + y * g, 0) / ns.reduce((s, [, g]) => s + g, 0); };
    folge[sp] = folge[sp].map((k) => [k, mitte(k)]).sort((x, y) => x[1] - y[1]).map(([k]) => k);
  }

  // ---- Aufbau
  let wahl = netz.ergebnisse[0].schluessel, spalte = "ergebnisse";
  const weg = (k) => {
    const an = new Set([k]), linien = new Set(), dazu = (f, zu) => kanten.forEach((x, i) => { if (f(x)) { linien.add(i); an.add(x[zu]); } });
    if (N[k].art !== "ergebnisse") { const von = N[k].art === "geraete" ? (dazu((x) => x.a === k, "b"), [...an].filter((x) => x !== k)) : [k]; dazu((x) => von.includes(x.a), "b"); }
    if (N[k].art !== "geraete") { const zu = N[k].art === "ergebnisse" ? (dazu((x) => x.b === k, "a"), [...an].filter((x) => x !== k)) : [k]; dazu((x) => zu.includes(x.b), "a"); }
    return { an, linien };
  };
  const unter = (n) => n.art === "geraete" ? (n.fehlt ? "noch nicht gekauft" : n.hinweis) : n.art === "ergebnisse" ? n.lage : null;
  const knoten = (k) => {
    const n = N[k], w = n.messwerte?.find((x) => x.text && x.zeit === n.zuletzt);
    return html`<button type="button" class="gn-k ${n.art} ${n.fehlt ? "fehlt" : ""}" data-knoten="${k}" aria-pressed="false">${n.stand ? zeichen(n.stand) : ""}<span class="gn-t"><b>${n.titel}</b>${unter(n) ? html`<span>${unter(n)}</span>` : ""}</span>${n.art === "signale" ? html`<span class="gn-w zahlen">${w ? (n.stand === "da" && w.text.length < 15 ? html`${marke(w.marke)} ${w.text}` : tag(n.zuletzt).slice(-4)) : ""}<span class="nur-vorlesen">, ${STAND[n.stand][1]}</span></span>` : ""}</button>`;
  };
  const zahlStand = (s) => netz.signale.filter((x) => N[x.schluessel].stand === s).length;
  zeichne(el, html`<div class="panelkopf"><h2>Vom Signal zum Ergebnis</h2><span class="gn-legende klein"><span>Stand der Daten:</span>${Object.entries(STAND).map(([k, [, t]]) => html`<span>${zeichen(k)} ${zahlStand(k)} ${t}</span>`)}<span><i class="gn-l dick"></i> Hauptsignal</span><span><i class="gn-l"></i> ergänzt</span></span></div>
    <p class="leise-text klein gn-hilfe">Wähle ein Gerät, ein Signal oder ein Ergebnis. Der Weg dazwischen leuchtet auf: grün fliessend sind die Daten aktuell, orange veraltet, gepunktet fehlen sie noch.</p>
    <div class="gs-seg gn-wechsel" role="group" aria-label="Spalte">${SPALTEN.map(([k, t]) => html`<button type="button" data-spalte="${k}">${{ geraete: "Geräte", signale: "Signale", ergebnisse: "Ergebnisse" }[k]}</button>`)}</div>
    <div class="gn"><div class="gn-netz"><svg aria-hidden="true">${kanten.map((x, i) => html`<path data-i="${i}" class="${x.haupt ? "haupt" : ""} ${x.stand}"/>`)}</svg>
      ${SPALTEN.map(([k, t]) => html`<div class="gn-spalte" data-in="${k}"><h3>${t}</h3><div>${folge[k].map(knoten)}</div></div>`)}</div>
      <aside class="gn-detail" aria-live="polite"></aside></div>`);
  const netzEl = el.querySelector(".gn-netz"), svg = netzEl.querySelector("svg"), detail = el.querySelector(".gn-detail"), pfade = [...svg.querySelectorAll("path")];
  const knopf = Object.fromEntries([...el.querySelectorAll("[data-knoten]")].map((b) => [b.dataset.knoten, b]));

  const legen = () => {
    const r = netzEl.getBoundingClientRect();
    if (!svg.getClientRects().length) return;      // schmale Ansicht zeigt nur eine Spalte, ohne Linien
    svg.setAttribute("viewBox", `0 0 ${r.width} ${r.height}`);
    const ort = Object.fromEntries(Object.entries(knopf).map(([k, b]) => { const q = b.getBoundingClientRect(); return [k, { l: q.left - r.left, r: q.right - r.left, y: q.top - r.top + q.height / 2 }]; }));
    kanten.forEach((x, i) => { const a = ort[x.a], b = ort[x.b], m = (b.l - a.r) / 2; pfade[i].setAttribute("d", `M${a.r} ${a.y}C${a.r + m} ${a.y} ${b.l - m} ${b.y} ${b.l} ${b.y}`); });
  };
  const leuchten = (k) => {
    const w = weg(k);
    for (const [s, b] of Object.entries(knopf)) { b.classList.toggle("an", w.an.has(s)); b.classList.toggle("aus", !w.an.has(s)); }
    pfade.forEach((p, i) => { p.classList.toggle("an", w.linien.has(i)); });
  };

  // ---- Erklärung
  const chip = (k, zusatz) => html`<button type="button" class="gn-chip" data-knoten="${k}">${N[k].stand ? zeichen(N[k].stand) : ""}<span><b>${N[k].titel}</b>${zusatz ? html`<span class="klein">${zusatz}</span>` : ""}</span></button>`;
  const standText = (n) => (n.zuletzt ? `${T(STAND[n.stand][1])}, ${tag(n.zuletzt)}` : STAND[n.stand][1]);
  const erklaeren = () => {
    const n = N[wahl];
    const rolle = (e) => (e.haupt.includes(wahl) ? "Hauptsignal" : "ergänzt");
    const kopf = html`<span class="klein leise-text">${SPALTEN.find(([k]) => k === n.art)[1]}</span><h3 class="gn-titel">${n.titel}</h3>`;
    if (n.art === "ergebnisse") zeichne(detail, html`${kopf}<p class="gn-lage">${zeichen(n.stand)} ${n.lage}</p>
      <h4>${n.haupt.length + n.dazu.length > 1 ? "Was die Kombination zeigt" : "Was das zeigt"}</h4><p>${n.kombination}</p>
      <h4>${n.haupt.length > 1 ? "Hauptsignale" : "Hauptsignal"}</h4><div class="gn-chips">${n.haupt.map((k) => chip(k, standText(N[k])))}</div>
      ${n.dazu.length ? html`<h4>Schärfen das Bild</h4><div class="gn-chips">${n.dazu.map((k) => chip(k, standText(N[k])))}</div>` : ""}
      ${n.grenze ? html`<h4>Was offen bleibt</h4><p>${n.grenze}</p>` : ""}`);
    else if (n.art === "signale") {
      const es = netz.ergebnisse.filter((e) => [...e.haupt, ...(e.dazu || [])].includes(wahl)).sort((a, b) => b.haupt.includes(wahl) - a.haupt.includes(wahl));
      zeichne(detail, html`${kopf}<p class="gn-lage">${zeichen(n.stand)} ${standText(n)}</p><p>${n.warum}</p>
        ${n.messwerte.length || n.ohne_import ? html`<h4>Letzte Werte</h4><div class="gn-werte">${n.messwerte.map((w) => { const innen = html`<span>${w.name}</span><b class="zahlen">${w.text || "–"} ${marke(w.marke)}</b><span class="klein leise-text zahlen">${w.zeit ? html`${tag(w.zeit)}${w.stand === "alt" ? ", veraltet" : ""}` : "noch nie gemessen"}</span>`; return w.reihe ? html`<button type="button" data-reihe="${w.reihe}" title="Verlauf zeigen">${innen}</button>` : html`<div>${innen}</div>`; })}
          ${(n.ohne_import || []).map((t) => html`<div><span>${t}</span><b>–</b><span class="klein leise-text">noch nicht auf der Seite</span></div>`)}</div>` : ""}
        <h4>Aufgenommen mit</h4><div class="gn-chips">${Object.entries(n.geraete).map(([g, w]) => chip(g, `${N[g].fehlt ? T("noch nicht gekauft, ") : ""}${T(WEGE[w])}`))}</div>
        <h4>Führt zu ${es.length === 1 ? "einem Ergebnis" : tr`${es.length} Ergebnissen`}</h4><div class="gn-chips">${es.map((e) => chip(e.schluessel, rolle(e)))}</div>`);
    } else {
      const ss = netz.signale.filter((s) => s.geraete[wahl]), es = netz.ergebnisse.filter((e) => e.haupt.some((k) => ss.some((s) => s.schluessel === k)));
      zeichne(detail, html`${kopf}<p>${n.hinweis}${n.fehlt ? ". Noch nicht gekauft, steht in deinem Plan." : "."}</p>
        <h4>Liefert ${ss.length === 1 ? "ein Signal" : tr`${ss.length} Signale`}</h4><div class="gn-chips">${ss.map((s) => chip(s.schluessel, WEGE[s.geraete[wahl]]))}</div>
        ${es.length ? html`<h4>Trägt als Hauptsignal bei zu</h4><div class="gn-chips">${es.map((e) => chip(e.schluessel, N[e.schluessel].lage))}</div>` : ""}`);
    }
    detail.scrollTop = 0;
  };
  const spalteZeigen = (k) => { spalte = k; netzEl.dataset.spalte = k; el.querySelectorAll("[data-spalte]").forEach((b) => b.tagName === "BUTTON" && b.setAttribute("aria-pressed", String(b.dataset.spalte === k))); };
  const waehlen = (k) => {
    wahl = k;
    for (const [s, b] of Object.entries(knopf)) b.setAttribute("aria-pressed", String(s === k));
    leuchten(k); erklaeren();
    if (N[k].art !== spalte) spalteZeigen(N[k].art);
  };
  el.addEventListener("click", (ev) => {
    const s = ev.target.closest("button[data-spalte]"), b = ev.target.closest("[data-knoten]");
    if (s) spalteZeigen(s.dataset.spalte);
    if (!b) return;
    const ausDetail = detail.contains(b);
    waehlen(b.dataset.knoten);
    if (ausDetail) knopf[wahl].focus({ preventScroll: true });
  });
  if (matchMedia("(hover: hover)").matches) {
    netzEl.addEventListener("mouseover", (ev) => { const b = ev.target.closest("[data-knoten]"); if (b) leuchten(b.dataset.knoten); });
    netzEl.addEventListener("mouseleave", () => leuchten(wahl));
  }
  spalteZeigen(spalte);
  waehlen(wahl);
  const beob = new ResizeObserver(legen);
  beob.observe(netzEl);
  return { ende: () => beob.disconnect() };
}
