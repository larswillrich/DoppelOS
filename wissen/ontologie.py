#!/usr/bin/env python3
"""Ontologie (wissen/ontologie.yaml) laden und den Knowledge Graph daran messen – nur lesend.

    ~/.local/share/wissen/venv/bin/python wissen/ontologie.py              # Bericht: Unterklassen, Beziehungen, Eigenschaften
    ~/.local/share/wissen/venv/bin/python wissen/ontologie.py --beispiele  # dazu Beispiele für Verstöße (nur im Terminal)

Die Ontologie beschreibt das Schema (was es geben kann), der Graph die Fälle. Dieses Skript ändert nichts: Es zeigt, welche
Einträge welcher Unterklasse entsprechen, welche Beziehungen Typen verbinden, die die Ontologie nicht erlaubt (oder verkehrt
herum), und wie viele der frei benannten Eigenschaften eine Kern-Eigenschaft treffen.
"""
import collections, json, os, re, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ontologie.yaml")


def laden(pfad=PFAD):
    import yaml
    with open(pfad, encoding="utf-8") as f:
        o = yaml.safe_load(f)
    for p in (o.get("eigenschaften") or {}).values():
        p["_re"] = re.compile(p["muster"], re.I)
    for k in (o.get("klassen") or {}).values():
        for u in (k.get("unterklassen") or {}).values():
            e = u.get("erkennen") or {}
            if e.get("name"):
                e["_re"] = re.compile(e["name"], re.I)
    return o


def _passt_bereich(muster, bereich, unter):
    for m in muster or ():
        b, _, u = m.partition("/")
        if b == bereich and (u in ("*", "") or u == unter):
            return True
    return False


def unterklassen(db, o=None):
    """{entity_id: (klasse, unterklasse oder None)} – die erste passende Unterklasse in der Reihenfolge der Datei."""
    import graph as G
    o = o or laden()
    hp = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()
    haushalt = ({hp[0]} if hp else set()) | {f["id"] for f in G.familie(db)}
    def tab(sql):
        try:
            return {r[0]: r[1:] for r in db.execute(sql)}
        except sqlite3.OperationalError:
            return {}
    kat, rolle, art = tab("SELECT entity_id, bereich, unter FROM g_kategorien"), tab("SELECT entity_id, rolle FROM g_persona"), \
        tab("SELECT entity_id, art FROM g_zeit")
    out = {}
    for e, typ, name in db.execute("SELECT id, typ, name FROM g_entities"):
        bereich, unter = kat.get(e, (None, None))
        treffer = None
        for un, u in ((o["klassen"].get(typ) or {}).get("unterklassen") or {}).items():
            k = u.get("erkennen") or {}
            if (k.get("haushalt") and e in haushalt) or _passt_bereich(k.get("bereich"), bereich, unter) or \
                    (rolle.get(e, ("",))[0] or "") in (k.get("rolle") or ()) or (art.get(e, (None,))[0] in (k.get("vertragsart") or ())) or \
                    (k.get("_re") and k["_re"].search(name or "")):
                treffer = un
                break
        out[e] = (typ, treffer)
    return out


def eigenschaft(o, name, typ):
    """Kern-Eigenschaft zu einem frei benannten Attribut: (schlüssel, passt_zur_klasse) oder (None, False)."""
    passend = [s for s, p in o["eigenschaften"].items() if p["_re"].search(name)]
    for s in passend:                    # zuerst eine, die zur Klasse passt (Firmenadresse ≠ Wohnadresse)
        kl = o["eigenschaften"][s].get("klassen")
        if kl == "alle" or typ in (kl or ()):
            return s, True
    return (passend[0], False) if passend else (None, False)


