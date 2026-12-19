#!/usr/bin/env python3
"""Wissensdatenbank aktualisieren (manuell aufrufen, im Ablageordner):

    ./wissen_aktualisieren.py            # neue/geänderte Dateien indexieren, verschobene umtragen, gelöschte entfernen
    ./wissen_aktualisieren.py --status   # nur Stand anzeigen
    ./wissen_aktualisieren.py --suche "Kündigung Wohnung Zürich"   # Testsuche im Terminal
    ./wissen_aktualisieren.py --wiederherstellen   # lokalen Index aus der Drive-Sicherung zurückholen
    ./wissen_aktualisieren.py --graph    # Knowledge Graph: noch nicht erfasste Dokumente mit dem Modell extrahieren (fortsetzbar)
        [--bereich personal/06_Insurance] [--limit 50]
    ./wissen_aktualisieren.py --vertiefen  # Dokumente, die bisher nur teilweise gelesen wurden, vollständig neu extrahieren (gleiche Filter)
    ./wissen_aktualisieren.py --fristen  # offene Fristen/To-dos aus dem Graph anzeigen

Index: ~/.local/share/wissen/index.sqlite (Sicherung: _System/Wissen/index-backup.sqlite)  ·  Embeddings lokal über Ollama (bge-m3)  ·  Code: ~/dev/DoppelOS/wissen/wissen.py
"""
import argparse, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "wissen"))
if __name__ == "__main__":
    import pfade
    pfade.in_umgebung()
import wissen as W  # noqa: E402
import graph as G  # noqa: E402
import nachbereitung  # noqa: E402
from fortschritt import Balken  # noqa: E402


