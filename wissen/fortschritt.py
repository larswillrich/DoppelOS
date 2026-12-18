"""Einheitliche Fortschrittsanzeige für die Ablage-Skripte (nur Standardbibliothek: läuft mit python3 und dem Wissens-venv).

    from fortschritt import Balken, abschnitt

    with abschnitt("Knowledge Graph"):                       # ▸ Knowledge Graph … ✔ Knowledge Graph · 12 min 3 s
        b = Balken("Graph", gesamt=1113, einheit="Dok.")
        for …:
            b.weiter(3, info="datei.pdf")                    # ███████░░░░ 412/1113 37% · 9.1/min · noch ~1 h 15 min · ⏱ 45:10 · datei.pdf
            b.meldung("  ✖ Fehler bei …")                    # erscheint über dem Balken, der Balken bleibt unten stehen
        b.ende("1113 Dokumente erfasst")                     # ✔ Graph · 1113/1113 · 2 h 3 min · 1113 Dokumente erfasst

Im Terminal ist der Balken eine Zeile, die sich laufend aktualisiert; die Laufzeit tickt jede Sekunde weiter, damit man auch
bei langen Modell-Aufrufen sieht, dass etwas passiert. Ohne Terminal (Umleitung in eine Datei) gibt es nur alle 10 % eine Zeile.

Statusdatei für die Menüleisten-App (DoppelOS): Ist ABLAGE_STATUS gesetzt (macht Ablage-Komplett.command), schreiben Balken
und Abschnitte ihren Stand höchstens zweimal pro Sekunde als JSON dorthin. Ablage-Komplett.command meldet die Schritte über
    python3 wissen/fortschritt.py status start|schritt|schritt_ende|ende …
"""
import fcntl, json, os, shutil, sys, threading, time
from contextlib import contextmanager

STATUS = os.environ.get("ABLAGE_STATUS")


def status_aendern(fn):
    """Statusdatei unter Dateisperre lesen, mit fn(dict) ändern und atomar zurückschreiben (nur wenn ABLAGE_STATUS gesetzt)."""
    if not STATUS:
        return
    try:
        os.makedirs(os.path.dirname(STATUS), exist_ok=True)
        with open(STATUS + ".lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                with open(STATUS) as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            fn(d)
            tmp = STATUS + ".tmp"
            with open(tmp, "w") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, STATUS)
    except OSError:
        pass   # Anzeige ist nie wichtiger als die Ablage selbst

TTY = sys.stdout.isatty()
VOLL, LEER = "█", "░"
_aktiv = None          # gerade sichtbarer Balken (für print-Aufrufe aus anderen Stellen)


def dauer(sek):
    sek = int(sek)
    if sek < 60:
        return f"{sek} s"
    if sek < 3600:
        return f"{sek // 60} min {sek % 60:02d} s"
    return f"{sek // 3600} h {sek % 3600 // 60:02d} min"


def _uhr(sek):
    sek = int(sek)
    return f"{sek // 3600}:{sek % 3600 // 60:02d}:{sek % 60:02d}" if sek >= 3600 else f"{sek // 60}:{sek % 60:02d}"


