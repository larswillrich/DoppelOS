// DoppelOS – Menüleisten-App für Ablage-Komplett.command
// Klick aufs Symbol öffnet ein Popover: Start/Abbrechen, die vier Schritte, Live-Ladebalken, Ausgabe und Ergebnis.
// Der Lauf startet ohne Terminal (eigene Prozessgruppe, Ausgabe nach ~/.local/share/wissen/ablage_ausgabe.log).
// Den Stand liest die App aus ABLAGE_STATUS (JSON, schreibt fortschritt.py) – auch bei Läufen, die per Doppelklick im Terminal laufen.
// Bauen und installieren: menueleiste/installieren.sh (im Repository)
import AppKit
import SwiftUI
import Combine

let HOME = NSHomeDirectory()
// Code liegt im Repository (Pfad trägt installieren.sh in die Info.plist ein), Daten im Ablageordner aus den Einstellungen.
let REPO = Bundle.main.object(forInfoDictionaryKey: "AblageRepo") as? String ?? HOME + "/dev/DoppelOS"
let APP = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String ?? "DoppelOS"     // Name aus den Einstellungen
let BEFEHL = REPO + "/Ablage-Komplett.command"
let EINSTELLUNGEN = ProcessInfo.processInfo.environment["DOPPELOS_EINSTELLUNGEN"] ?? HOME + "/.local/share/doppelos/einstellungen.json"
let PROFILBILD = (EINSTELLUNGEN as NSString).deletingLastPathComponent + "/profilbild.jpg"
let STATUS = ProcessInfo.processInfo.environment["ABLAGE_STATUS"] ?? HOME + "/.local/share/wissen/ablage_status.json"
let AUSGABE = ProcessInfo.processInfo.environment["ABLAGE_AUSGABE"] ?? HOME + "/.local/share/wissen/ablage_ausgabe.log"

let ANFRAGE = (STATUS as NSString).deletingLastPathComponent + "/ablage_anfrage"     // legt die Website an, wenn neue Dateien warten (wissen/ablauf.py)

let SCHRITTE: [(titel: String, symbol: String)] = [
    ("Mails & Finanzen abrufen", "envelope.badge"),
    ("Dateien einsortieren", "tray.full"),
    ("Wissensdatenbank", "books.vertical"),
    ("Graph & Analyse", "point.3.connected.trianglepath.dotted"),
]

// MARK: - Einstellungen (pflegt die Website unter #/einstellungen, hier nur gelesen)

/// Knopf eines eingeschalteten Moduls (modul.json → menueleiste); dienste.py schreibt die Liste nach module.json neben die Einstellungen.
struct Knopf: Equatable {
    var titel = "", symbol = "", ziel = "", hilfe = ""
}
let MODULE_DATEI = (EINSTELLUNGEN as NSString).deletingLastPathComponent + "/module.json"

struct Profil: Equatable {
    var name = "", sprache = "de", ordner = "", eingerichtet = false, mails = true, knoepfe: [Knopf] = [], nachholenAb = ""

    static func lesen() -> Profil {
        guard let data = FileManager.default.contents(atPath: EINSTELLUNGEN),
              let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return Profil() }
        let ablage = d["ablage"] as? [String: Any], person = d["profil"] as? [String: Any], mail = d["mails"] as? [String: Any]
        let ordner = ProcessInfo.processInfo.environment["ABLAGE_DRIVE"] ?? (text(ablage?["ordner"]) as NSString).expandingTildeInPath
        let module = d["module"] as? [String: Any], en = text(d["sprache"]) == "en"
        return Profil(name: text(person?["name"]), sprache: en ? "en" : "de", ordner: ordner,
                      eingerichtet: (d["eingerichtet"] as? Bool) ?? false,
                      mails: ((d["schritte"] as? [String: Any])?["mails"] as? Bool ?? false) && (module?["google"] as? Bool ?? true),
                      knoepfe: knoepfeLesen(en), nachholenAb: String(text(mail?["nachholen_ab"]).prefix(4)))
    }
    static func knoepfeLesen(_ en: Bool) -> [Knopf] {
        guard let data = FileManager.default.contents(atPath: MODULE_DATEI),
              let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let liste = d["knoepfe"] as? [[String: Any]] else { return [] }
        return liste.map { k in
            Knopf(titel: text(k[en ? "titel_en" : "titel"]).isEmpty ? text(k["titel"]) : text(k[en ? "titel_en" : "titel"]),
                  symbol: text(k["symbol"]), ziel: text(k["ziel"]),
                  hilfe: text(k[en ? "hilfe_en" : "hilfe"]).isEmpty ? text(k["hilfe"]) : text(k[en ? "hilfe_en" : "hilfe"]))
        }
    }
    var initialen: String {
        let w = name.split(whereSeparator: { " -".contains($0) }).compactMap(\.first)
        return w.count > 1 ? "\(w.first!)\(w.last!)".uppercased() : w.map(String.init).joined().uppercased()
    }
}

