"""Mac-Dienste installieren und die laufende Anwendung bei Quelländerungen erneuern."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "wissen"))
import einstellungen as E  # noqa: E402
import module as M  # noqa: E402
STATE = Path.home() / ".local/share/wissen"
PYTHON = STATE / "venv/bin/python"
DOMAIN = f"gui/{os.getuid()}"
SETTINGS = E.laden()
APP, PREFIX = SETTINGS["app"]["name"], SETTINGS["app"]["kennung"] + "."
SERVICES = {d["name"]: d for d in M.dienste(SETTINGS)}      # Dienste der eingeschalteten Module (modul.json → dienste)
KNOWN = {d["name"] for m in M.alle() for d in m.dienste}     # auch die ausgeschalteter Module: deren Dienst wird abgemeldet
MENU = Path(E.DATEI).parent / "module.json"                  # Knöpfe der Menüleisten-App (sie liest nur diese Datei)


def modules_state(settings=None):
    """Was einen Neubau der App oder neue Dienste verlangt: Name und eingeschaltete Module."""
    settings = settings or E.laden()
    return [settings["app"]["name"], [m.id for m in M.aktiv(settings)]]


def write_menu():
    """Menüknöpfe und Namen der eingeschalteten Module für die Menüleisten-App (DoppelOS.swift)."""
    data = {"knoepfe": M.menueleiste(SETTINGS), "module": [{"id": m.id, "name": m.name} for m in M.aktiv(SETTINGS)]}
    MENU.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if not MENU.exists() or MENU.read_text() != text:
        atomic_text(MENU, text)


def pages():
    """Seiten, die nach einem Neustart antworten müssen: Leitstand und die Dienste der Module."""
    return [("Leitstand", "leitstand", "http://127.0.0.1:8787/")] + \
        [(d["name"], d["name"], d["pruefen"]) for d in SERVICES.values() if d.get("pruefen")]


def install(only=None):
    agents = Path.home() / "Library/LaunchAgents"
    agents.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    for name in KNOWN - set(SERVICES):
        remove(name)
    write_menu()
    jobs = {
        **{name: (Path(d["ordner"]), d["befehl"]) for name, d in SERVICES.items()},
        "leitstand": (ROOT, [PYTHON, ROOT / "leitstand/server.py"]),
        "ablageupdate": (ROOT, [PYTHON, "-u", Path(__file__).resolve()]),
    }
    for name, (cwd, args) in jobs.items():
        if only not in (None, name) and not (only == "module" and name in SERVICES):
            continue
        label = PREFIX + name
        path = agents / (label + ".plist")
        env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:" + os.environ["PATH"]}
        if "ABLAGE_DRIVE" in os.environ:
            env["ABLAGE_DRIVE"] = os.environ["ABLAGE_DRIVE"]
        log = str(STATE / (name + ".log"))
        config = plistlib.dumps(dict(Label=label, ProgramArguments=list(map(str, args)),
            WorkingDirectory=str(cwd), EnvironmentVariables=env, KeepAlive=True,
            StandardOutPath=log, StandardErrorPath=log))
        service = f"{DOMAIN}/{label}"
        loaded = subprocess.run(["launchctl", "print", service], capture_output=True).returncode == 0
        if loaded and path.exists() and path.read_bytes() == config:
            if name == "ablageupdate":
                subprocess.run(["launchctl", "kickstart", "-k", service], check=True)
            continue
        path.write_bytes(config)
        if loaded:
            subprocess.run(["launchctl", "bootout", service], check=True)
        for attempt in range(20):
            result = subprocess.run(["launchctl", "bootstrap", DOMAIN, path], capture_output=True, text=True)
            if result.returncode == 0:
                break
            if attempt == 19:
                raise RuntimeError(f"{label}: {result.stderr.strip()}")
            time.sleep(0.5)


def remove(name):
    """Dienst eines ausgeschalteten Moduls abmelden."""
    path = Path.home() / "Library/LaunchAgents" / f"{PREFIX}{name}.plist"
    subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{PREFIX}{name}"], capture_output=True)
    path.unlink(missing_ok=True)


def atomic_text(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(value)
    temporary.replace(path)


def running(name):
    job = subprocess.run(["launchctl", "print", f"{DOMAIN}/{PREFIX}{name}"],
                         capture_output=True, text=True)
    return job.returncode == 0 and "\tstate = running" in job.stdout.splitlines()


def wait_ready(timeout=30):
    deadline = time.monotonic() + timeout
    while True:
        missing = [] if running("ablagemenue") else ["Menüleisten-App"]
        for label, service, url in pages():
            try:
                if not running(service):
                    raise RuntimeError
                with urlopen(url, timeout=1) as page:
                    if page.status != 200 or b"aktualisierung.js" not in page.read():
                        raise RuntimeError
            except (OSError, URLError, RuntimeError):
                missing.append(label)
        if not missing:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("Start fehlgeschlagen: " + ", ".join(missing))
        time.sleep(0.5)


def snapshot():
    files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT)
    result = {}
    for name in os.fsdecode(files).split("\0"):
        path = ROOT / name
        if path.suffix.lower() not in {
            ".py", ".js", ".css", ".svg", ".html", ".swift", ".command", ".sh", ".toml", ".lock", ".json", ".png", ".ico"
        }:
            continue
        try:
            result[name] = (path.stat().st_mtime_ns, path.stat().st_size)
        except FileNotFoundError:
            continue
    for d in SERVICES.values():          # Zugangsdaten der Dienste (z.B. .env der Finanz-App) gelten erst nach einem Neustart
        try:
            result[os.path.relpath(Path(d["ordner"]) / ".env", ROOT)] = ((Path(d["ordner"]) / ".env").stat().st_mtime_ns, 0)
        except FileNotFoundError:
            pass
    try:
        result["einstellungen.json"] = (E.stand(), 0)     # Ordner, Name, Regeln: gelten erst nach einem Neustart
        result["app"] = modules_state()                   # App neu bauen, Dienste der Module an- oder abmelden
    except E.Datenfehler as exc:
        print(exc, file=sys.stderr)
    return result


def repair_needed():
    needed = set()
    if not os.access(ROOT / "scan_sortierer/ocr", os.X_OK):
        needed.add("scan_sortierer/ocr.swift")
    app = Path.home() / f"Applications/{APP}.app/Contents"
    if (not os.access(app / "MacOS/DoppelOS", os.X_OK)
            or not (app / "Info.plist").is_file()
            or not (Path.home() / f"Library/LaunchAgents/{PREFIX}ablagemenue.plist").is_file()
            or not running("ablagemenue")):
        needed.add("menueleiste/DoppelOS.swift")
    for d in SERVICES.values():
        if d["venv"] and not os.access(Path(d["venv"]) / ".venv/bin/python", os.X_OK):
            needed.add(os.path.relpath(Path(d["venv"]) / "uv.lock", ROOT))
    if not MENU.exists():
        needed.add("app")
    return needed


def restart_needed(service, changed):
    """Dienste mit «nur_eigene» (z.B. eine Verbindung nach aussen) starten nur neu, wenn sich Dateien ihres Moduls ändern."""
    return not service.get("nur_eigene") or any(k.startswith(f"module/{service['modul']}/") for k in changed)


def reload_app(changed):
    for d in SERVICES.values():          # eigene Python-Umgebungen der Module (uv)
        venv = Path(d["venv"]) if d["venv"] else None
        if venv and (not os.access(venv / ".venv/bin/python", os.X_OK)
                     or {os.path.relpath(venv / n, ROOT) for n in ("uv.lock", "pyproject.toml")} & changed):
            subprocess.run(["uv", "sync", "--locked"], cwd=venv, check=True)
    if any(k.startswith(("module/", "wissen/module.py", "wissen/mcp_liste.py")) for k in changed):
        try:                             # eingetragene MCP-Server zeigen nach einem Umzug wieder auf die richtigen Skripte
            import mcp_liste
            for pfad in mcp_liste.pfade_nachfuehren():
                print(f"MCP-Pfade nachgeführt: {pfad}", flush=True)
        except Exception as exc:         # Ablage nicht erreichbar o.ä.: beim nächsten Mal wieder
            print(f"MCP-Pfade nicht nachgeführt: {exc}", file=sys.stderr)
    if "scan_sortierer/ocr.swift" in changed:
        with tempfile.TemporaryDirectory(dir=ROOT / "scan_sortierer") as tmp:
            binary = Path(tmp) / "ocr"
            subprocess.run(["swiftc", "-O", ROOT / "scan_sortierer/ocr.swift", "-o", binary], check=True)
            os.replace(binary, ROOT / "scan_sortierer/ocr")
    if "app" in changed:
        install("module")
    write_menu()
    if {"app", "menueleiste/DoppelOS.swift", "menueleiste/installieren.sh"} & changed:
        subprocess.run([ROOT / "menueleiste/installieren.sh"], check=True)
    else:
        subprocess.run(["launchctl", "kickstart", "-k", f"{DOMAIN}/{PREFIX}ablagemenue"], check=True)
    for name in [*(n for n, d in SERVICES.items() if restart_needed(d, changed)), "leitstand"]:
        subprocess.run(["launchctl", "kickstart", "-k", f"{DOMAIN}/{PREFIX}{name}"], check=True)


def watch():
    cache = STATE / "ablage-quellstand.json"
    previous = json.loads(cache.read_text()) if cache.exists() else {}
    startup = True
    error = STATE / "ablage-updatefehler"
    revision = STATE / "ablage-version"
    while True:
        current = snapshot()
        changed = {k for k in current.keys() | previous.keys()
                   if list(current.get(k, ())) != previous.get(k, [])}
        if startup:
            changed |= repair_needed()
        if changed or startup:
            time.sleep(1)
            if current != snapshot():
                continue
            try:
                fresh = E.laden()
                if modules_state(fresh) != modules_state(SETTINGS):
                    os.execv(str(PYTHON), [str(PYTHON), "-u", __file__])      # beide gelten beim Start; der Stand im Zwischenspeicher bleibt alt
                if changed:
                    reload_app(changed)
                wait_ready()
            except (OSError, RuntimeError, E.Datenfehler, subprocess.CalledProcessError) as exc:
                message = str(exc)
                atomic_text(error, message)
                print(message, file=sys.stderr)
                time.sleep(15)
                continue
            if changed or not revision.exists():
                atomic_text(revision, str(time.time_ns() // 1_000_000))
            error.unlink(missing_ok=True)
            startup = False
            previous = {k: list(v) for k, v in current.items()}
            atomic_text(cache, json.dumps(previous))
            print("Anwendung aktualisiert.", flush=True)
            if "menueleiste/dienste.py" in changed:
                os.execv(str(PYTHON), [str(PYTHON), "-u", __file__])
        time.sleep(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["--installieren"]:
        install()
    else:
        watch()
