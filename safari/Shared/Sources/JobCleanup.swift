import Foundation

/// Rules for the files a Safari job leaves in the shared Jobs folder. Everything here is a
/// plain function of a folder and a time, so the app only calls it and tests can run it on a
/// temporary folder.
enum JobCleanup {
    static let failedRetention: TimeInterval = 24 * 60 * 60
    static let cookiesRemovedMessage =
        "Login cookies were removed after this job finished. Queue the lessons again from Safari."

    /// Strips login cookies from the manifest of every finished job that is due. Returns the
    /// manifest names whose cookies are now gone, including those that were gone already,
    /// so the caller can skip them next time. Never throws and never touches a job that is
    /// still running, queued, or has no readable status yet.
    static func sweep(directory: URL, now: Date, skipping: Set<String> = []) -> Set<String> {
        var clean: Set<String> = []
        for job in jobs(in: directory) where !skipping.contains(job.manifest.lastPathComponent) {
            guard let status = overallStatus(of: job.status),
                  isDue(status: status, finishedAt: modificationDate(of: job.status), now: now),
                  FileManager.default.fileExists(atPath: job.manifest.path)
            else {
                continue
            }
            if stripCookies(fromManifestAt: job.manifest) {
                clean.insert(job.manifest.lastPathComponent)
            }
        }
        return clean
    }

    /// Marks every job left `launching` or `running` as failed. Call once at launch, when no
    /// backend started by this app can still be running. Returns the manifest names changed.
    static func failInterruptedJobs(directory: URL, now: Date) -> [String] {
        var changed: [String] = []
        for job in jobs(in: directory) {
            guard let status = overallStatus(of: job.status), ["launching", "running"].contains(status),
                  var payload = readObject(job.status)
            else {
                continue
            }
            let message = "The app was closed while this job was running. Start it again with Retry."
            let stamp = ISO8601DateFormatter().string(from: now)
            payload["overall_status"] = "failed"
            payload["error"] = message
            payload["detail"] = message
            payload["updated_at"] = stamp
            payload["lessons"] = ((payload["lessons"] as? [[String: Any]]) ?? []).map { lesson in
                var lesson = lesson
                if ["launching", "running"].contains(lesson["status"] as? String ?? "") {
                    lesson["status"] = "failed"
                    lesson["error"] = message
                }
                return lesson
            }
            payload["events"] = ((payload["events"] as? [[String: Any]]) ?? [])
                + [["timestamp": stamp, "level": "error", "message": message]]
            guard let data = try? JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys]),
                  (try? JobFiles.write(data, to: job.status, permissions: JobFiles.permissions(of: job.status))) != nil
            else {
                continue
            }
            try? FileManager.default.setAttributes([.modificationDate: now], ofItemAtPath: job.status.path)
            changed.append(job.manifest.lastPathComponent)
        }
        return changed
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

    private static func isDue(status: String, finishedAt: Date?, now: Date) -> Bool {
        switch status {
        case "success":
            return true
        case "failed":
            guard let finishedAt else { return false }
            return now.timeIntervalSince(finishedAt) >= failedRetention
        default:
            return false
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

    private static func jobs(in directory: URL) -> [(manifest: URL, status: URL)] {
        let urls = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        return urls
            .filter { $0.lastPathComponent.hasSuffix(".status.json") }
            .map { status in
                let name = String(status.lastPathComponent.dropLast(".status.json".count)) + ".json"
                return (directory.appendingPathComponent(name), status)
            }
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

    private static func modificationDate(of url: URL) -> Date? {
        (try? FileManager.default.attributesOfItem(atPath: url.path)[.modificationDate]) as? Date
    }
}
