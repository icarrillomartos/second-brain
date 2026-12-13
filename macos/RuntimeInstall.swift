import Foundation
import CryptoKit

enum InstallError: LocalizedError {
    case invalid(String)
    var errorDescription: String? { if case .invalid(let text) = self { return text }; return nil }
}

struct RuntimeManifest: Decodable { let build: String; let files: [String: String] }

/// Installs only packaged runtime bytes. Instances and originals are never moved.
/// Content-addressed directories keep existing client configurations usable.
enum RuntimeInstall {
    static func hash(_ url: URL) throws -> String {
        let bytes = try Data(contentsOf: url, options: .mappedIfSafe)
        return SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
    }

    static func validate(_ root: URL, _ manifest: RuntimeManifest) throws {
        guard manifest.files["runtime/second-brain"] != nil,
              manifest.files["sb-extract"] != nil,
              manifest.build.range(of: "^[a-f0-9]{64}$", options: .regularExpression) != nil else {
            throw InstallError.invalid("El paquete no contiene un manifiesto de instalación válido.")
        }
        let prefix = root.resolvingSymlinksInPath().path + "/"
        for (relative, expected) in manifest.files {
            guard !relative.hasPrefix("/"), !relative.split(separator: "/").contains(".."),
                  relative == "sb-extract" || relative == "THIRD_PARTY_NOTICES.md" || relative.hasPrefix("runtime/") || relative.hasPrefix("licenses/") else {
                throw InstallError.invalid("El paquete contiene una ruta de instalación no permitida.")
            }
            let file = root.appendingPathComponent(relative)
            guard file.resolvingSymlinksInPath().path.hasPrefix(prefix), try hash(file) == expected else {
                throw InstallError.invalid("No coincide la huella de un archivo del programa: \(relative). Vuelve a descargar la aplicación; no se ha sustituido tu instalación.")
            }
        }
    }

    static func install(resources: URL, support: URL) throws -> URL {
        let fm = FileManager.default
        let data = try Data(contentsOf: resources.appendingPathComponent("runtime-manifest.json"))
        let manifest = try JSONDecoder().decode(RuntimeManifest.self, from: data)
        try validate(resources, manifest)
        try fm.createDirectory(at: support, withIntermediateDirectories: true)
        let destination = support.appendingPathComponent(manifest.build)
        if fm.fileExists(atPath: destination.path) {
            try validate(destination, manifest)
            return destination.appendingPathComponent("runtime/second-brain")
        }
        let staging = support.appendingPathComponent(".install-" + UUID().uuidString)
        try fm.createDirectory(at: staging, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: staging) }
        try fm.copyItem(at: resources.appendingPathComponent("runtime"), to: staging.appendingPathComponent("runtime"))
        try fm.copyItem(at: resources.appendingPathComponent("sb-extract"), to: staging.appendingPathComponent("sb-extract"))
        try fm.copyItem(at: resources.appendingPathComponent("licenses"), to: staging.appendingPathComponent("licenses"))
        try fm.copyItem(at: resources.appendingPathComponent("THIRD_PARTY_NOTICES.md"), to: staging.appendingPathComponent("THIRD_PARTY_NOTICES.md"))
        try data.write(to: staging.appendingPathComponent("runtime-manifest.json"), options: .atomic)
        try validate(staging, manifest)
        do { try fm.moveItem(at: staging, to: destination) }
        catch {
            // Another installer may have committed this same immutable build.
            guard fm.fileExists(atPath: destination.path) else { throw error }
            try validate(destination, manifest)
        }
        return destination.appendingPathComponent("runtime/second-brain")
    }
}
