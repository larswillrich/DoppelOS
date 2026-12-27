// WhatsApp: Zustand der Brücke und Kopplung mit dem Handy. Daten: /api/whatsapp/status (module/whatsapp/bruecke.py), ohne Nachrichteninhalte.
import { api, post, html, zeichne, aktuell, datum, melde } from "/app.js";
import { T, tr, ZAHL } from "/sprache.js";

const ZUSTAND = {
  connected: ["Verbunden", "aktuell", "Neue Nachrichten kommen an, Claude kann lesen und nach Rückfrage senden."],
  connecting: ["Verbindet …", "bald", "Das dauert meist nur ein paar Sekunden."],
  pairing: ["Wartet auf die Kopplung", "bald", "Am Handy in WhatsApp: Einstellungen → Verknüpfte Geräte → Gerät hinzufügen, dann den Code scannen. Er erneuert sich von selbst."],
  abgelaufen: ["Code abgelaufen", "bald", "Fordere einen neuen Code an und scanne ihn mit dem Handy."],
  logged_out: ["Abgemeldet", "bald", "Das Handy hat dieses Gerät abgemeldet. Fordere einen neuen Code an und kopple es wieder."],
  outdated: ["Neue Version nötig", "bald", "WhatsApp nimmt diese Version der Brücke nicht mehr an. Neu koppeln hilft nicht, die Brücke braucht ein Update."],
  aus: ["Brücke läuft nicht", "bald", "DoppelOS startet sie von selbst neu, das kann eine Minute dauern."],
  fehlt: ["Nicht installiert", "ehemalig", "Den Befehl zum Installieren zeigen die Einstellungen unter «Dieser Computer»."],
};
const GETRENNT = ["Getrennt", "bald", "Die Brücke versucht es von selbst wieder."];
const NEU = { pairing: "", connected: "", connecting: "", outdated: "", aus: "", fehlt: "", abgelaufen: "Neuen Code anfordern", logged_out: "Neuen Code anfordern" };
const zahl = (n) => (n == null ? "–" : n.toLocaleString(ZAHL));

export default async function seiteWhatsapp(main, q, t) {
  zeichne(main, html`<div class="laden">Lade WhatsApp …</div>`);
  let bisher = "", uhr = 0;
  const zeigen = (d) => {
    const stand = JSON.stringify(d);
    if (stand === bisher) return;
    bisher = stand;
    const [name, art, text] = ZUSTAND[d.zustand] || GETRENNT;
    const knopf = NEU[d.zustand] ?? "Jetzt verbinden";
    zeichne(main, html`<div class="seite">
      <div class="seitenkopf"><h1>WhatsApp</h1><span class="leise-text">Verbindung für Claude, läuft im Hintergrund auf diesem Computer.</span></div>
      <section class="panel"><h2>Verbindung</h2>
        <div class="wa-stand" role="status"><span class="marke-pille ${art}">${T(name)}</span><span>${T(text)}</span></div>
        ${d.qr ? html`<img class="wa-qr" src="${d.qr}" alt="${T("QR-Code zum Koppeln")}">` : ""}
        ${knopf ? html`<div class="knopfreihe"><button class="knopf haupt" type="button" id="wa-neu">${T(knopf)}</button></div>` : ""}
      </section>
      <section class="panel"><h2>Gespeichert</h2>
        <p>${tr`${zahl(d.chats)} Chats mit ${zahl(d.nachrichten)} Nachrichten`}${d.neueste ? html` · ${tr`neueste ${datum(d.neueste)}, ${d.neueste.slice(11, 16)}`}` : ""}</p>
        <small class="leise-text">Die Nachrichten liegen unverschlüsselt nur auf diesem Computer. Zum Trennen das Gerät am Handy unter «Verknüpfte Geräte» abmelden.</small>
      </section></div>`);
    main.querySelector("#wa-neu")?.addEventListener("click", async (ev) => {
      ev.target.disabled = true;
      try { await post("whatsapp/verbinden", {}); } catch (e) { melde(e.message); }
      bisher = "";
    });
  };
  const runde = async () => {
    let d = null;
    try { d = await api("whatsapp/status"); } catch (e) { if (!bisher) throw e; }      // Leitstand startet gerade neu: beim nächsten Mal wieder
    if (!aktuell(t)) return;
    if (d) zeigen(d);
    uhr = setTimeout(runde, d?.zustand === "connected" ? 15000 : 2500);
  };
  await runde();
  return () => clearTimeout(uhr);
}
