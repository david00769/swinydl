import Foundation

/// One log file per job in the Logs folder: everything the backend writes to its two output
/// streams, tracebacks included.
enum JobLogs {
    static let maxAge: TimeInterval = 30 * 24 * 60 * 60

    static func logURL(directory: URL, manifestURL: URL) -> URL {
        directory.appendingPathComponent(manifestURL.deletingPathExtension().lastPathComponent + ".log")
    }

    /// Points both output streams of `process` at the job's log file, which is created owner-only
    /// and appended to, so a retry keeps the earlier run's output. Returns the handle: close it
    /// once the process has started, because the child holds its own copy.
    static func attach(to process: Process, logURL: URL, now: Date = Date()) throws -> FileHandle {
        let fileManager = FileManager.default
        if !fileManager.fileExists(atPath: logURL.path) {
            guard fileManager.createFile(
                atPath: logURL.path, contents: nil, attributes: [.posixPermissions: JobFiles.ownerOnly]
            ) else {
                throw CocoaError(.fileWriteUnknown)
            }
        }
        let handle = try FileHandle(forWritingTo: logURL)
        try handle.seekToEnd()
        try handle.write(contentsOf: Data("--- \(ISO8601DateFormatter().string(from: now)) backend started\n".utf8))
        // The child inherits this open file, and the lock with it. Failing to lock is not fatal.
        _ = flock(handle.fileDescriptor, LOCK_EX | LOCK_NB)
        process.standardOutput = handle
        process.standardError = handle
        return handle
    }

    /// True while some process still holds the job's log open with the lock `attach` took. The
    /// backend inherits that open file, so the lock lasts as long as the backend and any helper
    /// it started, also after the app quit or crashed, and there is no process id to go stale.
    /// A second open of the same file conflicts with it, so trying the lock tells the two cases apart.
    static func backendIsAlive(logURL: URL) -> Bool {
        let descriptor = open(logURL.path, O_RDONLY)
        guard descriptor >= 0 else { return false }
        defer { close(descriptor) }
        if flock(descriptor, LOCK_EX | LOCK_NB) == 0 {
            flock(descriptor, LOCK_UN)
            return false
        }
        return errno == EWOULDBLOCK
    }

    /// Deletes log files last written more than `maxAge` ago. Returns the names removed.
    static func removeExpired(in directory: URL, now: Date, maxAge: TimeInterval = maxAge) -> [String] {
        let fileManager = FileManager.default
        guard let names = try? fileManager.contentsOfDirectory(atPath: directory.path) else { return [] }
        var removed: [String] = []
        for name in names.sorted() where name.hasSuffix(".log") {
            let url = directory.appendingPathComponent(name)
            guard let modified = (try? fileManager.attributesOfItem(atPath: url.path))?[.modificationDate] as? Date,
                  now.timeIntervalSince(modified) > maxAge else { continue }
            if (try? fileManager.removeItem(at: url)) != nil { removed.append(name) }
        }
        return removed
    }
}

enum BackendInvocation {
    /// Arguments for the Python interpreter. The job file is passed by path, never its contents.
    static func arguments(manifestURL: URL) -> [String] {
        ["-m", "swinydl.main", "process-manifest", manifestURL.path]
    }
}
