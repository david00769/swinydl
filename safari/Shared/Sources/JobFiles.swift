import Foundation

/// Atomic writes of job files with an explicit owner-only or preserved mode.
enum JobFiles {
    /// Files that carry login cookies are readable by the owner only.
    static let ownerOnly = 0o600

    /// Writes `data` to a hidden temporary file in the same folder, gives it `permissions`, and
    /// moves it over `url`. A reader sees the old file or the new one, never half of it, and the
    /// new file is never more readable than `permissions`.
    static func write(_ data: Data, to url: URL, permissions: Int) throws {
        let fileManager = FileManager.default
        let temporary = url.deletingLastPathComponent()
            .appendingPathComponent(".\(url.lastPathComponent).\(UUID().uuidString).tmp")
        guard fileManager.createFile(
            atPath: temporary.path,
            contents: data,
            attributes: [.posixPermissions: permissions]
        ) else {
            throw CocoaError(.fileWriteUnknown)
        }
        do {
            if fileManager.fileExists(atPath: url.path) {
                _ = try fileManager.replaceItemAt(url, withItemAt: temporary)
            } else {
                try fileManager.moveItem(at: temporary, to: url)
            }
            try fileManager.setAttributes([.posixPermissions: permissions], ofItemAtPath: url.path)
        } catch {
            try? fileManager.removeItem(at: temporary)
            throw error
        }
    }

    static func permissions(of url: URL) -> Int {
        (try? FileManager.default.attributesOfItem(atPath: url.path)[.posixPermissions] as? Int) ?? ownerOnly
    }
}
