"""Neue Installation einrichten: Ordner und Grunddateien der Ablage anlegen, Programme und Zugänge prüfen, Wissensdatenbank umziehen.

Angelegt wird nur, was fehlt; Vorhandenes bleibt unverändert. Aufgerufen vom Leitstand (#/einstellungen). Vorlagen: vorlagen/.
"""
import json, os, shutil, sqlite3, urllib.request

import mcp_liste
import module as M
import pakete

from pfade import ARCHIV, E, INBOX, REPO

VORLAGEN = os.path.join(REPO, "vorlagen")
STRUKTUR = pakete.ablage_vorlage()     # Unterordner der vorgeschlagenen Bereiche (pakete/ablage/vorlage.json); eigene Bereiche: nur Posteingang und Archiv
ANWEISUNGEN = ".claude/CLAUDE.md"      # Claude Code liest sie dort genauso; eine CLAUDE.md direkt im Ablageordner gilt weiterhin
PFADE = ["/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")]


def _programm(name):
    return shutil.which(name) or next((p for d in PFADE if os.access(p := os.path.join(d, name), os.X_OK)), None)


def _ordner(e):
    """Ordner, die eine Ablage braucht. Einen Bereich, der schon Unterordner hat, lässt die Einrichtung in Ruhe."""
    a, wurzel = e["ablage"], E.voll(e["ablage"]["ordner"])
    soll = [a["eingang"], *a["eingaenge"], "_System/Scan-Sortierer", "_System/Ziele", "_System/Wissen", "_System/Leitstand", "_System/Mail"]
    for b in a["bereiche"]:
        soll.append(b)
        try:
            with os.scandir(os.path.join(wurzel, b)) as inhalt:
                hat = any(x.is_dir() and not x.name.startswith(".") for x in inhalt)
        except OSError:
            hat = False
        if not hat:
            soll += [f"{b}/{x}" for x in [INBOX, *STRUKTUR.get(b, []), ARCHIV]]
    return soll


def _mcp(e):
    """Neue .mcp.json: «wissen», dazu «finanzen», wenn der Finanzabgleich an ist. Weitere schaltet man in den Einstellungen dazu."""
    mit = ["wissen"] + (["finanzen"] if M.ist_an("finanzen", e) and e["schritte"]["finanzen"] and "finanzen" in mcp_liste.EIGENE else [])
    s = {n: mcp_liste.eintrag(n) for n in mit}
    return json.dumps({"mcpServers": s}, ensure_ascii=False, indent=2) + "\n"


def _vorlage(name, e):
    a, (voller, ruf, _) = e["ablage"], E.person(e)
    with open(os.path.join(VORLAGEN, name), encoding="utf-8") as f:
        text = f.read()
    for k, v in {"NAME": voller, "RUFNAME": ruf, "REPO": E.kurz(REPO), "APP": e["app"]["name"], "BEREICH": a["bereiche"][0],
                 "BEREICHE": " oder ".join(f"`{b}/`" for b in a["bereiche"]),
                 "EINGAENGE": ", ".join(f"`{x}/`" for x in [a["eingang"], *a["eingaenge"]])}.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def _dateien(e):
    return {"_System/Scan-Sortierer/Ablage-Regeln.md": lambda: _vorlage("Ablage-Regeln.md", e),
            "_System/Ziele/Ziele.md": lambda: _vorlage("Ziele.md", e),
            "_System/Leitstand/ziele_zuordnung.json": lambda: "[]\n",
            ANWEISUNGEN: lambda: _vorlage("CLAUDE.md", e),
            ".mcp.json": lambda: _mcp(e)}


def fehlt(e):
    wurzel = E.voll(e["ablage"]["ordner"])
    return [x for x in dict.fromkeys(_ordner(e)) if not os.path.isdir(os.path.join(wurzel, x))] + \
        [x for x in _dateien(e) if not os.path.lexists(os.path.join(wurzel, x))
         and not (x == ANWEISUNGEN and os.path.lexists(os.path.join(wurzel, "CLAUDE.md")))]


def anlegen(e):
    """Fehlende Ordner und Grunddateien anlegen. Liefert, was neu ist."""
    wurzel = E.voll(e["ablage"]["ordner"])
    if not os.path.isdir(os.path.dirname(wurzel)):
        raise E.Datenfehler(f"Der übergeordnete Ordner fehlt: {E.kurz(os.path.dirname(wurzel))}")
    neu, dateien = fehlt(e), _dateien(e)
    try:
        for x in neu:
            ziel = os.path.join(wurzel, x)
            if x in dateien:
                os.makedirs(os.path.dirname(ziel), exist_ok=True)
                with open(ziel, "x", encoding="utf-8") as f:
                    f.write(dateien[x]())
            else:
                os.makedirs(ziel, exist_ok=True)
        for _, f in M.haken("anlegen", e):        # Grunddateien der Module, z.B. .env der Finanz-App
            neu += f(e)
        return neu
    except OSError as x:
        raise E.Datenfehler(f"Nicht angelegt: {x.strerror} ({E.kurz(x.filename or wurzel)})") from None


def wissen_umziehen(alt, neu):
    """Wissensdatenbank an den neuen Ort kopieren. Liegt dort schon eine, gilt diese; die alte bleibt in jedem Fall stehen."""
    quelle, ziel = os.path.join(E.voll(alt), "index.sqlite"), os.path.join(E.voll(neu), "index.sqlite")
    try:
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        if os.path.exists(ziel) or not os.path.exists(quelle):
            return False
        tmp = ziel + ".umzug"
        if os.path.exists(tmp):
            os.remove(tmp)
        a, b = sqlite3.connect(f"file:{urllib.request.pathname2url(quelle)}?mode=ro", uri=True), sqlite3.connect(tmp)
        try:
            a.backup(b)
        finally:
            a.close()
            b.close()
        os.replace(tmp, ziel)
        return True
    except (OSError, sqlite3.Error) as x:
        raise E.Datenfehler(f"Wissensdatenbank nicht kopiert: {x}") from None


def _modell_da():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1) as r:
            return any(m.get("name", "").startswith("bge-m3") for m in json.load(r).get("models", []))
    except (OSError, ValueError):
        return False


def pruefen(e):
    """Was auf diesem Computer da ist: [{name, zweck, ok, hilfe}]. hilfe ist ein Befehl oder ein Satz."""
    from llm import CODEX_APP
    punkte = [
        ("Claude Code", "Einsortieren, Graph und Analyse", _programm("claude"), "curl -fsSL https://claude.ai/install.sh | bash"),
        ("Codex", "Relevanzprüfung der Mails (sonst Claude)", os.path.exists(CODEX_APP) or _programm("codex"), "brew install codex"),
        ("Ollama mit bge-m3", "Suche nach Bedeutung, lokal", _modell_da(), "brew install ollama && brew services start ollama && ollama pull bge-m3"),
        ("Poppler", "Text aus PDFs", _programm("pdftotext"), "brew install poppler"),
        ("Texterkennung", "Scans und Fotos lesen", os.access(os.path.join(REPO, "scan_sortierer/ocr"), os.X_OK), f"{E.kurz(REPO)}/einrichten.sh"),
    ]
    for _, f in M.haken("programme", e):        # was die eingeschalteten Module brauchen (Google-Zugang, Finanz-App, Tesla …)
        punkte += f(e)
    return [{"name": n, "zweck": z, "ok": bool(ok), "hilfe": h} for n, z, ok, h in punkte]
