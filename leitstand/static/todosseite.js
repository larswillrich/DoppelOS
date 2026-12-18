// Eigene To-do-Liste (wissen/todos.py), getrennt von den To-dos aus Dokumenten unter Fristen.
// Jeder Punkt gehört Nora oder Claude; Claude schreibt Ergebnisse und Rückfragen über den MCP „wissen“ zurück.
import { html, zeichne, api, post, melde, aktuell, datum, zeitText } from "/app.js";
import { tr } from "/sprache.js";

const FILTER = [["", "Alle"], ["ich", "Ich"], ["claude", "Claude"]];
const zu = (t) => t.status === "erledigt" || t.status === "verworfen";
const werWahl = (wer) => html`<select name="wer" aria-label="Wer macht es?"><option value="ich" ${wer === "ich" ? html`selected` : ""}>Ich</option><option value="claude" ${wer === "claude" ? html`selected` : ""}>Claude</option></select>`;

const bearbeiten = (t) => html`<form class="todo-form" data-form="aendern" data-id="${t.id}">
  <input type="text" name="titel" value="${t.titel}" required aria-label="To-do">
  <textarea name="notiz" rows="3" placeholder="Notiz: Details, Links, was Claude wissen muss …" aria-label="Notiz">${t.notiz || ""}</textarea>
  <div class="todo-felder">${werWahl(t.wer)}<input type="date" name="faellig" value="${t.faellig || ""}" aria-label="Fällig am">
    <button class="knopf haupt" type="submit">Speichern</button><button class="knopf leise" type="button" data-was="abbrechen">Abbrechen</button></div>
</form>`;

const zeile = (t, offen) => html`<div class="frist todo" data-id="${t.id}">
  <div class="frist-zeit zahlen">${zu(t) ? zeitText({ status: t.status, datum: t.erledigt_am }) : zeitText({ status: "offen", datum: t.faellig, tage: t.tage })}</div>
  ${offen === t.id ? bearbeiten(t) : html`<div>
    <div class="frist-was">${t.titel}</div>
    ${t.notiz ? html`<div class="todo-text leise-text">${t.notiz}</div>` : ""}
    ${t.ergebnis ? html`<div class="todo-text todo-ergebnis"><b>${t.status === "rueckfrage" ? "Frage von Claude" : "Von Claude"}</b>${t.ergebnis}</div>` : ""}
    ${t.status === "rueckfrage" ? html`<form class="todo-felder" data-form="antworten" data-id="${t.id}"><input type="text" name="text" required placeholder="Antwort an Claude …" aria-label="Antwort an Claude"><button class="knopf" type="submit">Antworten</button></form>` : ""}
    <div class="meta"><span>${t.wer === "claude" ? "Claude" : "Ich"}</span><span class="zahlen">${tr`angelegt ${datum(t.erstellt)}`}</span></div>
  </div>
  <div class="frist-akt">${zu(t) ? html`<button class="knopf mini leise" type="button" data-was="offen">Wieder öffnen</button>` : html`
    <button class="knopf mini leise" type="button" data-was="wer">${t.wer === "claude" ? "Mache ich" : "An Claude"}</button>
    <button class="knopf mini leise" type="button" data-was="bearbeiten">Bearbeiten</button>
    <button class="knopf mini" type="button" data-was="erledigt" data-status="erledigt" title="Als erledigt markieren" aria-label="Als erledigt markieren">✓</button>
    <button class="knopf mini leise" type="button" data-was="verworfen" data-status="verworfen" title="Verwerfen, weil hinfällig" aria-label="Verwerfen, weil hinfällig">✕</button>`}</div>`}
</div>`;

