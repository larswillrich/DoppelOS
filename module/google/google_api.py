#!/usr/bin/env python3
"""Zugang zu Gmail, Google Kalender, Aufgaben und Kontakten über die offizielle Google-API (OAuth). Nur Standardbibliothek.

Getrennte Anmeldungen desselben Kontos, alle im macOS-Schlüsselbund (Dienst "wissen-google"), nie im Drive:
    lesen   nur gmail.readonly                  → mail_abruf.py (Ablage)
    voll    Gmail, Kalender, Aufgaben lesen/schreiben, Kontakte nur lesen → google_mcp.py (MCP "google" in Claude Code)
    kontakte  freiwillig: nur Kontakte lesen/schreiben  → einmalige Aufräumarbeiten, vom MCP-Server nicht benutzt
Das Recht für Gmail-Einstellungen (Filter, Weiterleitungen) und endgültiges Löschen wird bewusst nicht angefragt.

    google_api.py --einrichten [client_secret.json]   OAuth-Client übernehmen und im Browser anmelden (zweimal bestätigen)
    google_api.py --kontakte                          Schreibrecht für Kontakte dazu anmelden (einmal bestätigen)
    google_api.py --pruefen                           vorhandene Anmeldungen testen
"""
import argparse, base64, hashlib, http.server, json, os, secrets, subprocess, sys, threading, time
import urllib.error, urllib.parse, urllib.request, webbrowser

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/
import schluesselbund as SB  # noqa: E402

DIENST = "wissen-google"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
KALENDER = "https://www.googleapis.com/calendar/v3"
AUFGABEN = "https://tasks.googleapis.com/tasks/v1"
KONTAKTE = "https://people.googleapis.com/v1"
TOKEN_URL = "https://oauth2.googleapis.com/token"
_S = "https://www.googleapis.com/auth/"
RECHTE = {"lesen": [_S + "gmail.readonly"],
          "voll": [_S + "gmail.modify", _S + "calendar.events", _S + "calendar.calendarlist.readonly",
                   _S + "tasks", _S + "contacts.readonly", _S + "contacts.other.readonly"],
          "kontakte": [_S + "contacts", _S + "userinfo.email"]}
FREIWILLIG = {"kontakte"}
KONTO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
EINRICHTEN = f"python3 '{os.path.abspath(__file__)}' --einrichten"


class GoogleFehler(RuntimeError):
    pass


# ---------- Schlüsselbund (Kern: schluesselbund.py) ----------
def _geheim_lesen(name, dienst=DIENST):
    return SB.lesen(name, dienst)


def _geheim_schreiben(name, wert, dienst=DIENST):
    try:
        SB.schreiben(name, wert, dienst)
    except SB.Fehler as x:
        raise GoogleFehler(str(x)) from None


# ---------- HTTP ----------
def _http(url, methode="GET", daten=None, kopf=None, timeout=120):
    req = urllib.request.Request(url, data=daten, method=methode, headers=kopf or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _token_anfrage(felder):
    try:
        return json.loads(_http(TOKEN_URL, "POST", urllib.parse.urlencode(felder).encode()))
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read()).get("error", "")
        except ValueError:
            code = ""
        if code == "invalid_grant":
            raise GoogleFehler(f"Google-Anmeldung abgelaufen oder widerrufen. Neu anmelden: {EINRICHTEN}") from None
        raise GoogleFehler(f"Google-Anmeldung fehlgeschlagen (HTTP {e.code} {code})") from None


def _adresse(zugang, ruf):
    """Adresse des angemeldeten Kontos; ohne Gmail-Recht über die Kontoangaben."""
    if any("gmail" in r for r in RECHTE[zugang]):
        return ruf(GMAIL + "/profile")["emailAddress"]
    return ruf(KONTO_URL)["email"]


