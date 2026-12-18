// Läuft vor dem ersten Bild: setzt die Seitensprache. Auf Englisch bleibt der deutsche Kopf aus index.html verborgen, bis app.js ihn übersetzt hat.
try { if (localStorage.getItem("sprache") === "en") document.documentElement.lang = "en"; } catch { /* ohne Speicher bleibt es Deutsch */ }
