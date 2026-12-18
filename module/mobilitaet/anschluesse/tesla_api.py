#!/usr/bin/env python3
"""Lesender Zugang zum eigenen Tesla über die offizielle Fleet API (Region Europa). Nur Standardbibliothek.

Anmeldedaten liegen im macOS-Schlüsselbund (Dienst "wissen-tesla"). Dieser Code ruft nur Daten ab; Befehle ans Auto gibt es nicht,
und der virtuelle Schlüssel wird nicht im Auto hinterlegt. Das Recht für den Ladeverlauf heisst bei Tesla "vehicle_charging_cmds" und
umfasst auch Ladebefehle – ein Recht nur zum Lesen des Verlaufs bietet Tesla nicht an.

    tesla_api.py --einrichten   Client-ID/Secret aus developer.tesla.com eingeben, Domain registrieren, im Browser anmelden
    tesla_api.py --anmelden     nur die Anmeldung erneuern (Tesla: nach 3 Monaten ohne Nutzung nötig)
    tesla_api.py --pruefen      Verbindung testen

Angaben für die App bei Tesla: Origin https://<Domain> · Redirect-URI http://localhost:8765/callback
Öffentlicher Schlüssel: https://<Domain>/.well-known/appspecific/com.tesla.3p.public-key.pem (Domain: Einstellung tesla_domain)
"""
import argparse, fcntl, getpass, http.server, json, os, secrets, sys, time, urllib.error, urllib.parse, urllib.request, webbrowser

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/
from pfade import DATEN, EINSTELLUNGEN, REPO  # noqa: E402
import schluesselbund as SB  # noqa: E402


def _geheim_lesen(name, dienst):
    return SB.lesen(name, dienst)


def _geheim_schreiben(name, wert, dienst):
    SB.schreiben(name, wert, dienst)