def pruefen(db, o=None, beispiele=False, ausgabe=print):
    import graph as G
    o = o or laden()
    namen, typ = {}, {}
    for e, t, n in db.execute("SELECT id, typ, name FROM g_entities"):
        typ[e], namen[e] = t, n
    # 1. Unterklassen
    uk = unterklassen(db, o)
    ausgabe("Unterklassen (erkannt / Einträge):")
    je = collections.defaultdict(collections.Counter)
    for e, (k, u) in uk.items():
        je[k][u or "—"] += 1
    for k in o["klassen"]:
        c = je.get(k, collections.Counter())
        n = sum(c.values())
        ausgabe(f"  {k:13} {n - c['—']:5} / {n:<5} " + ", ".join(f"{u} {x}" for u, x in c.most_common() if u != "—")[:150])
    # 2. Beziehungen
    erlaubt = lambda feld, t: feld == "alle" or t in (feld or ())
    stat, bsp = collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for rid, s, t, d in db.execute(f"SELECT r.id, r.src, r.typ, r.dst FROM g_relations r WHERE {G.AKTIV}"):
        b = o["beziehungen"].get(t)
        if not b:
            stat[t]["unbekannt"] += 1
            continue
        ts, td = typ.get(s), typ.get(d)
        ok = erlaubt(b.get("von"), ts) and erlaubt(b.get("nach"), td) and (not b.get("gleiche_klasse") or ts == td)
        if ok:
            stat[t]["ok"] += 1
        elif erlaubt(b.get("von"), td) and erlaubt(b.get("nach"), ts) and not b.get("gleiche_klasse"):
            stat[t]["umgekehrt"] += 1
            bsp[t].append(("umgekehrt", s, d))
        else:
            stat[t]["falsch"] += 1
            bsp[t].append(("falsche Typen", s, d))
    gesamt = sum(sum(c.values()) for c in stat.values())
    ok = sum(c["ok"] for c in stat.values())
    ausgabe(f"\nBeziehungen: {ok} von {gesamt} passen ({ok * 100 // max(gesamt, 1)} %) · verkehrt herum "
            f"{sum(c['umgekehrt'] for c in stat.values())} · falsche Typen {sum(c['falsch'] for c in stat.values())} · "
            f"unbekannter Typ {sum(c['unbekannt'] for c in stat.values())}")
    for t, c in sorted(stat.items(), key=lambda x: -(x[1]["falsch"] + x[1]["umgekehrt"])):
        fehler = c["falsch"] + c["umgekehrt"]
        if fehler:
            n = sum(c.values())
            ausgabe(f"  {t:24} {fehler:4} von {n:5} ({fehler * 100 // n:2} %)  falsch {c['falsch']}, verkehrt {c['umgekehrt']}")
            if beispiele:
                for art, s, d in bsp[t][:3]:
                    ausgabe(f"      {art}: {typ.get(s)} «{(namen.get(s) or '')[:40]}» → {typ.get(d)} «{(namen.get(d) or '')[:40]}»")
    # 3. Eigenschaften
    treffer, falsche_klasse, frei = collections.Counter(), 0, collections.Counter()
    n = 0
    for e, a in db.execute("SELECT id, attrs FROM g_entities WHERE attrs IS NOT NULL AND attrs != '{}'"):
        for k in json.loads(a):
            n += 1
            s, passt = eigenschaft(o, k, typ.get(e))
            if s:
                treffer[s] += 1
                falsche_klasse += not passt
            else:
                frei[re.sub(r"\s*\(.*?\)|\d+", "", k).strip().lower()] += 1
    t = sum(treffer.values())
    ausgabe(f"\nEigenschaften: {t} von {n} Werten ({t * 100 // max(n, 1)} %) treffen eine der {len(o['eigenschaften'])} "
            f"Kern-Eigenschaften (davon {falsche_klasse} an einer Klasse, für die sie nicht vorgesehen ist).")
    ausgabe("  häufigste: " + ", ".join(f"{s} {c}" for s, c in treffer.most_common(12)))
    ausgabe("  ohne Kern-Eigenschaft, häufigste Namen: " + ", ".join(f"{s} {c}" for s, c in frei.most_common(15)))
    return {"beziehungen": dict(stat), "eigenschaften_abgedeckt": t, "eigenschaften_gesamt": n}


if __name__ == "__main__":
    import wissen as W
    pruefen(W.connect(), beispiele="--beispiele" in sys.argv)
