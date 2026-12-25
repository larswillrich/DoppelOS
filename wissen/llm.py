"""Zentraler Modell-Aufruf für Ablage, Graph und Analyse. Backend: WISSEN_LLM=codex (Standard) oder claude.
Ablage-Komplett.command nutzt codex (nur Relevanzprüfung der Mails) und claude (alles Weitere).

Sicherheit (Claude): siehe _claude(), gleiche Grenzen wie bei Codex.
Sicherheit (Codex): Dokumente und Mails sind nicht vertrauenswürdig und könnten Anweisungen enthalten. Deshalb läuft jeder
Aufruf ohne Connectoren (kein Gmail/Drive; die Gmail-Tools umfassen Senden und Löschen und lassen sich einzeln nicht sperren),
ohne Plugins und Websuche, in einer schreibgeschützten Sandbox und ohne frist_erledigt, doppeleintrag_entscheiden, todo_anlegen und todo_aendern. Sitzungen werden nicht gespeichert.
"""
import copy, json, os, re, shutil, subprocess, tempfile, threading, tomllib

VERBRAUCH = {"aufrufe": 0, "usd": 0.0, "eingabe_tokens": 0, "ausgabe_tokens": 0}     # Claude-Aufrufe dieses Laufs
_verbrauch_lock = threading.Lock()

import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mcp_liste
# Eigener Name statt «wissen»: So wirken die Schalter für Sitzungen (mcp_liste.py) nicht auf die Läufe, und nur dieser eine Server ist dabei.
MCP_CONFIG = json.dumps({"mcpServers": {"ablage": mcp_liste.eintrag("wissen")}})
CODEX_APP = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
WISSEN_TOOLS = ["mcp__ablage__suche_dokumente", "mcp__ablage__dokument_text", "mcp__ablage__entitaet",
                "mcp__ablage__entitaet_id", "mcp__ablage__offene_fristen"]


def backend():
    return os.environ.get("WISSEN_LLM", "codex").strip().lower()


def codex_bin():
    """Erste lauffähige CLI (die Homebrew-Version kann defekt sein, der Pfad in der App sich mit Updates ändern)."""
    for c in (os.environ.get("WISSEN_CODEX"), CODEX_APP, shutil.which("codex")):
        if not c or not os.path.exists(c):
            continue
        try:
            if subprocess.run([c, "--version"], capture_output=True, timeout=20).returncode == 0:
                return c
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def strict_schema(schema):
    """OpenAI verlangt: alle Felder in required, additionalProperties=false. Optionales kommt dann leer zurück."""
    def walk(x):
        if isinstance(x, dict):
            if "enum" in x and "type" not in x:
                x["type"] = "string"
            if x.get("type") == "object" and "properties" in x:
                x["required"] = list(x["properties"])
                x["additionalProperties"] = False
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    s = copy.deepcopy(schema)
    walk(s)
    return s


