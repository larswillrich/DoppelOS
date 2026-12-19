import Foundation
import Vision
import PDFKit
import AppKit
// usage: ocr <file> [maxPages]  -> prints recognized text (PDF: first maxPages pages, default 2)
// exit 2 = Datei nicht zu öffnen, 3 = Texterkennung gescheitert: Ein Fehler darf nicht wie «kein Text» aussehen.
func fehler(_ code: Int32, _ text: String) -> Never {
    FileHandle.standardError.write(Data((text + "\n").utf8))
    exit(code)
}
func ocr(_ img: CGImage) -> String {
    if img.width < 16 || img.height < 16 { return "" }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["de-DE","en-US","fr-FR","ru-RU"]
    req.usesLanguageCorrection = true
    let h = VNImageRequestHandler(cgImage: img, options: [:])
    do { try h.perform([req]) } catch { fehler(3, "Texterkennung: \(error.localizedDescription)") }
    return (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}
let path = CommandLine.arguments[1]
let maxPages = CommandLine.arguments.count > 2 ? (Int(CommandLine.arguments[2]) ?? 2) : 2
let url = URL(fileURLWithPath: path)
var out = ""
if path.lowercased().hasSuffix(".pdf") {
    guard let doc = PDFDocument(url: url) else { fehler(2, "PDF nicht lesbar") }
    for i in 0..<min(maxPages, doc.pageCount) {
            guard let page = doc.page(at: i) else { continue }
            let r = page.bounds(for: .mediaBox)
            let scale: CGFloat = 2.0
            let img = page.thumbnail(of: NSSize(width: r.width*scale, height: r.height*scale), for: .mediaBox)
            if let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) { out += ocr(cg) + "\n" }
    }
} else if let img = NSImage(contentsOf: url), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) {
    out = ocr(cg)
} else {
    fehler(2, "Bild nicht lesbar")
}
print(out)
