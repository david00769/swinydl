import Foundation

/// Rules for the files a Safari job leaves in the shared Jobs folder. Everything here is a
/// plain function of a folder and a time, so the app only calls it and tests can run it on a
/// temporary folder.
enum JobCleanup {
    static let staleTemporaryAge: TimeInterval = 60 * 60
    static let failedRetention: TimeInterval = 24 * 60 * 60
    static let cookiesRemovedMessage =
        "Login cookies were removed after this job finished. Queue the lessons again from Safari."

    /// Strips login cookies from every job that is due: finished and successful at once, failed
    /// after 24 hours, and a job that never started (queued, retry requested, no status, or a
    /// status that cannot be read) 24 hours after it was created. Never touches a running job.
    /// Also makes every job file owner-only and removes temporary files an interrupted write
    /// left behind. Returns the manifest names whose cookies are now gone, including those that
    /// were gone already, so the caller can skip them next time. Never throws.
    static func sweep(directory: URL, now: Date, skipping: Set<String> = []) -> Set<String> {
        removeStaleTemporaries(in: directory, now: now)
        var clean: Set<String> = []
        for job in jobs(in: directory) {
            tighten(job.manifest)
            tighten(job.status)
            guard !skipping.contains(job.manifest.lastPathComponent),
                  FileManager.default.fileExists(atPath: job.manifest.path),
                  isDue(job: job, now: now)
            else {
                continue
            }
            if stripCookies(fromManifestAt: job.manifest) {
                clean.insert(job.manifest.lastPathComponent)
            }
        }
        return clean
    }

    /// Marks every job left `launching` or `running` whose backend is gone as failed. `isAlive`
    /// says whether a job's backend still runs (see `JobLogs.backendIsAlive`); a live one is
    /// left alone. Returns the manifest names changed.
    static func failInterruptedJobs(directory: URL, now: Date, isAlive: (URL) -> Bool = { _ in false }) -> [String] {
        var changed: [String] = []
        for job in jobs(in: directory) {
            guard let status = overallStatus(of: job.status), ["launching", "running"].contains(status),
                  !isAlive(job.manifest),
                  writeFailure(
                      statusURL: job.status, manifestURL: job.manifest, now: now,
                      message: "The backend stopped before this job finished. Start it again with Retry.")
            else {
                continue
            }
            changed.append(job.manifest.lastPathComponent)
        }
        return changed
    }

    /// Fails a job that would start without its login cookies, saying to queue it again from
    /// Safari. Returns true when the job was failed (so it must not be launched). A finished
    /// successful job and a job with cookies are left alone.
    static func failIfSignInCleared(manifestURL: URL, now: Date) -> Bool {
        guard retryBlocker(manifestURL: manifestURL) != nil, FileManager.default.fileExists(atPath: manifestURL.path) else {
            return false
        }
        let status = statusURL(for: manifestURL)
        if overallStatus(of: status) == "success" { return false }
        return writeFailure(statusURL: status, manifestURL: manifestURL, now: now, message: cookiesRemovedMessage)
    }

