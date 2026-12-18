"""MCP-Server für Claude-Sitzungen im Ablageordner: auflisten, ein- und ausschalten (Leitstand #/einstellungen).

Alles bleibt im Ablageordner: Einträge in .mcp.json, Schalter in .claude/settings.local.json. «Aus» ist dort ein Eintrag unter
deniedMcpServers; er gilt nach Namen, also auch für Server, die in ~/.claude.json stehen (diese Datei wird nur gelesen, Claude Code
schreibt sie laufend selbst). Die automatischen Läufe hängen nicht davon ab, sie bringen ihren Zugang selbst mit (llm.py).
"""
import json, os, threading

import module as M
from pfade import E, REPO

UMGEBUNG = M.KERN_PYTHON
# Name → (Python, Skript, Zweck): der Kern bringt «wissen» mit, die Module ihre eigenen (modul.json → mcp)
EIGENE = {"wissen": (UMGEBUNG, os.path.join(REPO, "wissen/mcp_server.py"), "Dokumente, Graph, Fristen, Ziele und To-dos"),
          **{n: v[:3] for n, v in M.mcp_server(alle_module=True).items()}}
MODULE = {n: v[3] for n, v in M.mcp_server(alle_module=True).items()}      # Server → Modul; ausgeschaltete Module bieten ihn nicht an
# Frühere Orte der Skripte (vor den Modulordnern): pfade_nachfuehren() stellt eingetragene Server darauf um
UMZUEGE = [("PersonalAccountManager/", "module/finanzen/dienst/"), ("wissen/gesundheit_mcp.py", "module/gesundheit/gesundheit_mcp.py"),
           ("wissen/google_mcp.py", "module/google/google_mcp.py"), ("wissen/tesla_mcp.py", "module/mobilitaet/anschluesse/tesla_mcp.py")]
_sperre = threading.Lock()


def eintrag(name):
    python, skript, _ = EIGENE[name]
    return {"type": "stdio", "command": python, "args": [skript], "env": {}}