def prepare(item):
    rel, full = item
    try:
        st = os.stat(full)
        if os.path.splitext(rel)[1].lower() not in W.NAME_ONLY_EXT:
            W.lesen.sicherstellen(full)
        digest = W.file_hash(full)
        ext = os.path.splitext(rel)[1].lower()
        text = W.extract_text(full) if ext not in W.NAME_ONLY_EXT else ""
        return rel, full, st, digest, text, None
    except Exception as e:
        return rel, full, None, None, "", str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--suche")
    ap.add_argument("--neu", action="store_true", help="Index komplett neu aufbauen")
    ap.add_argument("--wiederherstellen", action="store_true", help="lokalen Index aus der Drive-Sicherung zurückholen")
    ap.add_argument("--fehlende-entfernen", action="store_true", help="auch dann aufräumen, wenn über die Hälfte der indexierten Dateien fehlt")
    ap.add_argument("--sichern", action="store_true", help="nur Sicherung ins Drive schreiben")
    ap.add_argument("--graph", action="store_true", help="Knowledge Graph für ausstehende Dokumente extrahieren")
    ap.add_argument("--vertiefen", action="store_true", help="nur teilweise gelesene Dokumente vollständig neu extrahieren")
    ap.add_argument("--bereich", help="mit --graph: nur Pfade, die das enthalten")
    ap.add_argument("--limit", type=int, help="mit --graph: höchstens so viele Dokumente")
    ap.add_argument("--parallel", type=int, default=G.PARALLEL, help="mit --graph/--vertiefen: gleichzeitige Modell-Aufrufe")
    ap.add_argument("--fristen", action="store_true", help="offene Fristen/To-dos anzeigen")
    ap.add_argument("--aenderungen", action="store_true", help="automatische Änderungen am Graph anzeigen (umgehängt, Angebot abgeschlossen)")
    ap.add_argument("--zuruecknehmen", type=int, metavar="ID", help="eine Änderung aus --aenderungen rückgängig machen")
    ap.add_argument("--ohne-text-neu", action="store_true",
                    help="Dateien ohne Text erneut lesen: PDFs, Bilder (OCR), XPS, Notability-.note, alte Excel/PowerPoint, .ods, draw.io, "
                         "Archive (z.B. nachdem Passwörter im Schlüsselbund-Eintrag 'wissen-pdf' ergänzt wurden oder ein Extraktor dazukam)")
    args = ap.parse_args()

    if args.wiederherstellen:
        print(f"Wiederhergestellt: {W.restore()}  (aus {W.BACKUP_PATH})")
        print(json.dumps(W.status(W.connect()), ensure_ascii=False, indent=2)); return
    if args.neu:
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(W.DB_PATH + suffix):
                os.remove(W.DB_PATH + suffix)
    elif not os.path.exists(W.DB_PATH) and os.path.exists(W.BACKUP_PATH):
        print("Kein lokaler Index – übernehme Sicherung aus dem Drive.")
    db = W.connect()
    if args.sichern:
        print(f"Sicherung geschrieben: {W.backup(db)}"); return
    if args.status:
        print(json.dumps(W.status(db), ensure_ascii=False, indent=2)); return
    if args.aenderungen:
        for a in G.aenderungen(db):
            print(f"[{a['id']}] {a['am']} · {a['art']} · {a['status']} · {a['aussage']}\n      {a['quelle']} · {a['notiz']}")
        return
    if args.zuruecknehmen:
        print(G.aenderung_zuruecknehmen(db, args.zuruecknehmen))
        nachbereitung.zeit.ableiten(db); G.write_status(db)
        return
    if args.fristen:
        for f in G.fristen(db):
            print(f"[{f['id']}] {'ÜBERFÄLLIG ' if f['ueberfaellig'] else ''}{f['datum'] or 'ohne Datum'} · {f['was']}"
                  + (f" · {f['betrag']}" if f['betrag'] else "") + f"\n      {f['quelle']}")
        return
    if args.graph or args.vertiefen:
        rows = (G.unvollstaendig if args.vertiefen else G.pending)(db, bereich=args.bereich)[:args.limit or None]
        print(f"Knowledge Graph: {len(rows)} Dokument(e) ausstehend · Stand {json.dumps(G.stats(db), ensure_ascii=False)}", flush=True)
        if rows:
            b = Balken("Graph", len(rows), "Dok.")
            done, fehler = G.extract(db, rows, parallel=args.parallel, fortschritt=lambda n, pfad: b.weiter(n, info=pfad),
                                     log=lambda m: b.meldung("  ✖ " + m.strip()) if "Fehler" in m or "Abbruch" in m else None)
            b.ende(f"{done} erfasst" + (f", {len(fehler)} Paket(e) fehlgeschlagen" if fehler else ""), ok=not fehler)
            print(f"\nFertig: {done} Dokument(e) extrahiert, {len(fehler)} Paket(e) fehlgeschlagen. Verbrauch: {G.llm.VERBRAUCH}")
        nachbereitung.nachfuehren(db, parallel=args.parallel)     # Bereich, Firmengruppe, Zugehörigkeit, aktuell oder ehemalig
        G.write_status(db)
        print(f"Status: {G.STATUS_PATH}")
        if rows:
            print(f"Sicherung ins Drive: {W.backup(db)}")
        print(json.dumps(G.stats(db), ensure_ascii=False, indent=2))
        return
    if args.suche:
        for d in W.search(db, args.suche):
            print(f"\n{d['score']:.4f}  {d['pfad']}  {d['datum']}\n    " + d["abschnitte"][0][:300].replace("\n", " "))
        return

    W.ensure_ollama()
    print("  Erfasse Dateien …", flush=True)
    on_disk = dict(W.iter_files())
    known = {p: (i, s, m, h) for i, p, s, m, h in db.execute("SELECT id, path, size, mtime, hash FROM docs")}

    erzwingen = set()
    if args.ohne_text_neu:
        erzwingen = {p for p, e in db.execute("SELECT path, ext FROM docs WHERE COALESCE(text_len, 0)=0") if e in W.NEU_LESEN_EXT and p in on_disk}
    todo = [(rel, full) for rel, full in on_disk.items()
            if rel in erzwingen or rel not in known or known[rel][1] != os.path.getsize(full) or abs(known[rel][2] - os.path.getmtime(full)) > 1]
    # Wichtiges zuerst: Persönliches und Berufs-Unterlagen vor Studien-/Buch-/Backup-Material
    prio = lambda rel: (G.vorrang(rel), rel)
    todo.sort(key=lambda it: prio(it[0]))
    gone = {p: v for p, v in known.items() if p not in on_disk}
    if len(gone) > 200 and len(gone) > len(known) // 2 and not args.fehlende_entfernen:
        print(f"✖ {len(gone)} von {len(known)} indexierten Dateien fehlen in {W.DRIVE}. Wahrscheinlich ist der Ablageordner falsch eingestellt oder "
              "nicht synchronisiert; es wurde nichts geändert.\n  Stimmt der Ordner, einmal mit --fehlende-entfernen starten. Für eine andere Ablage "
              "unter Einstellungen → Daten auch einen eigenen Ort für die Wissensdatenbank wählen.")
        return 1
    gone_by_hash = {v[3]: (p, v[0]) for p, v in gone.items()}
    print(f"  {len(on_disk)} Dateien im Drive · {len(known)} im Index · {len(todo)} neu/geändert · {len(gone)} nicht mehr am alten Ort",
          flush=True)
    balken = Balken("Index", len(todo), "Dateien") if todo else None

    t0, done, moved, chunks_total, errors = time.time(), 0, 0, 0, []
    with ThreadPoolExecutor(6) as ex:
        for rel, full, st, digest, text, err in ex.map(prepare, todo):
            done += 1
            balken.weiter(1, info=os.path.basename(rel))
            if err:
                errors.append((rel, err)); continue
            # verschoben/umbenannt? -> nur umtragen
            if rel not in known and digest in gone_by_hash:
                old_path, doc_id = gone_by_hash.pop(digest)
                gone.pop(old_path, None)
                W.retitle_doc(db, doc_id, rel)
                db.execute("UPDATE docs SET size=?, mtime=? WHERE id=?", (st.st_size, st.st_mtime, doc_id))
                moved += 1
            elif rel in erzwingen and not text.strip():      # auch neu gelesen ohne Text: Eintrag unverändert lassen
                continue
            else:
                if rel in known:
                    if known[rel][3] == digest and rel not in erzwingen:      # nur Zeitstempel geändert
                        db.execute("UPDATE docs SET size=?, mtime=? WHERE id=?", (st.st_size, st.st_mtime, known[rel][0]))
                        db.commit(); continue
                    W.delete_doc(db, known[rel][0])
                chunks = W.chunk_text(rel, text)
                vecs = []
                for i in range(0, len(chunks), 16):
                    vecs += W.embed(chunks[i:i + 16])
                area, date, title = W.meta_for(rel)
                doc_id = db.execute("INSERT INTO docs(path,hash,size,mtime,ext,area,date,title,n_chunks,text_len,indexed_at) "
                                    "VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now'))",
                                    (rel, digest, st.st_size, st.st_mtime, os.path.splitext(rel)[1].lower(),
                                     area, date, title, len(chunks), len(text))).lastrowid
                for seq, (c, v) in enumerate(zip(chunks, vecs)):
                    cid = db.execute("INSERT INTO chunks(doc_id,seq,text) VALUES(?,?,?)", (doc_id, seq, c)).lastrowid
                    db.execute("INSERT INTO vec_chunks(rowid, embedding) VALUES(?, ?)", (cid, W.sqlite_vec.serialize_float32(v)))
                    db.execute("INSERT INTO fts_chunks(rowid, text) VALUES(?, ?)", (cid, c))
                chunks_total += len(chunks)
            db.commit()

    for p, (doc_id, *_ ) in gone.items():
        W.delete_doc(db, doc_id)
    db.commit()
    ergebnis = (f"{done - len(errors) - moved} indexiert · {moved} verschoben · {len(gone)} entfernt · {chunks_total} Abschnitte"
                + (f" · {len(errors)} Fehler" if errors else ""))
    if balken:
        balken.ende(ergebnis, ok=not errors)
    else:
        print(f"  Nichts Neues · {len(gone)} entfernt" if gone else "  Nichts Neues.")
    for rel, err in errors[:20]:
        print(f"  ✖ {rel}: {err}")
    if todo or gone or W.backup_veraltet():
        print(f"  Sicherung ins Drive geschrieben ({os.path.basename(W.backup(db))})")
    st = W.status(db)
    print("  Index: " + " · ".join(f"{k}: {v}" for k, v in st.items() if k != "index_datei" and not isinstance(v, (dict, list))))
    return 1 if errors else 0      # nicht gelesene Dateien fehlen im Index und kommen beim nächsten Lauf wieder dran


if __name__ == "__main__":
    sys.exit(main())
