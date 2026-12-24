import CryptoKit
import Foundation

/// Checks a downloaded release file against the SHA-256 file published beside it
/// (the `<name>.sha256` file written by `shasum -a 256 <name>`).
enum ReleaseChecksum {
    enum Failure: Error, Equatable, LocalizedError {
        case missing
        case unavailable
        case malformed
        case mismatch

        var errorDescription: String? {
            switch self {
            case .missing: return "The release has no checksum file for this download, so SWinyDL did not open it."
            case .unavailable: return "SWinyDL could not download the checksum, so it could not check the update. Try again."
            case .malformed: return "The release checksum file could not be read, so SWinyDL did not open the download."
            case .mismatch: return "The download does not match the published checksum, so SWinyDL deleted it and did not open it."
            }
        }
    }

    /// The checksum file's name for a download.
    static func checksumName(for fileName: String) -> String {
        fileName + ".sha256"
    }

    /// The hex digest the checksum file gives for `fileName`, lowercased, or nil when it is not a
    /// SHA-256 line for that file.
    static func expectedDigest(in text: String, for fileName: String) -> String? {
        for line in text.split(whereSeparator: \.isNewline) {
            let parts = line.split(maxSplits: 1, whereSeparator: \.isWhitespace)
            guard parts.count == 2 else { continue }
            let digest = parts[0].lowercased()
            let name = parts[1].trimmingCharacters(in: .whitespaces).trimmingCharacters(in: CharacterSet(charactersIn: "*"))
            guard digest.count == 64, digest.allSatisfy({ $0.isHexDigit }), name == fileName else { continue }
            return digest
        }
        return nil
    }

    static func sha256(of url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var hasher = SHA256()
        while let chunk = try handle.read(upToCount: 1 << 20), !chunk.isEmpty {
            hasher.update(data: chunk)
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    /// Throws unless `fileURL` has exactly the digest `checksumText` gives for `fileName`.
    static func verify(fileURL: URL, fileName: String, checksumText: String?) throws {
        guard let checksumText else { throw Failure.missing }
        guard let expected = expectedDigest(in: checksumText, for: fileName) else { throw Failure.malformed }
        guard try sha256(of: fileURL) == expected else { throw Failure.mismatch }
    }
}
