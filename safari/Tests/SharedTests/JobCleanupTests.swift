import XCTest
@testable import SWinyDLShared

final class JobCleanupTests: XCTestCase {
    private var directory: URL!
    private let now = Date(timeIntervalSince1970: 1_800_000_000)
    private let secret = "invented-cookie-value-123"

    override func setUpWithError() throws {
        directory = FileManager.default.temporaryDirectory
            .appendingPathComponent("swinydl-cleanup-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: directory)
    }

    // MARK: helpers

    @discardableResult
    private func makeJob(
        _ id: String,
        status: String?,
        finishedAgo: TimeInterval = 0,
        permissions: Int = 0o600
    ) throws -> (manifest: URL, status: URL) {
        let manifest = directory.appendingPathComponent("\(id).json")
        let statusURL = directory.appendingPathComponent("\(id).status.json")
        let body: [String: Any] = [
            "source_page_url": "https://example.invalid/course",
            "course_url": "https://example.invalid/course",
            "selected_lesson_ids": ["lesson-1"],
            "course": ["course_title": "Invented Course", "lessons": [["lesson_id": "lesson-1", "title": "Week 1"]]],
            "cookies": [["name": "session", "value": secret, "domain": "example.invalid", "path": "/", "secure": true]],
            "output_root": "/tmp/out",
        ]
        try JSONSerialization.data(withJSONObject: body, options: [.sortedKeys]).write(to: manifest)
        try FileManager.default.setAttributes([.posixPermissions: permissions], ofItemAtPath: manifest.path)
        if let status {
            let payload: [String: Any] = [
                "job_id": id, "command": "process-manifest", "overall_status": status,
                "course_title": "Invented Course", "source_page_url": "https://example.invalid/course",
                "output_root": "/tmp/out", "total_lessons": 1, "completed_lessons": 0,
                "lessons": [["lesson_id": "lesson-1", "title": "Week 1", "status": status == "running" ? "running" : status, "stage": "x"]],
                "events": [],
            ]
            try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys]).write(to: statusURL)
            try FileManager.default.setAttributes(
                [.modificationDate: now.addingTimeInterval(-finishedAgo)], ofItemAtPath: statusURL.path)
        }
        return (manifest, statusURL)
    }

    private func read(_ url: URL) throws -> [String: Any] {
        try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as! [String: Any]
    }

    private func containsSecret(_ url: URL) throws -> Bool {
        try String(decoding: Data(contentsOf: url), as: UTF8.self).contains(secret)
    }

    // MARK: success and failure

    func testSuccessStripsCookiesAndChangesNothingElse() throws {
        let job = try makeJob("a", status: "success")
        let before = try read(job.manifest)
        let swept = JobCleanup.sweep(directory: directory, now: now)
        XCTAssertEqual(swept, ["a.json"])
        XCTAssertFalse(try containsSecret(job.manifest))
        var after = try read(job.manifest)
        XCTAssertEqual((after["cookies"] as? [Any])?.count, 0)
        after["cookies"] = before["cookies"]
        XCTAssertEqual(NSDictionary(dictionary: after), NSDictionary(dictionary: before))
    }

    func testFailureKeepsCookiesAt23HoursAndStripsAt25() throws {
        let early = try makeJob("early", status: "failed", finishedAgo: 23 * 3600)
        let late = try makeJob("late", status: "failed", finishedAgo: 25 * 3600)
        let swept = JobCleanup.sweep(directory: directory, now: now)
        XCTAssertEqual(swept, ["late.json"])
        XCTAssertTrue(try containsSecret(early.manifest))
        XCTAssertFalse(try containsSecret(late.manifest))
    }

    func testRunningQueuedAndStatuslessJobsAreUntouched() throws {
        var untouched: [URL] = []
        for (id, status) in [("run", "running"), ("launch", "launching"), ("queue", "queued"), ("retry", "retry_requested"), ("none", nil)] {
            untouched.append(try makeJob(id, status: status, finishedAgo: 90 * 3600).manifest)
        }
        let bytes = try untouched.map { try Data(contentsOf: $0) }
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now), [])
        XCTAssertEqual(try untouched.map { try Data(contentsOf: $0) }, bytes)
    }

    func testUnreadableStatusLeavesTheJobAlone() throws {
        let job = try makeJob("half", status: "success")
        try Data("{\"overall_stat".utf8).write(to: job.status)
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now), [])
        XCTAssertTrue(try containsSecret(job.manifest))
    }

    func testTwoJobsAtOnceOnlyTheFinishedOneChanges() throws {
        let done = try makeJob("done", status: "success")
        let busy = try makeJob("busy", status: "running")
        _ = JobCleanup.sweep(directory: directory, now: now)
        XCTAssertFalse(try containsSecret(done.manifest))
        XCTAssertTrue(try containsSecret(busy.manifest))
    }

    func testSkippedJobsAreNotReadAgain() throws {
        let job = try makeJob("a", status: "success")
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now, skipping: ["a.json"]), [])
        XCTAssertTrue(try containsSecret(job.manifest))
    }

    func testSweepOfAMissingFolderDoesNotFail() {
        let missing = directory.appendingPathComponent("nope")
        XCTAssertEqual(JobCleanup.sweep(directory: missing, now: now), [])
        XCTAssertEqual(JobCleanup.failInterruptedJobs(directory: missing, now: now), [])
    }

    func testPermissionsAreKept() throws {
        let owner = try makeJob("owner", status: "success", permissions: 0o600)
        let group = try makeJob("group", status: "success", permissions: 0o640)
        _ = JobCleanup.sweep(directory: directory, now: now)
        for (url, expected) in [(owner.manifest, 0o600), (group.manifest, 0o640)] {
            let mode = try FileManager.default.attributesOfItem(atPath: url.path)[.posixPermissions] as? Int
            XCTAssertEqual(mode, expected)
        }
    }

    func testStrippedManifestStillOpensAsAJob() throws {
        let job = try makeJob("a", status: "success")
        _ = JobCleanup.sweep(directory: directory, now: now)
        let manifest = try read(job.manifest)
        XCTAssertEqual(manifest["source_page_url"] as? String, "https://example.invalid/course")
        XCTAssertFalse(JobCleanup.manifestHasCookies(at: job.manifest))
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now), ["a.json"])
    }

    // MARK: interrupted jobs

    func testJobsLeftRunningBecomeFailedAndAreSweptByTheSameRule() throws {
        let running = try makeJob("run", status: "running", finishedAgo: 5 * 3600)
        let launching = try makeJob("launch", status: "launching")
        let queued = try makeJob("queue", status: "queued")
        let changed = JobCleanup.failInterruptedJobs(directory: directory, now: now)
        XCTAssertEqual(Set(changed), ["run.json", "launch.json"])
        for job in [running, launching] {
            let status = try JSONDecoder.bridgeDecoder().decode(JobStatusPayload.self, from: Data(contentsOf: job.status))
            XCTAssertEqual(status.overallStatus, "failed")
            XCTAssertTrue(status.error?.contains("closed") == true)
            XCTAssertEqual(status.events.last?.level, "error")
            XCTAssertEqual(status.lessons.first?.status, "failed")
        }
        XCTAssertEqual(try read(queued.status)["overall_status"] as? String, "queued")
        // Failed now, so the 24 hour rule applies from this moment.
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now), [])
        XCTAssertEqual(JobCleanup.sweep(directory: directory, now: now.addingTimeInterval(25 * 3600)), ["run.json", "launch.json"])
        XCTAssertFalse(try containsSecret(running.manifest))
    }

    // MARK: remove and retry

    func testRemoveCoversOnlyFinishedJobs() throws {
        let done = try makeJob("done", status: "success")
        let failed = try makeJob("failed", status: "failed")
        let busy = try makeJob("busy", status: "running")
        let none = try makeJob("none", status: nil)
        XCTAssertEqual(Set(JobCleanup.removableFiles(manifestURL: done.manifest)), [done.manifest, done.status])
        XCTAssertEqual(Set(JobCleanup.removableFiles(manifestURL: failed.manifest)), [failed.manifest, failed.status])
        XCTAssertEqual(JobCleanup.removableFiles(manifestURL: busy.manifest), [])
        XCTAssertEqual(JobCleanup.removableFiles(manifestURL: none.manifest), [])
    }

    func testRetryNeedsCookiesAndSaysWhereToGetThem() throws {
        let job = try makeJob("a", status: "failed", finishedAgo: 30 * 3600)
        XCTAssertNil(JobCleanup.retryBlocker(manifestURL: job.manifest))
        _ = JobCleanup.sweep(directory: directory, now: now)
        let message = try XCTUnwrap(JobCleanup.retryBlocker(manifestURL: job.manifest))
        XCTAssertTrue(message.contains("Safari"))
        XCTAssertNotNil(JobCleanup.retryBlocker(manifestURL: directory.appendingPathComponent("gone.json")))
    }
}