var ENGLISCH = false
let EN = [
    "Mails & Finanzen abrufen": "Fetch mail & finances", "Dateien einsortieren": "File documents", "Wissensdatenbank": "Knowledge base",
    "Graph & Analyse": "Graph & analysis", "Ablage komplett": "Full filing run", "Abbrechen": "Cancel", "Starten": "Start", "Einrichten": "Set up",
    "Bereit": "Ready", "Noch nicht eingerichtet": "Not set up yet", "Schritt": "Step", "läuft seit": "running for", "Letzter Lauf": "Last run",
    "Lauf beendet": "Run finished", "Ausgabe": "Output", "noch": "left", "Leitstand": "Cockpit",
    "Leitstand öffnen": "Open the cockpit",
    "Laufprotokoll": "Run log", "Mails nachholen": "Catch up on mail", "Mail-Rückstand nachholen (langer Lauf im Terminal-Fenster, jederzeit abbrechbar), ab": "Catch up on the mail backlog (long run in a Terminal window, can be cancelled at any time), from",
    "Profil und Einstellungen": "Profile and settings", "Einstellungen …": "Settings …", "Ablage": "Filing",
    "Claude-Sitzung im Terminal (CLI)": "Claude session in Terminal (CLI)", "Claude-Sitzung in der Desktop-App": "Claude session in the desktop app",
    "To-dos von Claude abarbeiten lassen": "Let Claude work through to-dos",
]
/// Beschriftung in der gewählten Sprache. Meldungen aus den Läufen bleiben deutsch.
func T(_ s: String) -> String { ENGLISCH ? EN[s] ?? s : s }

// MARK: - Status aus JSON

struct Balken {
    var titel = "", done = 0, gesamt = 0, einheit = "", info = "", t0 = 0.0
    var anteil: Double { gesamt > 0 ? min(1, Double(done) / Double(gesamt)) : 0 }
}
struct FertigerBalken: Identifiable { let id = UUID(); var titel = "", text = "", dauer = "", ok = true, done = 0, gesamt = 0 }
struct Schritt { var status = "", text = "", dauer = "", t0 = 0.0 }

func zahl(_ v: Any?) -> Double { (v as? NSNumber)?.doubleValue ?? 0 }
func text(_ v: Any?) -> String { v as? String ?? "" }

func dauer(_ s: Double) -> String {
    let s = Int(max(0, s))
    if s < 60 { return "\(s) s" }
    if s < 3600 { return String(format: "%d:%02d min", s / 60, s % 60) }
    return String(format: "%d h %02d min", s / 3600, s % 3600 / 60)
}

final class Modell: ObservableObject {
    @Published var laeuft = false
    @Published var pid: pid_t = 0
    @Published var start = 0.0
    @Published var ende = 0.0
    @Published var aktuellerSchritt = 0
    @Published var schritte: [Int: Schritt] = [:]
    @Published var balken: Balken? = nil
    @Published var fertigeBalken: [FertigerBalken] = []
    @Published var abschnitt = ""
    @Published var meldung = ""
    @Published var updateFehler = ""
    @Published var gesamt = ""
    @Published var offen: [String] = []
    @Published var ausgabe: [String] = []
    @Published var jetzt = Date().timeIntervalSince1970
    @Published var ausgabeOffen = false
    @Published var profil = Profil()
    @Published var foto: NSImage? = nil
    private var fotoStand: Date? = nil
    var eigenerProzess: pid_t = 0
    private var timer: Timer?