class Google:
    def __init__(self, zugang):
        self.zugang, self._token, self._bis, self._sperre = zugang, None, 0, threading.Lock()

    def token(self, neu=False):
        with self._sperre:
            if neu or not self._token or time.time() > self._bis - 60:
                client, t = _geheim_lesen("client"), _geheim_lesen(self.zugang)
                if not client or not t:
                    raise GoogleFehler(f"Google-Zugang noch nicht eingerichtet. Einmalig im Terminal: {EINRICHTEN}")
                a = _token_anfrage({"client_id": client["id"], "client_secret": client["secret"],
                                    "refresh_token": t["refresh_token"], "grant_type": "refresh_token"})
                self._token, self._bis = a["access_token"], time.time() + a.get("expires_in", 3600)
            return self._token

    def ruf(self, url, methode="GET", params=None, json_daten=None):
        """Ein API-Aufruf. Bei Drosselung und Serverfehlern wird gewartet; Schreibendes wird nach einem Serverfehler
        nicht wiederholt, weil es schon gewirkt haben kann (sonst ginge eine Mail doppelt hinaus)."""
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
        daten = json.dumps(json_daten).encode() if json_daten is not None else None
        for versuch in range(6):
            kopf = {"Authorization": "Bearer " + self.token()}
            if daten is not None:
                kopf["Content-Type"] = "application/json"
            try:
                roh = _http(url, methode, daten, kopf)
                return json.loads(roh) if roh else {}
            except urllib.error.HTTPError as e:
                text = e.read().decode("utf-8", "replace")
                try:
                    text = json.loads(text)["error"]["message"]
                except (ValueError, KeyError, TypeError):
                    text = text[:200]
                if e.code == 401 and versuch == 0:
                    self.token(neu=True)
                    continue
                drossel = e.code == 429 or (e.code == 403 and "limit" in text.lower())
                if versuch < 5 and (drossel or (e.code >= 500 and methode == "GET")):
                    time.sleep(2 ** versuch)
                    continue
                raise GoogleFehler(f"Google meldet HTTP {e.code}: {text}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if methode == "GET" and versuch < 2:
                    time.sleep(2 ** versuch)
                    continue
                zusatz = "" if methode == "GET" else " – unklar, ob die Aktion ausgeführt wurde, bitte prüfen"
                raise GoogleFehler(f"Google nicht erreichbar ({getattr(e, 'reason', e)}){zusatz}") from None

    # ---------- Gmail lesen ----------
    def konto(self):
        return _adresse(self.zugang, self.ruf)

    def suchen(self, q, hoechstens=None):
        """Mail-IDs zur Gmail-Suche, neueste zuerst."""
        ids, seite = [], None
        while True:
            n = 500 if hoechstens is None else min(500, hoechstens - len(ids))
            a = self.ruf(GMAIL + "/messages", params={"q": q, "maxResults": n, "pageToken": seite})
            ids += [m["id"] for m in a.get("messages") or []]
            seite = a.get("nextPageToken")
            if not seite or (hoechstens is not None and len(ids) >= hoechstens):
                return ids

    def kopf(self, mail_id, *felder):
        """(Kopfzeilen mit kleingeschriebenen Namen, ganze Antwort) ohne Inhalt der Mail."""
        a = self.ruf(f"{GMAIL}/messages/{urllib.parse.quote(mail_id, safe='')}",
                     params={"format": "metadata", "metadataHeaders": list(felder)})
        return {h["name"].lower(): h["value"] for h in a.get("payload", {}).get("headers") or []}, a

    def roh(self, mail_id):
        """(vollständige RFC822-Mail samt Anhängen als bytes, übrige Angaben)."""
        a = self.ruf(f"{GMAIL}/messages/{urllib.parse.quote(mail_id, safe='')}", params={"format": "raw"})
        r = a.pop("raw")
        return base64.urlsafe_b64decode(r + "=" * (-len(r) % 4)), a


# ---------- Anmeldung ----------
def _anmelden(client, zugang, konto=None):
    """OAuth mit PKCE über einen kurzlebigen lokalen Empfänger auf 127.0.0.1."""
    pruef, status = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    antwort = {}

    class Empfaenger(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            p = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
            passt = secrets.compare_digest(p.get("state", ""), status)
            if passt:
                antwort.update(p)
            self.send_response(200 if passt else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if passt:
                self.wfile.write("<p>Fertig. Dieses Fenster kann zu, weiter geht es im Terminal.</p>".encode())

        def log_message(self, *a):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Empfaenger) as srv:
        srv.timeout = 5
        ziel = f"http://127.0.0.1:{srv.server_port}"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": client["id"], "redirect_uri": ziel, "response_type": "code", "scope": " ".join(RECHTE[zugang]),
            "access_type": "offline", "prompt": "consent", "state": status, "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(pruef.encode()).digest()).rstrip(b"=").decode(),
            **({"login_hint": konto} if konto else {})})
        print(f"  Browser öffnet sich. Falls nicht, diese Adresse öffnen:\n  {url}\n", flush=True)
        webbrowser.open(url)
        ende = time.time() + 600
        while not antwort and time.time() < ende:
            srv.handle_request()
    if "code" not in antwort:
        raise GoogleFehler(f"Anmeldung nicht abgeschlossen ({antwort.get('error', 'Zeit abgelaufen')})")
    t = _token_anfrage({"client_id": client["id"], "client_secret": client["secret"], "code": antwort["code"],
                        "code_verifier": pruef, "redirect_uri": ziel, "grant_type": "authorization_code"})
    fehlt = set(RECHTE[zugang]) - set(t.get("scope", "").split())
    if fehlt:
        raise GoogleFehler("Im Browser wurden nicht alle Häkchen gesetzt, es fehlt: " + ", ".join(x.removeprefix(_S) for x in fehlt))
    ist = _adresse(zugang, lambda url: json.loads(_http(url, kopf={"Authorization": "Bearer " + t["access_token"]})))
    if konto and ist.lower() != konto.lower():
        raise GoogleFehler(f"Falsches Konto angemeldet: {ist} statt {konto}")
    _geheim_schreiben(zugang, {"refresh_token": t["refresh_token"]})
    return ist


