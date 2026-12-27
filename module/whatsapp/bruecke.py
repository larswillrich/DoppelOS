"""Brücke zu WhatsApp: hält die Verbindung als verknüpftes Gerät, für den MCP-Server «whatsapp» (whatsapp_mcp.py) und die Seite #/whatsapp.

Programm und Nachrichten liegen ausserhalb des Repositorys in ~/.local/share/whatsapp-mcp/app (installieren.sh holt und baut
https://github.com/verygoodplugins/whatsapp-mcp in einer festen Version). Als Dienst (modul.json → dienste) startet dieses Skript die Brücke und
beendet sie mit sich. Die Brücke schreibt Nachrichtentexte in ihre Ausgabe; ins Protokoll kommen darum nur Warnungen und Fehler, ohne Nummern.
"""
import json, os, re, signal, sqlite3, subprocess, sys, threading, time, urllib.error, urllib.request

APP = os.environ.get("DOPPELOS_WHATSAPP") or os.path.expanduser("~/.local/share/whatsapp-mcp/app")
ORDNER = os.path.join(APP, "whatsapp-bridge")
PROGRAMM = os.path.join(ORDNER, "whatsapp-bridge")
SPEICHER = os.path.join(ORDNER, "store")
MCP_ORDNER = os.path.join(APP, "whatsapp-mcp-server")
MCP_PYTHON = os.path.join(MCP_ORDNER, ".venv/bin/python")
PORT = 8794
API = f"http://127.0.0.1:{PORT}/api"
UMGEBUNG = {"WHATSAPP_BRIDGE_PORT": str(PORT), "WEBHOOK_ENABLED": "false", "WHATSAPP_AUTO_DOWNLOAD_MEDIA": "false",
            "WHATSAPP_DEVICE_NAME": "Claude MCP (Mac)"}
ZEILE = re.compile(r"^\d\d:\d\d:\d\d\.\d+ \[[\w/ ]+ (?:WARN|ERROR)\]")
PAUSE = 60          # Sekunden bis zum nächsten Versuch nach einem Absturz; schont WhatsApp vor dauernden Anmeldungen


def installiert():
    return os.access(PROGRAMM, os.X_OK) and os.access(MCP_PYTHON, os.X_OK)


def protokollzeile(roh):
    """Warnung oder Fehler ohne Farben und Nummern, sonst None (Nachrichtentexte bleiben draussen)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", roh).strip()
    return re.sub(r"\d{6,}", "…", text)[:300] if ZEILE.match(text) else None


def anfrage(pfad, methode="GET"):
    """Antwort der Brücke als dict; None, wenn sie nicht läuft."""
    try:
        with open(os.path.join(SPEICHER, ".bridge-token"), encoding="utf-8") as f:
            schluessel = f.read().strip()
        r = urllib.request.Request(API + pfad, method=methode, data=b"" if methode == "POST" else None,
                                   headers={"Authorization": f"Bearer {schluessel}"})
        with urllib.request.urlopen(r, timeout=5) as antwort:
            return json.loads(antwort.read() or b"{}")
    except urllib.error.HTTPError as x:         # 503: läuft, aber nicht verbunden
        try:
            return json.loads(x.read())
        except ValueError:
            return {}
    except (OSError, ValueError):
        return None


def umfang():
    """Zahl der Chats und Nachrichten, Zeit der neuesten; keine Inhalte."""
    datei = os.path.join(SPEICHER, "messages.db")
    if not os.path.exists(datei):
        return {"chats": 0, "nachrichten": 0, "neueste": ""}
    try:
        db = sqlite3.connect(f"file:{datei}?mode=ro", uri=True, timeout=2)
        try:
            chats = db.execute("SELECT count(*) FROM chats").fetchone()[0]
            zahl, neueste = db.execute("SELECT count(*), max(timestamp) FROM messages").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return {"chats": None, "nachrichten": None, "neueste": ""}
    return {"chats": chats, "nachrichten": zahl, "neueste": str(neueste or "")[:16]}


def qr_bild(code):
    """Kopplungscode als SVG (data-URI für <img>)."""
    import segno
    return segno.make(code, error="l", micro=False).svg_data_uri(border=3, scale=5, light="#fff")


def status():
    if not installiert():
        return {"zustand": "fehlt", "qr": "", **umfang()}
    d = anfrage("/connection")
    if d is None:
        return {"zustand": "aus", "qr": "", **umfang()}
    zustand = d.get("state") or "disconnected"
    if zustand == "error" and not d.get("paired"):
        zustand = "abgelaufen"                  # QR-Code nicht rechtzeitig gescannt
    return {"zustand": zustand, "qr": qr_bild(d["qrCode"]) if d.get("qrCode") else "", **umfang()}


def neu_verbinden():
    if anfrage("/connection/reconnect", "POST") is None:
        raise ValueError("Die Brücke läuft nicht")
    return {"ok": True}


def dienst():
    """Startet die Brücke und wartet auf ihr Ende; launchd startet diesen Dienst danach neu."""
    ende = threading.Event()
    kind = None

    def beenden(*_):
        ende.set()
        if kind and kind.poll() is None:
            kind.terminate()
    signal.signal(signal.SIGTERM, beenden)
    signal.signal(signal.SIGINT, beenden)
    if not installiert():
        print("WhatsApp-Brücke nicht installiert: module/whatsapp/installieren.sh", flush=True)
        while not ende.is_set() and not installiert():
            ende.wait(PAUSE)
        if ende.is_set():
            return 0
    os.umask(0o077)
    kind = subprocess.Popen([PROGRAMM], cwd=ORDNER, env={**os.environ, **UMGEBUNG}, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if ende.is_set():                           # Signal kam während des Starts
        kind.terminate()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Brücke gestartet", flush=True)
    for roh in kind.stdout:
        z = protokollzeile(roh)
        if z:
            print(z, flush=True)
    code = kind.wait()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), f"Brücke beendet ({code})", flush=True)
    if not ende.is_set():
        ende.wait(PAUSE)
    return 0


if __name__ == "__main__":
    sys.exit(dienst())