    init() {
        lesen()
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.lesen(); self?.anfragePruefen() }
    }

    func lesen() {
        let fehler = (try? String(contentsOfFile: HOME + "/.local/share/wissen/ablage-updatefehler", encoding: .utf8)) ?? ""
        if updateFehler != fehler { updateFehler = fehler }
        jetzt = Date().timeIntervalSince1970
        let p = Profil.lesen()
        ENGLISCH = p.sprache == "en"
        if profil != p { profil = p }
        let stand = (try? FileManager.default.attributesOfItem(atPath: PROFILBILD))?[.modificationDate] as? Date
        if stand != fotoStand { fotoStand = stand; foto = stand == nil ? nil : NSImage(data: FileManager.default.contents(atPath: PROFILBILD) ?? Data()) }
        guard let data = FileManager.default.contents(atPath: STATUS),
              let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            laeuft = eigenerProzess > 0; return
        }
        pid = pid_t(zahl(d["pid"]))
        start = zahl(d["start"]); ende = zahl(d["ende"])
        let lebt = pid > 0 && kill(pid, 0) == 0
        laeuft = (ende == 0 && lebt) || eigenerProzess > 0
        aktuellerSchritt = Int(zahl(d["schritt"]))
        var s: [Int: Schritt] = [:]
        for (k, v) in (d["schritte"] as? [String: Any]) ?? [:] {
            guard let n = Int(k), let o = v as? [String: Any] else { continue }
            s[n] = Schritt(status: text(o["status"]), text: text(o["text"]), dauer: text(o["dauer"]), t0: zahl(o["t0"]))
        }
        schritte = s
        if let b = d["balken"] as? [String: Any] {
            balken = Balken(titel: text(b["titel"]), done: Int(zahl(b["done"])), gesamt: Int(zahl(b["gesamt"])),
                            einheit: text(b["einheit"]), info: text(b["info"]), t0: zahl(b["t0"]))
        } else { balken = nil }
        fertigeBalken = ((d["balken_fertig"] as? [[String: Any]]) ?? []).map {
            FertigerBalken(titel: text($0["titel"]), text: text($0["text"]), dauer: text($0["dauer"]),
                           ok: ($0["ok"] as? Bool) ?? true, done: Int(zahl($0["done"])), gesamt: Int(zahl($0["gesamt"])))
        }
        abschnitt = text(d["abschnitt"])
        meldung = text(d["meldung"]); gesamt = text(d["gesamt"])
        offen = (d["offen"] as? [String]) ?? []
        ausgabeLesen()
    }

    func ausgabeLesen() {
        guard let h = FileHandle(forReadingAtPath: AUSGABE) else { ausgabe = []; return }
        defer { try? h.close() }
        let ende = h.seekToEndOfFile()
        h.seek(toFileOffset: ende > 12000 ? ende - 12000 : 0)
        let roh = String(decoding: h.readDataToEndOfFile(), as: UTF8.self)
        let ohneAnsi = roh.replacingOccurrences(of: "\u{1B}\\[[0-9;?]*[A-Za-z]", with: "", options: .regularExpression)
        ausgabe = ohneAnsi.split(whereSeparator: { $0 == "\n" || $0 == "\r" })
            .map(String.init).filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty && !$0.hasPrefix("━") }
            .suffix(40)
    }

    // Status eines Schritts für die Anzeige (ein „laeuft“ ohne lebenden Prozess war ein Absturz)
    func zustand(_ n: Int) -> String {
        guard let s = schritte[n] else { return "offen" }
        if s.status == "laeuft" && !laeuft { return "abbruch" }
        return s.status
    }

    var gesamtAnteil: Double {
        guard laeuft, aktuellerSchritt > 0 else { return 0 }
        let fertig = Double(aktuellerSchritt - 1) + (zustand(aktuellerSchritt) == "laeuft" ? (balken?.anteil ?? 0) : 1)
        return min(1, fertig / 4)
    }

    // MARK: Start / Abbruch

    /// Die Website bittet um einen Lauf: Datei wegnehmen und starten; eine liegen gebliebene (älter als 20 s) zählt nicht mehr.
    func anfragePruefen() {
        guard let a = try? FileManager.default.attributesOfItem(atPath: ANFRAGE), let am = a[.modificationDate] as? Date else { return }
        try? FileManager.default.removeItem(atPath: ANFRAGE)
        if Date().timeIntervalSince(am) < 20 { starten() }
    }

    func starten() {
        guard !laeuft else { return }
        try? FileManager.default.createDirectory(atPath: (AUSGABE as NSString).deletingLastPathComponent,
                                                 withIntermediateDirectories: true)
        var attr = posix_spawnattr_t(bitPattern: 0)
        posix_spawnattr_init(&attr)
        posix_spawnattr_setflags(&attr, Int16(POSIX_SPAWN_SETPGROUP))
        posix_spawnattr_setpgroup(&attr, 0)
        var fa = posix_spawn_file_actions_t(bitPattern: 0)
        posix_spawn_file_actions_init(&fa)
        posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0)
        posix_spawn_file_actions_addopen(&fa, 1, AUSGABE, O_WRONLY | O_CREAT | O_TRUNC, 0o644)
        posix_spawn_file_actions_adddup2(&fa, 1, 2)

        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "\(HOME)/.local/bin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        env["PYTHONUNBUFFERED"] = "1"
        env["ABLAGE_STATUS"] = STATUS
        env["LANG"] = env["LANG"] ?? "de_CH.UTF-8"
        let args = ["/bin/zsh", "-l", BEFEHL]
        var argv: [UnsafeMutablePointer<CChar>?] = args.map { strdup($0) } + [nil]
        var envp: [UnsafeMutablePointer<CChar>?] = env.map { strdup("\($0.key)=\($0.value)") } + [nil]
        defer { (argv + envp).forEach { free($0) } }

        var neu: pid_t = 0
        let rc = posix_spawn(&neu, "/bin/zsh", &fa, &attr, &argv, &envp)
        posix_spawn_file_actions_destroy(&fa)
        posix_spawnattr_destroy(&attr)
        guard rc == 0 else { meldung = "Start fehlgeschlagen (Fehler \(rc))"; return }
        eigenerProzess = neu
        laeuft = true
        DispatchQueue.global().async {
            var st: Int32 = 0
            waitpid(neu, &st, 0)
            DispatchQueue.main.async { self.eigenerProzess = 0; self.lesen() }
        }
    }

    func abbrechen() {
        let p = eigenerProzess > 0 ? eigenerProzess : pid
        guard p > 0 else { return }
        let gruppe = getpgid(p)
        if gruppe > 0 { kill(-gruppe, SIGINT) } else { kill(p, SIGINT) }
    }
}

