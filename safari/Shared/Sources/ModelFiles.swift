import Foundation

/// The model folders and files the backend needs, read from `swinydl/model_files.json`, the one
/// list the Python runtime and downloader also read. The build copies it into the app bundle.
struct ModelFiles: Decodable, Equatable {
    struct Set: Decodable, Equatable {
        let dirname: String
        let files: [String]

        func isReady(in vendorDirectory: URL, fileManager: FileManager = .default) -> Bool {
            let directory = vendorDirectory.appendingPathComponent(dirname, isDirectory: true)
            return files.allSatisfy { fileManager.fileExists(atPath: directory.appendingPathComponent($0).path) }
        }
    }

    let parakeet: Set
    let diarizer: Set

    static let resourceName = "model_files"

    static func load(from url: URL) -> ModelFiles? {
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(ModelFiles.self, from: data)
    }

    /// The list inside the app bundle, or nil when the build did not include it.
    static func bundled(in bundle: Bundle) -> ModelFiles? {
        bundle.url(forResource: resourceName, withExtension: "json").flatMap(load(from:))
    }
}
