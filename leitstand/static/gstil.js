// Darstellung der Graphen, gemeinsam für Lagebild und Graph-Seite. Liest die Farben aus den CSS-Tokens, damit Hell/Dunkel stimmt.
export const FORM = { Person: "ellipse", Organisation: "round-rectangle", Vertrag: "rectangle", Konto: "diamond", Objekt: "hexagon", Verfahren: "triangle", Projekt: "star" };

let registriert = false;
export function fcoseLaden() {
  if (registriert) return;
  try { cytoscape.use(cytoscapeFcose); } catch { /* das Plugin registriert sich teils selbst */ }
  registriert = true;
}

const FONT = '-apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif';
export const farbe = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const kurz = (s, n = 34) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

export function stil() {
  const tinte = farbe("--tinte"), seite = farbe("--seite"), kante = farbe("--kante"), krit = farbe("--krit"), akzent = farbe("--akzent"), leise = farbe("--tinte2");
  const s = [
    { selector: "node", style: {
      width: "data(g)", height: "data(g)", label: "data(label)", "font-size": 11, "font-family": FONT, "font-weight": 500, color: tinte, "text-valign": "bottom", "text-margin-y": 3,
      "text-outline-color": seite, "text-outline-width": 2, "text-wrap": "ellipsis", "text-max-width": 150, "min-zoomed-font-size": 7,
      "border-width": 2, "border-color": seite } },
    { selector: "edge", style: {
      width: "data(w)", "line-color": kante, "font-family": FONT, "curve-style": "straight", opacity: 0.75, "font-size": 10, color: leise,
      "text-outline-color": seite, "text-outline-width": 2, "text-rotation": "autorotate" } },
    { selector: "node.ueber", style: { "border-color": krit, "border-width": 4 } },
    { selector: "node:selected, node.gewaehlt", style: { "border-color": akzent, "border-width": 4, "font-weight": 700, "z-index": 20 } },
    { selector: "edge.nah", style: { label: "data(lab)", opacity: 1, "line-color": leise, "z-index": 10 } },
    { selector: "edge.gewaehlt", style: { "line-color": akzent, width: 3, label: "data(lab)", opacity: 1 } },
    { selector: ".dim", style: { opacity: 0.16, "text-opacity": 0.2 } },
    { selector: "edge.pfad", style: { "line-color": akzent, width: 3, label: "data(lab)", opacity: 1 } },
    { selector: "node.ziel", style: {
      shape: "round-rectangle", width: "label", height: 30, padding: 12, "background-color": farbe("--flaeche"), "border-color": akzent, "border-width": 2,
      "text-valign": "center", "text-margin-y": 0, "font-size": 13, "font-weight": 700, "text-outline-width": 0, "text-max-width": 220 } },
    { selector: "edge.zielkante", style: { "line-style": "dashed", opacity: 0.55 } },
    { selector: "node.fokus", style: { "border-color": akzent, "border-width": 4, "font-size": 14, "font-weight": 700, "z-index": 20, "text-max-width": 260 } },
    { selector: "node.eltern", style: { "border-color": tinte, "border-width": 2, "border-style": "dashed" } },
    { selector: "node.famlabel", style: { "background-opacity": 0, "border-width": 0, "text-valign": "center", "text-margin-y": 0, "font-size": 13, "font-weight": 600, color: leise, events: "no", "min-zoomed-font-size": 3, "text-wrap": "none" } },
    { selector: "node.dok", style: { shape: "round-tag", "background-color": farbe("--achse"), "border-color": tinte, "border-width": 1 } },
    { selector: "edge.quer", style: { opacity: 0.28, width: 0.7 } },
    { selector: "edge.dokkante", style: { "line-style": "dashed", opacity: 0.5, events: "no" } },
    // Landkarte als Baum (graphseite.js planKarte): Bereiche und Unterkategorien in ihrer Farbe, Äste vom Zentrum nach außen
    { selector: "node.bereich", style: { "background-color": "data(farbe)", shape: "ellipse", "border-width": 4, "border-color": seite, "z-index": 30 } },
    { selector: "node.unter", style: { "background-color": "data(farbe)", shape: "ellipse", "border-width": 2.5, "border-color": seite, "z-index": 25 } },
    { selector: "node.rechts", style: { "text-halign": "right", "text-valign": "center" } },
    { selector: "node.links", style: { "text-halign": "left", "text-valign": "center" } },
    { selector: "node.oben", style: { "text-valign": "top" } },
    { selector: "edge.ast", style: { "line-color": "data(farbe)", width: "data(w)", opacity: 0.55, "curve-style": "straight", events: "no" } },
    { selector: "edge.zweig", style: { "line-color": "data(farbe)", width: 0.9, opacity: 0.35, events: "no" } },
    // Querverbindungen (graphseite.js planKarte): Bänder zwischen Gruppen und einzelne Beziehungen, im Bogen durch die Mitte
    { selector: "edge.band", style: { "curve-style": "unbundled-bezier", "control-point-distances": "data(cpd)", "control-point-weights": "data(cpw)",
      "line-color": leise, opacity: 0.16, width: "data(w)", "line-cap": "round", "z-index": 1 } },
    { selector: "edge.quer2", style: { "curve-style": "unbundled-bezier", "control-point-distances": "data(cpd)", "control-point-weights": "data(cpw)",
      "line-color": leise, opacity: 0.3, width: "mapData(n, 1, 20, 0.6, 2.5)" } },
    { selector: "edge.band.bandan, edge.band.gewaehlt", style: { "line-color": akzent, opacity: 0.55, width: "data(w)", label: "", "z-index": 20 } },
    { selector: "node.ich", style: { "border-color": akzent, "border-width": 5, "text-valign": "bottom", "z-index": 40,
      "underlay-color": akzent, "underlay-opacity": 0.12, "underlay-padding": 22, "underlay-shape": "ellipse" } },
    { selector: "edge.ichkante", style: { "line-color": akzent, opacity: 0.22, width: "mapData(n, 1, 60, 0.6, 3.5)" } },
    { selector: "node.fokus", style: { "underlay-color": akzent, "underlay-opacity": 0.14, "underlay-padding": 12, "underlay-shape": "ellipse" } },
    // Beschriftung nur, wo Platz ist; mehr beim Hineinzoomen (graphseite.js labelsNachZoom)
    { selector: "node.stumm", style: { label: "" } },
    { selector: "edge.ohnelab", style: { label: "" } },
    // Maus über einem Knoten: er und seine Nachbarn bleiben, der Rest tritt zurück
    // Ehemaliges (zeit.py) tritt zurück, Firmengruppen (gruppen.py) mit doppeltem Rand
    { selector: "node.ehemalig", style: { opacity: 0.42, "text-opacity": 0.75 } },
    { selector: "node.konzern", style: { "border-width": 5, "border-style": "double", "border-color": tinte } },
    { selector: ".hdim", style: { opacity: 0.1, "text-opacity": 0.1 } },
    { selector: "node.hnah", style: { label: "data(label)", "text-opacity": 1, "z-index": 30, "min-zoomed-font-size": 0 } },
    { selector: "edge.hnah", style: { opacity: 1, "line-color": akzent, "z-index": 25 } },
    { selector: "edge.hlab", style: { label: "data(lab)", "min-zoomed-font-size": 0 } },
    { selector: "node.hpunkt", style: { "underlay-color": akzent, "underlay-opacity": 0.22, "underlay-padding": 9, "underlay-shape": "ellipse", "font-weight": 700 } },
    // Detail nach Zoom (graphseite.js detailNachZoom): nach den Hover-Regeln, damit Ausgedünntes auch beim Hover leise bleibt
    { selector: ".weg", style: { display: "none" } },
    { selector: "node.weg.hnah", style: { display: "element" } },
    // Früheres (zeit.py) eingeklappt hinter «früher · N»; beim Hover kurz sichtbar
    { selector: "node.frueher", style: { shape: "round-rectangle", "background-color": farbe("--achse"), "border-width": 0, width: 26, height: 18,
      color: leise, "font-style": "italic", "font-weight": 500 } },
    { selector: "node.frueher.offen", style: { "background-color": farbe("--leise") } },
    { selector: ".zu", style: { display: "none" } },
    { selector: "node.zu.hnah", style: { display: "element" } },
    { selector: "node.ehemalig.hnah, node.ehemalig.hpunkt", style: { opacity: 0.9 } },
    { selector: "edge.weg.hnah", style: { display: "element" } },
    { selector: "edge.ichstufe", style: { "line-color": akzent, opacity: 0.75, width: "mapData(n, 1, 80, 2.5, 9)", label: "data(lab)", "z-index": 15 } },
    { selector: "node.gross", style: { "border-color": farbe("--tinte2"), "border-width": 3, "z-index": 22 } },
    { selector: "node.hub", style: { "border-color": farbe("--tinte2"), "border-width": 3, "z-index": 18 } },
    { selector: "edge.hubkante", style: { "line-color": leise, opacity: 0.85, width: "mapData(n, 1, 40, 2, 7)", "z-index": 12 } },
    { selector: "edge.zusammen", style: { "line-style": "dashed", "line-dash-pattern": [6, 4] } },
    { selector: "edge.verdeckt", style: { display: "none" } },
    { selector: "edge.verdeckt.hnah", style: { display: "element", "line-color": akzent, opacity: 0.5 } },
    { selector: "node.punkt", style: { width: 6, height: 6, label: "", "border-width": 0, opacity: 0.45, "underlay-opacity": 0 } },
  ];
  // Deine engste Familie (graphseite.js planStufe/planKarte): Rolle an der Linie zu dir, Linien untereinander leiser
  const familie = "#f06595";
  s.push(
    { selector: "node.kern", style: { "border-color": familie, "border-width": 4 } },
    { selector: "edge.familienkante", style: { "line-color": familie, opacity: 0.9, width: 9, label: "data(lab)", "font-weight": 650, color: tinte, "z-index": 26,
      "line-style": "solid", "curve-style": "straight" } },
    { selector: "edge.familienkante.innen", style: { width: 4, opacity: 0.5, label: "" } },
    { selector: "edge.familienkante.dezent", style: { width: 3.5, opacity: 0.6 } },
    // Weitere Familie (graph.erweiterte_familie): zweiter Kreis, dünner angebunden, Verstorbene gestrichelt
    { selector: "node.weitere", style: { "border-color": familie, "border-width": 2.5 } },
    { selector: "node.weitere.verstorben", style: { "border-style": "dashed", opacity: 0.8 } },
    { selector: "edge.familienkante.weiter", style: { width: 4, opacity: 0.75, "font-weight": 600 } },
    { selector: "edge.familienkante.hlab, edge.familienkante.innen.hlab", style: { label: "data(lab)" } },
    { selector: "edge.familienkante.hdim", style: { opacity: 0.1, "text-opacity": 0.1 } },
  );
  for (const [t, f] of Object.entries(FORM)) s.push({ selector: `node[t = "${t}"]`, style: { shape: f, "background-color": farbe(`--t-${t}`) } });
  return s;
}