// MARK: - Oberfläche

struct Fortschrittsring: View {
    var anteil: Double
    var body: some View {
        ZStack {
            Circle().stroke(Color.secondary.opacity(0.2), lineWidth: 5)
            Circle().trim(from: 0, to: anteil)
                .stroke(AngularGradient(colors: [.teal, .blue, .teal], center: .center),
                        style: StrokeStyle(lineWidth: 5, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .animation(.easeInOut(duration: 0.6), value: anteil)
            Text("\(Int(anteil * 100))%").font(.system(size: 11, weight: .semibold, design: .rounded)).monospacedDigit()
        }
        .frame(width: 46, height: 46)
    }
}

struct SchrittZeile: View {
    let nr: Int
    @ObservedObject var m: Modell

    var body: some View {
        let z = m.zustand(nr)
        let s = m.schritte[nr]
        HStack(spacing: 10) {
            ZStack {
                Circle().fill(farbe(z).opacity(z == "offen" ? 0.08 : 0.15)).frame(width: 28, height: 28)
                Image(systemName: SCHRITTE[nr - 1].symbol)
                    .font(.system(size: 12, weight: .medium))
                    .foregroundStyle(z == "offen" ? Color.secondary : farbe(z))
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(T(SCHRITTE[nr - 1].titel)).font(.system(size: 12.5, weight: z == "laeuft" ? .semibold : .regular))
                    .foregroundStyle(z == "offen" ? .secondary : .primary)
                if let s, !s.text.isEmpty, s.text != "fertig" {
                    Text(s.text).font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(2)
                } else if z == "laeuft", !m.abschnitt.isEmpty {
                    Text(m.abschnitt).font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            Spacer()
            if z == "laeuft" {
                Text(dauer(m.jetzt - (s?.t0 ?? m.jetzt))).font(.system(size: 11)).monospacedDigit().foregroundStyle(.secondary)
                ProgressView().controlSize(.small)
            } else if let s, !s.dauer.isEmpty {
                Text(s.dauer).font(.system(size: 11)).monospacedDigit().foregroundStyle(.secondary)
            }
            symbol(z)
        }
        .padding(.vertical, 3)
    }

    func farbe(_ z: String) -> Color {
        switch z { case "ok": .green; case "warnung": .orange; case "abbruch": .red; case "laeuft": .blue; default: .secondary }
    }
    @ViewBuilder func symbol(_ z: String) -> some View {
        switch z {
        case "ok": Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
        case "warnung": Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
        case "abbruch": Image(systemName: "xmark.circle.fill").foregroundStyle(.red)
        case "laeuft": EmptyView()
        default: Image(systemName: "circle").foregroundStyle(.tertiary)
        }
    }
}

struct BalkenKarte: View {
    let b: Balken
    let jetzt: Double
    var body: some View {
        let el = max(1, jetzt - b.t0)
        let rate = b.done > 0 ? Double(b.done) / el * 60 : 0
        let rest = b.done > 0 && b.done < b.gesamt ? Double(b.gesamt - b.done) / (Double(b.done) / el) : -1
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(b.titel).font(.system(size: 12, weight: .semibold))
                Spacer()
                Text("\(b.done) / \(b.gesamt) \(b.einheit)").font(.system(size: 11)).monospacedDigit().foregroundStyle(.secondary)
            }
            ProgressView(value: b.anteil).tint(.teal).animation(.easeInOut(duration: 0.4), value: b.anteil)
            HStack(spacing: 10) {
                Label(dauer(el), systemImage: "timer")
                if rate > 0 { Label(String(format: "%.1f/min", rate), systemImage: "speedometer") }
                if rest > 0 { Label(ENGLISCH ? "~\(dauer(rest)) left" : "noch ~\(dauer(rest))", systemImage: "hourglass") }
                Spacer()
            }
            .font(.system(size: 10.5)).foregroundStyle(.secondary).monospacedDigit()
            if !b.info.isEmpty {
                Text(b.info).font(.system(size: 10.5, design: .monospaced)).foregroundStyle(.secondary)
                    .lineLimit(1).truncationMode(.middle)
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.teal.opacity(0.08)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.teal.opacity(0.25)))
    }
}

struct Inhalt: View {
    @ObservedObject var m: Modell

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            leiste
            kopf
            Divider()
            VStack(spacing: 2) { ForEach(1...4, id: \.self) { SchrittZeile(nr: $0, m: m) } }
            if m.laeuft, let b = m.balken { BalkenKarte(b: b, jetzt: m.jetzt) }
            if m.laeuft, !m.fertigeBalken.isEmpty {
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(m.fertigeBalken.suffix(3)) { f in
                        HStack(spacing: 6) {
                            Image(systemName: f.ok ? "checkmark" : "xmark").foregroundStyle(f.ok ? .green : .red)
                            Text("\(f.titel) · \(f.done)/\(f.gesamt) · \(f.dauer)\(f.text.isEmpty ? "" : " · " + f.text)")
                                .lineLimit(1).truncationMode(.tail)
                        }
                        .font(.system(size: 10.5)).foregroundStyle(.secondary)
                    }
                }
            }
            if !m.laeuft && m.ende > 0 { ergebnis }
            ausgabeBereich
            websites
            if !m.updateFehler.isEmpty {
                Label(m.updateFehler, systemImage: "exclamationmark.triangle")
                    .font(.caption).foregroundStyle(.orange)
            }
            Divider()
            fuss
        }
        .padding(16)
        .frame(width: 380)
    }

    /// Ganz oben: Name der App, rechts das Profilfoto. Ein Klick darauf öffnet die Einstellungen.
    var leiste: some View {
        HStack {
            Text(APP).font(.system(size: 13, weight: .bold)).foregroundStyle(.secondary)
            Spacer()
            Button { einstellungenOeffnen() } label: {
                Group {
                    if let f = m.foto { Image(nsImage: f).resizable().scaledToFill() } else {
                        ZStack {
                            LinearGradient(colors: [.teal, .blue], startPoint: .topLeading, endPoint: .bottomTrailing)
                            if m.profil.initialen.isEmpty { Image(systemName: "person.fill") } else { Text(m.profil.initialen) }
                        }
                        .font(.system(size: 12, weight: .semibold)).foregroundStyle(.white)
                    }
                }
                .frame(width: 32, height: 32).clipShape(Circle()).contentShape(Circle())
            }
            .buttonStyle(.plain).help(T("Profil und Einstellungen")).accessibilityLabel(T("Profil und Einstellungen"))
        }
    }

    var kopf: some View {
        HStack(spacing: 12) {
            if m.laeuft {
                Fortschrittsring(anteil: m.gesamtAnteil)
            } else {
                ZStack {
                    Circle().fill(LinearGradient(colors: [.teal, .blue], startPoint: .topLeading, endPoint: .bottomTrailing))
                    Image(systemName: "tray.and.arrow.down.fill").foregroundStyle(.white).font(.system(size: 18))
                }
                .frame(width: 46, height: 46)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(T("Ablage komplett")).font(.system(size: 15, weight: .bold))
                Text(untertitel).font(.system(size: 11.5)).foregroundStyle(.secondary).monospacedDigit()
            }
            Spacer()
            if m.laeuft {
                Button(role: .destructive) { m.abbrechen() } label: { Label(T("Abbrechen"), systemImage: "stop.fill") }
                    .controlSize(.regular)
            } else if !m.profil.eingerichtet {
                Button { einstellungenOeffnen() } label: { Label(T("Einrichten"), systemImage: "slider.horizontal.3").padding(.horizontal, 4) }
                    .buttonStyle(.borderedProminent).tint(.teal).controlSize(.large)
            } else {
                Button { m.starten() } label: { Label(T("Starten"), systemImage: "play.fill").padding(.horizontal, 4) }
                    .buttonStyle(.borderedProminent).tint(.teal).controlSize(.large)
            }
        }
    }

    var untertitel: String {
        if !m.profil.eingerichtet { return T("Noch nicht eingerichtet") }
        if m.laeuft {
            let n = max(1, m.aktuellerSchritt)
            return "\(T("Schritt")) \(n)/4 · \(T("läuft seit")) \(dauer(m.jetzt - m.start))"
        }
        guard m.start > 0 else { return T("Bereit") }
        let f = DateFormatter(); f.dateFormat = "dd.MM. HH:mm"
        return "\(T("Letzter Lauf")) \(f.string(from: Date(timeIntervalSince1970: m.start)))\(m.gesamt.isEmpty ? "" : " · " + m.gesamt)"
    }

    var ergebnis: some View {
        let allesGut = m.offen.isEmpty && !m.meldung.lowercased().contains("abgebrochen")
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Image(systemName: allesGut ? "checkmark.seal.fill" : "info.circle.fill")
                    .foregroundStyle(allesGut ? .green : .orange)
                Text(m.meldung.isEmpty ? T("Lauf beendet") : m.meldung).font(.system(size: 12, weight: .semibold))
            }
            ForEach(m.offen, id: \.self) { o in
                HStack(alignment: .top, spacing: 6) {
                    Text("•").foregroundStyle(.secondary)
                    Text(o).font(.system(size: 11)).foregroundStyle(.secondary)
                }
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill((allesGut ? Color.green : Color.orange).opacity(0.08)))
    }

    var ausgabeBereich: some View {
        DisclosureGroup(isExpanded: $m.ausgabeOffen) {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 1) {
                        ForEach(Array(m.ausgabe.enumerated()), id: \.offset) { i, z in
                            Text(z).font(.system(size: 10, design: .monospaced)).foregroundStyle(.secondary)
                                .frame(maxWidth: .infinity, alignment: .leading).id(i)
                        }
                    }
                    .textSelection(.enabled)
                }
                .frame(height: 150)
                .onChange(of: m.ausgabe.count) { _ in proxy.scrollTo(m.ausgabe.count - 1, anchor: .bottom) }
                .onAppear { proxy.scrollTo(m.ausgabe.count - 1, anchor: .bottom) }
            }
        } label: {
            Text(T("Ausgabe")).font(.system(size: 11.5, weight: .medium)).foregroundStyle(.secondary)
        }
    }

    /// Die lokalen Websites als große Knöpfe (starten ihren Server bei Bedarf im Hintergrund).
    var websites: some View {
        // Erstes Modul links vom Leitstand, die übrigen rechts davon (wie früher Finanzen | Leitstand | Gesundheit)
        HStack(spacing: 10) {
            ForEach(Array(m.profil.knoepfe.prefix(1).enumerated()), id: \.offset) { _, k in modulKnopf(k) }
            Button { leitstandOeffnen() } label: {
                Label(T("Leitstand"), systemImage: "safari").frame(maxWidth: .infinity)
            }
            .help(T("Leitstand öffnen"))
            ForEach(Array(m.profil.knoepfe.dropFirst().enumerated()), id: \.offset) { _, k in modulKnopf(k) }
        }
        .buttonStyle(.bordered).controlSize(.large)
    }

    func modulKnopf(_ k: Knopf) -> some View {
        Button { NSWorkspace.shared.open(URL(string: k.ziel, relativeTo: LEITSTAND_URL)!.absoluteURL) } label: {
            Label(k.titel, systemImage: k.symbol).frame(maxWidth: .infinity)
        }
        .help(k.hilfe)
    }

    var fuss: some View {
        HStack(spacing: 14) {
            Button { NSWorkspace.shared.open(URL(fileURLWithPath: m.profil.ordner + "/_System/Scan-Sortierer/laufprotokoll.log")) } label: { Label(T("Laufprotokoll"), systemImage: "doc.text") }
            Button { NSWorkspace.shared.open(URL(fileURLWithPath: AUSGABE)) } label: { Label(T("Ausgabe"), systemImage: "terminal") }
            Spacer()
            if m.profil.mails {
                Button { mailsNachholen() } label: { Label(T("Mails nachholen"), systemImage: "tray.and.arrow.down") }
                    .help(T("Mail-Rückstand nachholen (langer Lauf im Terminal-Fenster, jederzeit abbrechbar), ab") + " " + m.profil.nachholenAb)
                    .disabled(m.laeuft)
            }
        }
        .buttonStyle(.borderless).font(.system(size: 11)).foregroundStyle(.secondary)
    }
}