def _http(url, methode="GET", daten=None, kopf=None, timeout=120):
    req = urllib.request.Request(url, data=daten, method=methode, headers=kopf or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

DIENST = "wissen-tesla"
DOMAIN = EINSTELLUNGEN["modul"]["mobilitaet"]["tesla_domain"]      # eigene Website mit dem öffentlichen Schlüssel (Einstellungen → Mobilität)
BASIS = "https://fleet-api.prd.eu.vn.cloud.tesla.com"
TOKEN_URL = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"
PORT = 8765
ZIEL = f"http://localhost:{PORT}/callback"
RECHTE = "openid offline_access vehicle_device_data vehicle_charging_cmds"
KOPF = {"User-Agent": "tesla-owner-client/1.0"}
SPERRE = os.path.join(DATEN, "tesla.lock")
EINRICHTEN = f"python3 '{os.path.abspath(__file__)}'"


class TeslaFehler(RuntimeError):
    def __init__(self, text, code=None):
        super().__init__(text)
        self.code = code


def _anfrage(url, methode="GET", daten=None, kopf=None):
    try:
        return _http(url, methode, daten, {**KOPF, **(kopf or {})}, timeout=60)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            d = json.loads(text)
            text = " ".join(str(d[k]) for k in ("error", "error_description", "txt") if d.get(k)) or text
        except (ValueError, AttributeError):
            pass
        raise TeslaFehler(f"Tesla meldet HTTP {e.code}: {text[:300]}", e.code) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise TeslaFehler(f"Tesla nicht erreichbar ({getattr(e, 'reason', e)})") from None


def _token(felder):
    return json.loads(_anfrage(TOKEN_URL, "POST", urllib.parse.urlencode(felder).encode()))


class Tesla:
    def __init__(self):
        self._zugang, self._bis = None, 0

    def token(self):
        if self._zugang and time.time() < self._bis - 120:
            return self._zugang
        # Jeder Refresh-Token gilt nur einmal: nie zwei Prozesse gleichzeitig erneuern lassen, den neuen sofort speichern
        os.makedirs(os.path.dirname(SPERRE), exist_ok=True)
        with open(SPERRE, "w") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            client, t = _geheim_lesen("client", DIENST), _geheim_lesen("token", DIENST)
            if not client or not t:
                raise TeslaFehler(f"Tesla-Zugang noch nicht eingerichtet. Einmalig im Terminal: {EINRICHTEN} --einrichten")
            try:
                a = _token({"grant_type": "refresh_token", "client_id": client["id"], "refresh_token": t["refresh_token"]})
            except TeslaFehler as e:
                if e.code in (400, 401):
                    raise TeslaFehler(f"{e}. Neu anmelden: {EINRICHTEN} --anmelden", e.code) from None
                raise
            _geheim_schreiben("token", {"refresh_token": a["refresh_token"]}, DIENST)
        self._zugang, self._bis = a["access_token"], time.time() + a.get("expires_in", 3600)
        return self._zugang

    def holen(self, pfad, params=None, roh=False):
        """Nur GET: lesende Abfrage."""
        url = BASIS + pfad + ("?" + urllib.parse.urlencode(params) if params else "")
        r = _anfrage(url, kopf={"Authorization": "Bearer " + self.token()})
        return r if roh else json.loads(r)


def registrieren(client):
    """Domain einmalig in der Region Europa anmelden (Tesla liest dabei den öffentlichen Schlüssel)."""
    p = _token({"grant_type": "client_credentials", "client_id": client["id"], "client_secret": client["secret"],
                "scope": "openid vehicle_device_data vehicle_charging_cmds", "audience": BASIS})
    if not DOMAIN:
        raise TeslaFehler("Zuerst unter Einstellungen → Verbindungen die Domain mit dem öffentlichen Schlüssel eintragen")
    _anfrage(BASIS + "/api/1/partner_accounts", "POST", json.dumps({"domain": DOMAIN}).encode(),
             {"Authorization": "Bearer " + p["access_token"], "Content-Type": "application/json"})


def anmelden(client):
    status, antwort = secrets.token_urlsafe(24), {}

    class Empfaenger(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            p = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            passt = u.path == "/callback" and secrets.compare_digest(p.get("state", ""), status)
            if passt:
                antwort.update(p)
            self.send_response(200 if passt else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if passt:
                self.wfile.write("<p>Fertig. Dieses Fenster kann zu, weiter geht es im Terminal.</p>".encode())

        def log_message(self, *a):
            pass

    with http.server.HTTPServer(("127.0.0.1", PORT), Empfaenger) as srv:
        srv.timeout = 5
        url = "https://auth.tesla.com/oauth2/v3/authorize?" + urllib.parse.urlencode({
            "client_id": client["id"], "redirect_uri": ZIEL, "response_type": "code", "scope": RECHTE, "state": status, "locale": "de-CH"})
        print(f"  Browser öffnet sich. Falls nicht, diese Adresse öffnen:\n  {url}\n", flush=True)
        webbrowser.open(url)
        ende = time.time() + 600
        while not antwort and time.time() < ende:
            srv.handle_request()
    if "code" not in antwort:
        raise TeslaFehler(f"Anmeldung nicht abgeschlossen ({antwort.get('error', 'Zeit abgelaufen')})")
    t = _token({"grant_type": "authorization_code", "client_id": client["id"], "client_secret": client["secret"],
                "code": antwort["code"], "audience": BASIS, "redirect_uri": ZIEL})
    if "refresh_token" not in t:
        raise TeslaFehler("Tesla hat keinen dauerhaften Zugang erteilt (Recht offline_access fehlt in der App)")
    _geheim_schreiben("token", {"refresh_token": t["refresh_token"]}, DIENST)


def main():
    ap = argparse.ArgumentParser(description="Tesla-Zugang einrichten oder prüfen")
    for x in ("einrichten", "anmelden", "pruefen"):
        ap.add_argument("--" + x, action="store_true")
    a = ap.parse_args()
    if a.einrichten:
        client = {"id": input("Client-ID: ").strip(), "secret": getpass.getpass("Client-Secret (bleibt unsichtbar): ").strip()}
        _geheim_schreiben("client", client, DIENST)
        print("1/2 Domain bei Tesla registrieren")
        registrieren(client)
        print("2/2 Anmelden")
        anmelden(client)
    elif a.anmelden:
        client = _geheim_lesen("client", DIENST)
        if not client:
            raise TeslaFehler(f"Zuerst: {EINRICHTEN} --einrichten")
        anmelden(client)
    elif not a.pruefen:
        return ap.print_help()
    print(f"Verbunden, {len(Tesla().holen('/api/1/vehicles').get('response') or [])} Fahrzeug(e) gefunden.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as e:
        sys.exit(f"Fehler: {e}")
