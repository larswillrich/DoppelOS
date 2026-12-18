// Für sprache_pruefen.mjs und finanzsprache_pruefen.mjs
/** Alle Vorlagen `…` einer Quelle mit ihrem Tag, auch verschachtelte. Kennt Zeichenketten, Kommentare und reguläre Ausdrücke. */
export function vorlagen(q) {
  const aus = [];
  const code = (i, bis) => {      // liest Code bis zur schliessenden Klammer, gibt die Position danach zurück
    let tiefe = 0, davor = "";
    while (i < q.length) {
      const c = q[i];
      if (c === "/" && q[i + 1] === "/") { i = q.indexOf("\n", i); if (i < 0) return q.length; continue; }
      if (c === "/" && q[i + 1] === "*") { i = q.indexOf("*/", i) + 2; continue; }
      if (c === '"' || c === "'") { let j = i + 1; while (q[j] !== c) j += q[j] === "\\" ? 2 : 1; i = j + 1; davor = c; continue; }
      if (c === "/" && /[(,=:[!&|?{};\n]|^$/.test(davor)) { let j = i + 1, kl = false; while (kl || q[j] !== "/") { if (q[j] === "\\") j++; else if (q[j] === "[") kl = true; else if (q[j] === "]") kl = false; j++; } i = j + 1; davor = "/"; continue; }
      if (c === "`") {
        const tag = q.slice(0, i).match(/([\w$]+)$/)?.[1] || "", start = i, teile = [];
        let stueck = ""; i++;
        while (q[i] !== "`") {
          if (q[i] === "\\") { stueck += q.slice(i, i + 2); i += 2; }
          else if (q[i] === "$" && q[i + 1] === "{") { teile.push(stueck); stueck = ""; i = code(i + 2, "}"); }
          else stueck += q[i++];
        }
        teile.push(stueck); i++; davor = "`";
        aus.push({ tag, teile, zeile: q.slice(0, start).split("\n").length });
        continue;
      }
      if (c === "{") tiefe++;
      if (c === "}") { if (!tiefe && bis) return i + 1; tiefe--; }
      if (!/\s/.test(c)) davor = c;
      i++;
    }
    return i;
  };
  code(0, "");
  return aus;
}