// MARK: - Weitere Befehle (ersetzen die früheren .command-Dateien im Drive)

let LEITSTAND_URL = URL(string: "http://127.0.0.1:8787/")!
func einstellungenOeffnen() { NSWorkspace.shared.open(URL(string: "#/einstellungen", relativeTo: LEITSTAND_URL)!.absoluteURL) }
func leitstandOeffnen() { NSWorkspace.shared.open(LEITSTAND_URL) }

/// Mail-Rückstand nachholen: langer, unterbrechbarer Lauf mit Rückmeldungen – bewusst im Terminal-Fenster.
func mailsNachholen() {
    NSWorkspace.shared.open(URL(fileURLWithPath: REPO + "/Mails-Nachholen.command"))
}

/// Claude-Sitzung im Ablageordner (CLAUDE.md + .mcp.json mit „wissen“ und „finanzen“) – im Terminal (CLI).
func claudeImTerminal() {
    NSWorkspace.shared.open(URL(fileURLWithPath: REPO + "/Claude-Sitzung.command"))
}

/// Claude-Sitzung, die die To-dos für Claude abarbeitet (Liste im Leitstand unter #/todos).
func todosAbarbeiten() {
    NSWorkspace.shared.open(URL(fileURLWithPath: REPO + "/Todos-Abarbeiten.command"))
}

