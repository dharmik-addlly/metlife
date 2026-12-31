// Local optional PDF reader. No file paths, network access or logging of evidence.
// Compile with swiftc -O scripts/vision_ocr.swift -o /path/to/aiae-vision-ocr
import Foundation
import Vision
import PDFKit
import AppKit

struct Line: Encodable {
    let text: String
    let confidence: Float
    let left: CGFloat
    let bottom: CGFloat
    let height: CGFloat
}

func recognize(_ page: PDFPage, _ size: CGFloat) throws -> [Line] {
    let image = page.thumbnail(of: NSSize(width: size, height: size), for: .mediaBox)
    guard let raster = image.cgImage(forProposedRect: nil, context: nil, hints: nil)
    else { exit(2) }
    let task = VNRecognizeTextRequest()
    task.recognitionLevel = .accurate
    task.usesLanguageCorrection = false
    task.recognitionLanguages = ["en-US"]
    try VNImageRequestHandler(cgImage: raster).perform([task])
    return (task.results ?? []).compactMap { observation in
        guard let line = observation.topCandidates(1).first else { return nil }
        let rect = observation.boundingBox
        return Line(text: line.string, confidence: line.confidence,
                    left: rect.minX, bottom: rect.minY, height: rect.height)
    }
}

let pdf = PDFDocument(data: FileHandle.standardInput.readDataToEndOfFile())
guard pdf?.pageCount == 1, let page = pdf?.page(at: 0) else { exit(2) }
do {
    let lines = try [recognize(page, 1800), recognize(page, 2400)]
    FileHandle.standardOutput.write(try JSONEncoder().encode(lines))
} catch {
    exit(3)
}
