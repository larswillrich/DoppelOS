import Foundation
import Vision
import PDFKit
import AppKit
// usage: ocr <file> [maxPages]  -> prints recognized text (PDF: first maxPages pages, default 2)
func ocr(_ img: CGImage) -> String {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["de-DE","en-US","fr-FR","ru-RU"]
    req.usesLanguageCorrection = true
    let h = VNImageRequestHandler(cgImage: img, options: [:])
    try? h.perform([req])
    return (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}
let path = CommandLine.arguments[1]
let maxPages = CommandLine.arguments.count > 2 ? (Int(CommandLine.arguments[2]) ?? 2) : 2
let url = URL(fileURLWithPath: path)
var out = ""
if path.lowercased().hasSuffix(".pdf") {
    if let doc = PDFDocument(url: url) {
        for i in 0..<min(maxPages, doc.pageCount) {
            guard let page = doc.page(at: i) else { continue }
            let r = page.bounds(for: .mediaBox)
            let scale: CGFloat = 2.0
            let img = page.thumbnail(of: NSSize(width: r.width*scale, height: r.height*scale), for: .mediaBox)
            if let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) { out += ocr(cg) + "\n" }
        }
    }
} else if let img = NSImage(contentsOf: url), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) {
    out = ocr(cg)
}
print(out)