export async function seiteTodos(main, _q, t) {
  zeichne(main, html`<div class="laden">Lade To-dos …</div>`);
  let todos = (await api("todos")).todos;
  if (!aktuell(t)) return;
  const z = { wer: "", bearbeitet: null, archivOffen: false };
  zeichne(main, html`<div class="seite" id="todos">
    <div class="seitenkopf"><h1>Meine To-dos</h1><span class="leise-text">Deine eigene Liste. Was Claude gehört, arbeitet eine Claude-Sitzung ab: Rechtsklick auf das Menüleisten-Symbol, dann „To-dos von Claude abarbeiten lassen“. Aufgaben aus Dokumenten stehen unter <a href="#/fristen?art=todo">Fristen</a>.</span></div>
    <section class="panel"><form class="todo-form" data-form="anlegen">
      <input type="text" name="titel" required placeholder="Was ist zu tun?" aria-label="To-do" autocomplete="off">
      <textarea name="notiz" rows="2" placeholder="Notiz: Details, Links, was Claude wissen muss …" aria-label="Notiz"></textarea>
      <div class="todo-felder">${werWahl("ich")}<input type="date" name="faellig" aria-label="Fällig am"><button class="knopf haupt" type="submit">Hinzufügen</button></div>
    </form></section>
    <div class="chips" id="todofilter"></div>
    <div id="todoliste" class="todo-liste"></div>
  </div>`);
  const seite = document.getElementById("todos"), ziel = document.getElementById("todoliste");

  const zeigen = () => {
    const passt = (x) => !z.wer || x.wer === z.wer;
    zeichne(document.getElementById("todofilter"), FILTER.map(([k, l]) => html`<button class="chip" type="button" data-wer="${k}" aria-pressed="${String(k === z.wer)}"><span>${l} <span class="zahlen">${todos.filter((x) => !zu(x) && (!k || x.wer === k)).length}</span></span></button>`));
    const l = todos.filter(passt), fragen = l.filter((x) => x.status === "rueckfrage"), offen = l.filter((x) => x.status === "offen"), fertig = l.filter(zu);
    zeichne(ziel, html`
      ${fragen.length ? html`<section class="panel"><h2>Claude braucht deine Antwort <span class="leise-text zahlen">${fragen.length}</span></h2><div>${fragen.map((x) => zeile(x, z.bearbeitet))}</div></section>` : ""}
      <section class="panel"><h2>Offen <span class="leise-text zahlen">${offen.length}</span></h2><div>${offen.length ? offen.map((x) => zeile(x, z.bearbeitet)) : html`<p class="leer">Nichts offen.</p>`}</div></section>
      ${fertig.length ? html`<section class="panel"><details ${z.archivOffen ? html`open` : ""}><summary>Abgeschlossen <span class="zahlen">${fertig.length}</span></summary>${fertig.map((x) => zeile(x, null))}</details></section>` : ""}`);
    const det = ziel.querySelector("details");
    if (det) det.ontoggle = () => { z.archivOffen = det.open; };
  };
  const laden = async () => { const d = await api("todos"); if (aktuell(t)) { todos = d.todos; zeigen(); } };
  const senden = async (daten) => {
    try { await post("todo", daten); } catch (e) { melde(tr`Nicht gespeichert: ${e.message}`); return false; }
    await laden().catch((e) => melde(e.message));
    return true;
  };

  seite.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target, was = f.dataset.form, knopf = f.querySelector("[type=submit]");
    const daten = { was, ...Object.fromEntries(new FormData(f)), ...(f.dataset.id ? { id: Number(f.dataset.id) } : {}) };
    knopf.disabled = true;
    const vorher = z.bearbeitet;
    if (was === "aendern") z.bearbeitet = null;
    const ok = await senden(daten);
    knopf.disabled = false;
    if (!ok) z.bearbeitet = vorher;
    else if (was === "anlegen") { f.reset(); f.elements.titel.focus(); }
  });
  seite.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-was], button[data-wer]");
    if (!b) return;
    if (b.dataset.wer != null) { z.wer = b.dataset.wer; zeigen(); return; }
    const id = Number(b.closest(".todo").dataset.id), was = b.dataset.was, x = todos.find((y) => y.id === id);
    if (was === "bearbeiten" || was === "abbrechen") {
      z.bearbeitet = was === "bearbeiten" ? id : null;
      zeigen();
      ziel.querySelector("[data-form=aendern] input")?.focus();
    } else if (was === "wer") await senden({ was: "aendern", id, wer: x.wer === "claude" ? "ich" : "claude", ...(x.status === "rueckfrage" ? { status: "offen" } : {}) });
    else if (await senden({ was: "aendern", id, status: was }) && was !== "offen")
      melde(was === "erledigt" ? "Als erledigt markiert." : "Verworfen.", () => senden({ was: "aendern", id, status: x.status }));
  });
  zeigen();

  // Claude ändert die Liste nebenher: beim Zurückkehren neu laden, ausser hier wird gerade getippt
  const frisch = () => { if (!document.hidden && !z.bearbeitet && ![...ziel.querySelectorAll("input")].some((i) => i.value)) laden().catch(() => {}); };
  addEventListener("focus", frisch);
  return () => removeEventListener("focus", frisch);
}