    /// Marks the job failed with `message`, keeping what the status file already holds. A job
    /// with no readable status gets a minimal one so the app can show it.
    private static func writeFailure(statusURL: URL, manifestURL: URL, now: Date, message: String) -> Bool {
        let stamp = ISO8601DateFormatter().string(from: now)
        var payload = readObject(statusURL) ?? [
            "job_id": manifestURL.deletingPathExtension().lastPathComponent,
            "command": "process-manifest",
            "course_title": "",
            "source_page_url": "",
            "output_root": "",
            "total_lessons": 0,
            "completed_lessons": 0,
        ]
        payload["overall_status"] = "failed"
        payload["error"] = message
        payload["detail"] = message
        payload["updated_at"] = stamp
        payload["lessons"] = ((payload["lessons"] as? [[String: Any]]) ?? []).map { lesson in
            var lesson = lesson
            if !["success", "failed", "skipped"].contains(lesson["status"] as? String ?? "") {
                lesson["status"] = "failed"
                lesson["error"] = message
            }
            return lesson
        }
        payload["events"] = ((payload["events"] as? [[String: Any]]) ?? [])
            + [["timestamp": stamp, "level": "error", "message": message]]
        guard let data = try? JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys]),
              (try? JobFiles.write(data, to: statusURL, permissions: JobFiles.ownerOnly)) != nil
        else {
            return false
        }
        try? FileManager.default.setAttributes([.modificationDate: now], ofItemAtPath: statusURL.path)
        return true
    }

    /// The files that make up one finished job, or none when the job is not finished.
    static func removableFiles(manifestURL: URL) -> [URL] {
        let status = statusURL(for: manifestURL)
        guard let state = overallStatus(of: status), ["success", "failed"].contains(state) else {
            return []
        }
        return [manifestURL, status]
    }

    /// Why a retry cannot start, or nil when the manifest still carries cookies.
    static func retryBlocker(manifestURL: URL) -> String? {
        manifestHasCookies(at: manifestURL) ? nil : cookiesRemovedMessage
    }

    static func manifestHasCookies(at url: URL) -> Bool {
        guard let manifest = readObject(url), let cookies = manifest["cookies"] else {
            return false
        }
        return !((cookies as? [Any])?.isEmpty ?? false)
    }

    // MARK: rules and files

    private static func isDue(job: (manifest: URL, status: URL), now: Date) -> Bool {
        func older(_ url: URL, than limit: TimeInterval) -> Bool {
            guard let date = creationOrModification(of: url) else { return false }
            return now.timeIntervalSince(date) >= limit
        }
        guard FileManager.default.fileExists(atPath: job.status.path) else {
            return older(job.manifest, than: failedRetention)
        }
        switch overallStatus(of: job.status) {
        case "success":
            return true
        case "failed", "queued", "retry_requested", .none:
            return older(job.status, than: failedRetention)
        default:
            return false
        }
    }

    private static func tighten(_ url: URL) {
        let mode = JobFiles.permissions(of: url)
        if FileManager.default.fileExists(atPath: url.path), mode & 0o077 != 0 {
            try? FileManager.default.setAttributes([.posixPermissions: JobFiles.ownerOnly], ofItemAtPath: url.path)
        }
    }

    /// Temporary files from `JobFiles.write` that an interrupted write left behind.
    private static func removeStaleTemporaries(in directory: URL, now: Date) {
        let urls = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        for url in urls where url.lastPathComponent.hasPrefix(".") && url.lastPathComponent.hasSuffix(".tmp") {
            if let date = modificationDate(of: url), now.timeIntervalSince(date) > staleTemporaryAge {
                try? FileManager.default.removeItem(at: url)
            }
        }
    }

    /// Replaces the cookies with an empty list and keeps every other key. True when the
    /// manifest holds no cookies afterwards.
    private static func stripCookies(fromManifestAt url: URL) -> Bool {
        guard var manifest = readObject(url) else { return false }
        guard manifestHasCookies(at: url) else { return true }
        manifest["cookies"] = [Any]()
        guard let data = try? JSONSerialization.data(withJSONObject: manifest, options: [.prettyPrinted, .sortedKeys]) else {
            return false
        }
        return (try? JobFiles.write(data, to: url, permissions: JobFiles.permissions(of: url))) != nil
    }

    /// Every job manifest in the folder, with the status file it would have.
    private static func jobs(in directory: URL) -> [(manifest: URL, status: URL)] {
        let urls = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        return urls
            .filter {
                let name = $0.lastPathComponent
                return name.hasSuffix(".json") && !name.hasSuffix(".status.json") && !name.hasPrefix(".")
            }
            .map { ($0, statusURL(for: $0)) }
    }

    private static func statusURL(for manifest: URL) -> URL {
        manifest.deletingPathExtension().appendingPathExtension("status.json")
    }

    private static func readObject(_ url: URL) -> [String: Any]? {
        guard let data = try? Data(contentsOf: url) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    private static func overallStatus(of statusURL: URL) -> String? {
        readObject(statusURL)?["overall_status"] as? String
    }

    private static func creationOrModification(of url: URL) -> Date? {
        let attributes = try? FileManager.default.attributesOfItem(atPath: url.path)
        let created = attributes?[.creationDate] as? Date
        let modified = attributes?[.modificationDate] as? Date
        return [created, modified].compactMap { $0 }.max()
    }

    private static func modificationDate(of url: URL) -> Date? {
        (try? FileManager.default.attributesOfItem(atPath: url.path)[.modificationDate]) as? Date
    }
}