class Balken:
    def __init__(self, titel, gesamt, einheit=""):
        global _aktiv
        self.titel, self.gesamt, self.einheit = titel, max(0, int(gesamt)), einheit
        self.done, self.info, self.t0 = 0, "", time.time()
        self._lock, self._stop, self._letzte_stufe, self._fertig = threading.Lock(), threading.Event(), -1, False
        self._status_t = 0.0
        _aktiv = self
        if TTY:
            threading.Thread(target=self._ticker, daemon=True).start()
        self._zeichnen()

    # ------------------------------------------------------------ öffentlich
    def weiter(self, n=1, info=None):
        with self._lock:
            self.done = min(self.gesamt or self.done + n, self.done + n)
            if info is not None:
                self.info = info
        self._zeichnen()

    def meldung(self, text):
        """Eine Zeile ausgeben, ohne den Balken zu zerreißen."""
        with self._lock:
            if TTY:
                sys.stdout.write("\r\033[K")
            print(text, flush=True)
        self._zeichnen()

    def ende(self, text="", ok=True):
        global _aktiv
        if self._fertig:
            return
        self._fertig = True
        self._stop.set()
        with self._lock:
            zeile = (f"  {'✔' if ok else '✖'} {self.titel} · {self.done}/{self.gesamt}"
                     f"{(' ' + self.einheit) if self.einheit else ''} · {dauer(time.time() - self.t0)}"
                     + (f" · {text}" if text else ""))
            if TTY:
                sys.stdout.write("\r\033[K")
            print(zeile, flush=True)
        _aktiv = None
        fertig = {"titel": self.titel, "done": self.done, "gesamt": self.gesamt, "einheit": self.einheit, "ok": ok,
                  "text": text, "dauer": dauer(time.time() - self.t0)}
        status_aendern(lambda d: (d.__setitem__("balken", None),
                                  d.setdefault("balken_fertig", []).append(fertig)))

    # ------------------------------------------------------------ intern
    def _zeile(self):
        el = time.time() - self.t0
        g = self.gesamt or 1
        anteil = min(1.0, self.done / g)
        rate = self.done / el * 60 if el > 1 and self.done else 0
        rest = (g - self.done) / (self.done / el) if self.done and el > 1 else None
        breite = shutil.get_terminal_size((100, 20)).columns
        balken_breite = 24 if breite >= 90 else 12
        voll = int(anteil * balken_breite)
        teile = [f"  {self.titel} {VOLL * voll}{LEER * (balken_breite - voll)} {self.done}/{self.gesamt} {anteil:4.0%}"]
        if rate:
            teile.append(f"{rate:.1f}/min")
        if rest is not None and self.done < g:
            teile.append(f"noch ~{dauer(rest)}")
        teile.append(f"⏱ {_uhr(el)}")
        if self.info:
            teile.append(self.info)
        zeile = " · ".join(teile)
        return zeile if len(zeile) <= breite - 1 else zeile[:breite - 2] + "…"

    def _status(self):
        if not STATUS or time.time() - self._status_t < 0.5:
            return
        self._status_t = time.time()
        b = {"titel": self.titel, "done": self.done, "gesamt": self.gesamt, "einheit": self.einheit,
             "info": self.info, "t0": self.t0}
        status_aendern(lambda d: d.__setitem__("balken", b))

    def _zeichnen(self):
        if self._fertig:
            return
        self._status()
        with self._lock:
            if TTY:
                sys.stdout.write("\r\033[K" + self._zeile())
                sys.stdout.flush()
            else:
                stufe = int(self.done / (self.gesamt or 1) * 10)
                if stufe != self._letzte_stufe:
                    self._letzte_stufe = stufe
                    print(self._zeile(), flush=True)

    def _ticker(self):
        while not self._stop.wait(1.0):
            self._zeichnen()


def meldung(text):
    """print(), das einen gerade sichtbaren Balken nicht zerreißt."""
    (_aktiv.meldung if _aktiv else lambda t: print(t, flush=True))(text)


@contextmanager
def abschnitt(titel):
    """▸ Titel … ✔ Titel · Dauer (bzw. ✖ bei Fehler/Abbruch)."""
    t0 = time.time()
    print(f"\n▸ {titel}", flush=True)
    status_aendern(lambda d: d.__setitem__("abschnitt", titel))
    try:
        yield
    except BaseException:
        if _aktiv:
            _aktiv.ende("abgebrochen", ok=False)
        print(f"✖ {titel} · {dauer(time.time() - t0)}", flush=True)
        raise
    print(f"✔ {titel} · {dauer(time.time() - t0)}", flush=True)


# ------------------------------------------------------------------ Kommandozeile für Ablage-Komplett.command
def _cli(args):
    jetzt = time.time()
    cmd = args[0] if args else ""
    if cmd == "start":                       # start <pid>
        def f(d):
            d.clear()
            d.update(pid=int(args[1]), start=jetzt, ende=None, schritt=0, schritte={}, balken=None,
                     balken_fertig=[], abschnitt="", offen=[], meldung="", gesamt="")
    elif cmd == "schritt":                   # schritt <nr> <titel>
        def f(d):
            d["schritt"] = int(args[1])
            d["balken"], d["balken_fertig"], d["abschnitt"] = None, [], ""
            d.setdefault("schritte", {})[args[1]] = {"titel": args[2], "status": "laeuft", "t0": jetzt, "text": "", "dauer": ""}
    elif cmd == "schritt_ende":              # schritt_ende <nr> <exitcode> <text> <dauer>
        def f(d):
            code = int(args[2])
            st = "ok" if code == 0 else "abbruch" if code == 130 else "warnung"
            d.setdefault("schritte", {}).setdefault(args[1], {}).update(status=st, text=args[3], dauer=args[4], t1=jetzt)
            d["balken"] = None
    elif cmd == "ende":                      # ende <gesamtdauer> <meldung> [offen …]
        def f(d):
            d.update(ende=jetzt, gesamt=args[1], meldung=args[2], offen=list(args[3:]), balken=None)
    else:
        sys.exit("fortschritt.py status start|schritt|schritt_ende|ende …")
    status_aendern(f)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "status":
    _cli(sys.argv[2:])