/// Dieselbe Sitzung in der Claude-Desktop-App: neue Claude-Code-Sitzung mit dem Ablageordner als Arbeitsordner.
func claudeInDesktop() {
    var c = URLComponents(string: "claude://code/new")!
    c.queryItems = [URLQueryItem(name: "folder", value: Profil.lesen().ordner), URLQueryItem(name: "source", value: "services")]
    c.percentEncodedQuery = c.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
    if let url = c.url { NSWorkspace.shared.open(url) }
}

// MARK: - Menüleiste

final class AppDelegate: NSObject, NSApplicationDelegate {
    let m = Modell()
    var item: NSStatusItem!
    let popover = NSPopover()
    var abo: AnyCancellable?

    func applicationDidFinishLaunching(_ n: Notification) {
        andereInstanzenBeenden()
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.action = #selector(umschalten)
        item.button?.target = self
        item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])   // Rechtsklick: Kontextmenü (Claude-Sitzung)
        item.button?.imagePosition = .imageLeading
        popover.behavior = .transient
        let hc = NSHostingController(rootView: Inhalt(m: m))
        hc.sizingOptions = [.preferredContentSize]   // Popover wächst/schrumpft mit dem Inhalt (sonst oben abgeschnitten)
        popover.contentViewController = hc
        abo = m.objectWillChange.receive(on: RunLoop.main).sink { [weak self] _ in
            DispatchQueue.main.async { self?.symbolAktualisieren() }
        }
        symbolAktualisieren()
        if CommandLine.arguments.contains("--zeigen") {   // zum Testen: Popover gleich öffnen
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.umschalten() }
        }
    }

    /// Nur eine Instanz, die neueste gewinnt: Der Dienst-Neustart (launchctl kickstart) erfasst nur seine eigene,
    /// per Finder oder „Beenden & erneut öffnen“ gestartete liefen sonst daneben weiter.
    func andereInstanzenBeenden() {
        guard let id = Bundle.main.bundleIdentifier else { return }
        let ich = ProcessInfo.processInfo.processIdentifier
        let andere = NSRunningApplication.runningApplications(withBundleIdentifier: id).filter { $0.processIdentifier != ich }
        andere.forEach { $0.terminate() }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            andere.filter { !$0.isTerminated }.forEach { $0.forceTerminate() }
        }
    }

    func symbolAktualisieren() {
        let name = m.laeuft ? "arrow.triangle.2.circlepath" : "tray.and.arrow.down"
        let bild = NSImage(systemSymbolName: m.updateFehler.isEmpty ? name : "exclamationmark.triangle.fill", accessibilityDescription: "Ablage")
        item.button?.toolTip = m.updateFehler.isEmpty ? T("Ablage") : m.updateFehler
        bild?.isTemplate = true
        item.button?.image = bild
        item.button?.title = m.laeuft ? " \(max(1, m.aktuellerSchritt))/4 · \(Int(m.gesamtAnteil * 100))%" : ""
        item.button?.font = .monospacedDigitSystemFont(ofSize: 11, weight: .medium)
    }

    @objc func umschalten() {
        if let e = NSApp.currentEvent, e.type == .rightMouseUp || e.modifierFlags.contains(.control) {
            kontextmenue(); return
        }
        if popover.isShown { popover.performClose(nil); return }
        guard let b = item.button else { return }
        m.lesen()
        popover.show(relativeTo: b.bounds, of: b, preferredEdge: .minY)
        popover.contentViewController?.view.window?.makeKey()
        NSApp.activate(ignoringOtherApps: true)
    }
}