def _lesen(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as x:
        raise E.Datenfehler(f"Nicht lesbar: {E.kurz(pfad)} ({x})") from None
    return d if isinstance(d, dict) else {}


def _schreiben(pfad, d):
    try:
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(pfad + ".tmp", pfad)
    except OSError as x:
        raise E.Datenfehler(f"Nicht geschrieben: {E.kurz(pfad)} ({x.strerror})") from None


def _dateien(e):
    wurzel = E.voll(e["ablage"]["ordner"])
    return wurzel, os.path.join(wurzel, ".mcp.json"), os.path.join(wurzel, ".claude/settings.local.json")


def _gesperrt(schalter):
    return {x.get("serverName") for x in schalter.get("deniedMcpServers") or [] if isinstance(x, dict)}


def liste(e):
    """[{name, zweck, eigen, ort, an, da}], ort: ordner | alle | "" (nirgends eingetragen). da=False: Programm fehlt auf diesem Computer."""
    wurzel, mcp, schalterdatei = _dateien(e)
    claude, schalter = _lesen(os.path.expanduser("~/.claude.json")), _lesen(schalterdatei)
    projekt = (claude.get("projects") or {}).get(wurzel) or {}
    im_ordner, persoenlich, ueberall = _lesen(mcp).get("mcpServers") or {}, projekt.get("mcpServers") or {}, claude.get("mcpServers") or {}
    gesperrt = _gesperrt(schalter)
    in_claude_aus = set(projekt.get("disabledMcpServers") or [])
    abgelehnt = set(schalter.get("disabledMcpjsonServers") or []) | set(projekt.get("disabledMcpjsonServers") or [])
    aus = []
    for n in dict.fromkeys([*EIGENE, *im_ordner, *persoenlich, *ueberall]):
        if n in MODULE and not M.ist_an(MODULE[n], e) and not (n in im_ordner or n in persoenlich or n in ueberall):
            continue
        ort = "ordner" if n in im_ordner or n in persoenlich else "alle" if n in ueberall else ""
        nur_mcp_json = n in im_ordner and n not in persoenlich and n not in ueberall
        aus.append({"name": n, "zweck": EIGENE[n][2] if n in EIGENE else "", "eigen": n in EIGENE, "ort": ort,
                    "an": bool(ort) and n not in gesperrt and n not in in_claude_aus and not (nur_mcp_json and n in abgelehnt),
                    "in_claude_aus": n in in_claude_aus, "da": n not in EIGENE or all(map(os.path.exists, EIGENE[n][:2]))})
    return aus


def schalten(e, name, an):
    """Server für den Ablageordner ein- oder ausschalten. Gilt für neue Claude-Sitzungen."""
    with _sperre:
        server = next((x for x in liste(e) if x["name"] == name), None)
        if not server or not isinstance(an, bool):
            raise E.Datenfehler("Diesen MCP-Server gibt es nicht")
        if an and not server["da"]:
            raise E.Datenfehler(f"«{name}» ist auf diesem Computer noch nicht eingerichtet (siehe «Dieser Computer»)")
        if an and server["in_claude_aus"]:
            raise E.Datenfehler(f"«{name}» wurde in Claude selbst abgeschaltet. Schalte ihn dort mit /mcp wieder ein")
        wurzel, mcp, schalterdatei = _dateien(e)
        if not os.path.isdir(wurzel):
            raise E.Datenfehler("Ablageordner nicht erreichbar")
        if an and not server["ort"]:
            d = _lesen(mcp)
            d.setdefault("mcpServers", {})[name] = eintrag(name)
            _schreiben(mcp, d)
        s = _lesen(schalterdatei)
        sperren = [x for x in s.get("deniedMcpServers") or [] if x != {"serverName": name}]
        if not an:
            sperren.append({"serverName": name})
        s["deniedMcpServers"] = sperren
        if an and name in (_lesen(mcp).get("mcpServers") or {}):          # sonst fragt Claude beim Start, ob der Server laufen darf
            s["enabledMcpjsonServers"] = list(dict.fromkeys([*(s.get("enabledMcpjsonServers") or []), name]))
            s["disabledMcpjsonServers"] = [x for x in s.get("disabledMcpjsonServers") or [] if x != name]
        for k in ("deniedMcpServers", "disabledMcpjsonServers"):
            if not s.get(k):
                s.pop(k, None)
        _schreiben(schalterdatei, s)
    return liste(e)


def pfade_nachfuehren(e=None, claude=os.path.expanduser("~/.claude.json"), codex=os.path.expanduser("~/.codex/config.toml")):
    """Eingetragene MCP-Server, die noch auf die alten Orte der Skripte zeigen (UMZUEGE), auf die neuen umstellen: .mcp.json im
    Ablageordner, ~/.claude.json und ~/.codex/config.toml. Nur die Pfade ändern sich; liefert die geänderten Dateien.
    ~/.claude.json schreibt Claude Code laufend selbst: lesen, ändern und ersetzen geschieht darum in einem Zug, nur bei Bedarf."""
    e = e or E.laden()
    alt = [(os.path.join(REPO, a), os.path.join(REPO, b)) for a, b in UMZUEGE]

    def neu(text):
        for a, b in alt:
            text = text.replace(a, b)
        return text
    geaendert = []
    with _sperre:
        for pfad in (_dateien(e)[1], claude, codex):
            try:
                with open(pfad, encoding="utf-8") as f:
                    text = f.read()
            except OSError:
                continue
            if neu(text) == text:
                continue
            if pfad.endswith(".json"):
                json.loads(neu(text))           # nur ersetzen, was danach noch gültig ist
            tmp = pfad + ".umzug"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(neu(text))
            os.chmod(tmp, os.stat(pfad).st_mode & 0o777)
            os.replace(tmp, pfad)
            geaendert.append(E.kurz(pfad))
    return geaendert