def einrichten(datei=None, konto=None):
    """Liefert die angemeldete Adresse."""
    if datei:
        with open(os.path.expanduser(datei), encoding="utf-8") as f:
            d = json.load(f)
        if "installed" not in d:
            raise GoogleFehler("Das ist kein OAuth-Client vom Typ «Desktop-App»")
        _geheim_schreiben("client", {"id": d["installed"]["client_id"], "secret": d["installed"]["client_secret"]})
        print("OAuth-Client im Schlüsselbund gespeichert. Die JSON-Datei wird nicht mehr gebraucht und kann gelöscht werden.")
    client = _geheim_lesen("client")
    if not client:
        raise GoogleFehler(f"Zuerst den OAuth-Client angeben: {EINRICHTEN} ~/Downloads/client_secret_….json")
    print("1/2 Nur-Lesen-Zugang für die Ablage")
    konto = _anmelden(client, "lesen", konto)
    print("2/2 Voller Zugang für Claude Code (Mail, Kalender, Aufgaben; Kontakte nur lesen)")
    _anmelden(client, "voll", konto)
    print(f"Eingerichtet für {konto}.")
    return konto


def kontakte_freigeben():
    """Schreibrecht für Kontakte als eigene Anmeldung; muss dasselbe Konto sein wie der volle Zugang."""
    client = _geheim_lesen("client")
    if not client:
        raise GoogleFehler(f"Google-Zugang noch nicht eingerichtet. Einmalig im Terminal: {EINRICHTEN}")
    konto = _anmelden(client, "kontakte", Google("voll").konto())
    print(f"Kontakte dürfen jetzt geändert werden ({konto}).")
    return konto


def pruefen():
    for z in RECHTE:
        if z in FREIWILLIG and not _geheim_lesen(z):
            continue
        g = Google(z)
        print(f"  {z}: {g.konto()}")
    g.ruf(KALENDER + "/users/me/calendarList", params={"maxResults": 1})
    g.ruf(AUFGABEN + "/users/@me/lists", params={"maxResults": 1})
    g.ruf(KONTAKTE + "/people/me/connections", params={"pageSize": 1, "personFields": "names"})
    print("  Kalender, Aufgaben, Kontakte: erreichbar")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Google-Zugang einrichten oder prüfen")
    ap.add_argument("--einrichten", nargs="?", const="", metavar="client_secret.json")
    ap.add_argument("--kontakte", action="store_true")
    ap.add_argument("--pruefen", action="store_true")
    a = ap.parse_args()
    try:
        if a.einrichten is not None:
            einrichten(a.einrichten or None)
        elif a.kontakte:
            kontakte_freigeben()
        elif a.pruefen:
            pruefen()
        else:
            ap.print_help()
    except (GoogleFehler, OSError, ValueError) as e:
        sys.exit(f"Fehler: {e}")