extension AppDelegate {
    /// Rechtsklick aufs Symbol: Claude-Sitzung im Google-Drive-Ordner starten (MCP „wissen“ und „finanzen“ eingebunden).
    func kontextmenue() {
        if popover.isShown { popover.performClose(nil) }
        let menue = NSMenu()
        let eintraege: [(String, String, Selector)] = [
            ("Claude-Sitzung im Terminal (CLI)", "terminal", #selector(claudeCLI)),
            ("Claude-Sitzung in der Desktop-App", "macwindow", #selector(claudeDesktop)),
            ("To-dos von Claude abarbeiten lassen", "checklist", #selector(claudeTodos)),
            ("Einstellungen …", "slider.horizontal.3", #selector(einstellungen)),
        ]
        for (titel, symbol, aktion) in eintraege {
            let i = NSMenuItem(title: T(titel), action: aktion, keyEquivalent: "")
            i.target = self
            i.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
            menue.addItem(i)
        }
        item.menu = menue                    // so erscheint das Menü wie bei Systemsymbolen direkt unter dem Knopf
        item.button?.performClick(nil)
        item.menu = nil                      // danach wieder: Linksklick öffnet das Popover
    }
    @objc func claudeCLI() { claudeImTerminal() }
    @objc func claudeDesktop() { claudeInDesktop() }
    @objc func claudeTodos() { todosAbarbeiten() }
    @objc func einstellungen() { einstellungenOeffnen() }
}

// zum Testen ohne Bildschirmaufnahme: DoppelOS --bild datei.png rendert das Popover in eine Datei
if let i = CommandLine.arguments.firstIndex(of: "--bild"), i + 1 < CommandLine.arguments.count {
    MainActor.assumeIsolated {   // Top-Level-Code läuft auf dem Main Thread
        let m = Modell()
        m.ausgabeOffen = CommandLine.arguments.contains("--ausgabe")
        let r = ImageRenderer(content: Inhalt(m: m).background(Color(nsColor: .windowBackgroundColor)))
        r.scale = 2
        if let cg = r.cgImage {
            let rep = NSBitmapImageRep(cgImage: cg)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: CommandLine.arguments[i + 1]))
        }
    }
    exit(0)
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)   // kein Dock-Symbol
app.run()