def _json_aus(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        m = re.search(r"\{.*\}", text or "", re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None


def fremde_server(pfad=None):
    """MCP-Server aus der Codex-Konfiguration ausser «wissen». Die Läufe verarbeiten fremden Text und dürfen keinen davon erreichen
    (z.B. einen MCP-Hub mit Mail, Finanzen und Gesundheit). Unlesbares oder nicht abschaltbare Namen: ValueError, dann läuft nichts."""
    pfad = pfad or os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "config.toml")
    try:
        with open(pfad, "rb") as f:
            namen = set(tomllib.load(f).get("mcp_servers") or {})
    except FileNotFoundError:
        namen = set()
    except OSError as x:
        raise ValueError(f"Codex-Konfiguration nicht lesbar: {x.strerror}") from None
    for n in namen:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", n):
            raise ValueError(f"MCP-Server «{n}» in der Codex-Konfiguration lässt sich nicht abschalten")
    return sorted((namen | {"node_repl"}) - {"wissen"})


def _codex(prompt, schema, timeout, cwd, wissen_tools, effort):
    exe = codex_bin()
    if not exe:
        return None, "Keine lauffähige Codex-CLI gefunden (ChatGPT-App installiert?)"
    try:
        aus = [t for n in fremde_server() for t in ("-c", f"mcp_servers.{n}.enabled=false")]
    except ValueError as e:
        return None, str(e)[:300]
    with tempfile.TemporaryDirectory(prefix="wissen-llm-") as tmp:
        sp, out = os.path.join(tmp, "schema.json"), os.path.join(tmp, "antwort.json")
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(strict_schema(schema), f)
        cmd = [exe, "exec", "-C", cwd or tmp, "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral",
               "--disable", "apps", "--disable", "plugins",
               "-c", 'web_search="disabled"', *aus,
               "-c", f'model_reasoning_effort="{effort}"',
               "--output-schema", sp, "-o", out]
        if wissen_tools:
            cmd += ["-c", 'mcp_servers.wissen.disabled_tools=["frist_erledigt","doppeleintrag_entscheiden","todo_anlegen","todo_aendern"]',
                    "-c", 'mcp_servers.wissen.default_tools_approval_mode="approve"']   # sonst scheitert jeder Aufruf ohne Rückfrage
        else:
            cmd += ["-c", "mcp_servers.wissen.enabled=false"]
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, errors="replace")
        except (subprocess.TimeoutExpired, OSError) as e:
            return None, str(e)[:300]
        try:
            with open(out, encoding="utf-8") as f:
                res = _json_aus(f.read())
        except OSError:
            res = None
    if res is None:
        return None, (r.stderr or r.stdout or "keine Antwort")[-300:]
    return res, None


def _claude(prompt, schema, timeout, cwd, wissen_tools, lesen, modell=None):
    exe = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    # Reihenfolge: fest gewünschtes Modell des Aufrufs, dann WISSEN_CLAUDE_MODEL (Starter), sonst Sonnet.
    modell = modell or os.environ.get("WISSEN_CLAUDE_MODEL", "").strip() or "sonnet"
    # Wie bei Codex: keine Connectoren (--strict-mcp-config sperrt auch Miro, Docs & Co. des Accounts), keine Skills,
    # keine gespeicherte Sitzung. Nur Read bzw. die lesenden wissen-Tools.
    cmd = [exe, "-p", "--model", modell, "--output-format", "json", "--json-schema", json.dumps(schema),
           "--tools", "Read" if lesen else "", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"]
    if wissen_tools:
        cmd += ["--mcp-config", MCP_CONFIG, "--disallowedTools", "mcp__ablage__frist_erledigt", "mcp__ablage__doppeleintrag_entscheiden", "mcp__ablage__todo_anlegen", "mcp__ablage__todo_aendern",
                "--allowedTools", *WISSEN_TOOLS]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=cwd, errors="replace")
        data = json.loads(r.stdout)
    except (subprocess.TimeoutExpired, ValueError, OSError) as e:
        return None, str(e)[:300]
    u = data.get("usage") or {}
    with _verbrauch_lock:
        VERBRAUCH["aufrufe"] += 1
        VERBRAUCH["usd"] += data.get("total_cost_usd") or 0
        VERBRAUCH["eingabe_tokens"] += sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        VERBRAUCH["ausgabe_tokens"] += u.get("output_tokens") or 0
    if data.get("is_error"):
        return None, str(data.get("result"))[:300]
    res = data.get("structured_output") or _json_aus(data.get("result", ""))
    return res, None if res else "keine strukturierte Antwort"


def complete(prompt, schema, timeout=900, cwd=None, wissen_tools=False, lesen=False, effort="low", modell=None):
    """Liefert (Ergebnis-dict, None) oder (None, Fehlertext). lesen = Originaldatei darf geöffnet werden.
    modell gilt nur für das Claude-Backend und geht vor WISSEN_CLAUDE_MODEL."""
    if backend() == "claude":
        return _claude(prompt, schema, timeout, cwd, wissen_tools, lesen, modell)
    return _codex(prompt, schema, timeout, cwd, wissen_tools, effort)


if __name__ == "__main__":      # Selbsttest für die Starter: Modell erreichbar (angemeldet, Limit nicht erreicht)? Exit 1 = nein
    import sys
    res, err = complete('Antworte mit {"ok": true}.', {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}, timeout=180)
    if not res:
        print(f"Modell ({backend()}) nicht erreichbar: {err}")
        sys.exit(1)
