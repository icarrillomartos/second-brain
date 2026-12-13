import Foundation
import AppKit
import PDFKit
import Vision
import Speech

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(2)
}
func output(_ text: String, _ method: String, complete: Bool = true) {
    guard let data = try? JSONSerialization.data(withJSONObject: ["text": text, "method": method, "complete": complete], options: [.sortedKeys]) else { fail("No se pudo representar la extracción.") }
    FileHandle.standardOutput.write(data)
}
guard CommandLine.arguments.count == 3 else { fail("Uso interno: extractor archivo tipo-MIME") }
let file = URL(fileURLWithPath: CommandLine.arguments[1])
let mime = CommandLine.arguments[2]

func ocr(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["es", "en"]
    request.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: image).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

if mime == "application/pdf" {
    guard let pdf = PDFDocument(url: file), !pdf.isLocked else { fail("PDF inaccesible o protegido; original conservado sin lectura.") }
    var parts: [String] = []
    for index in 0..<pdf.pageCount {
        guard let page = pdf.page(at: index) else { fail("Falta una página del PDF.") }
        var text = page.string ?? ""
        if text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            let image = page.thumbnail(of: NSSize(width: 1800, height: 2400), for: .mediaBox)
            guard let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { fail("No se pudo preparar una página para OCR.") }
            do { text = try ocr(cg) } catch { fail("Falló OCR en página \(index + 1): \(error.localizedDescription)") }
        }
        parts.append("[Página \(index + 1)]\n\(text)")
    }
    output(parts.joined(separator: "\n\n"), "Apple PDFKit + Vision OCR")
} else if mime.hasPrefix("image/") {
    guard let image = NSImage(contentsOf: file), let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { fail("Imagen ilegible.") }
    do { output(try ocr(cg), "Apple Vision OCR; solo texto, no interpretación visual") } catch { fail(error.localizedDescription) }
} else if mime.hasPrefix("audio/") {
    // No silent server-side transcription: on-device availability is explicit.
    guard SFSpeechRecognizer.authorizationStatus() == .authorized else { fail("La transcripción local necesita permiso de reconocimiento de voz en el asistente. El audio sigue pendiente.") }
    guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "es-ES")), recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else { fail("No hay reconocimiento de voz local disponible para español. Usa un extractor autorizado del cliente.") }
    let request = SFSpeechURLRecognitionRequest(url: file)
    request.requiresOnDeviceRecognition = true
    request.shouldReportPartialResults = false
    var finished = false
    let task = recognizer.recognitionTask(with: request) { result, error in
        if let error = error { fail("Transcripción pendiente: \(error.localizedDescription)") }
        if let result = result, result.isFinal {
            output(result.bestTranscription.formattedString, "Apple Speech on-device es-ES")
            finished = true
        }
    }
    let deadline = Date().addingTimeInterval(90)
    while !finished && Date() < deadline { RunLoop.current.run(until: Date().addingTimeInterval(0.1)) }
    if !finished { task.cancel(); fail("La transcripción excedió el tiempo disponible. No se acredita como completa.") }
} else { fail("Formato no admitido por este extractor.") }
