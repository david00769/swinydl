import XCTest
@testable import SWinyDLShared

final class JobLogsTests: XCTestCase {
    private var directory: URL!
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    override func setUpWithError() throws {
        directory = FileManager.default.temporaryDirectory
            .appendingPathComponent("swinydl-logs-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: directory)
    }

    private func run(_ script: String, log: URL) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", script]
        let handle = try JobLogs.attach(to: process, logURL: log, now: now)
        try process.run()
        try handle.close()
        process.waitUntilExit()
    }

    func testLogNameFollowsTheJobFile() {
        let manifest = directory.appendingPathComponent("abc-123.json")
        XCTAssertEqual(JobLogs.logURL(directory: directory, manifestURL: manifest).lastPathComponent, "abc-123.log")
    }

    func testBothStreamsLandInTheLogAndARetryAppends() throws {
        let log = JobLogs.logURL(directory: directory, manifestURL: directory.appendingPathComponent("job.json"))
        try run("echo to-out; echo Traceback-to-err >&2", log: log)
        try run("echo second-run >&2", log: log)
        let text = try String(contentsOf: log, encoding: .utf8)
        XCTAssertTrue(text.contains("to-out"))
        XCTAssertTrue(text.contains("Traceback-to-err"))
        XCTAssertTrue(text.contains("second-run"))
        XCTAssertLessThan(try XCTUnwrap(text.range(of: "to-out")).lowerBound, try XCTUnwrap(text.range(of: "second-run")).lowerBound)
        let mode = try FileManager.default.attributesOfItem(atPath: log.path)[.posixPermissions] as? Int
        XCTAssertEqual(mode, 0o600)
    }

    func testTheLauncherNeverPutsManifestContentsOnTheCommandLineOrInTheLog() throws {
        // The backend is given only the path of the job file; the cookies stay inside it.
        let secret = "invented-cookie-value-123"
        let manifest = directory.appendingPathComponent("job.json")
        try Data("{\"cookies\":[{\"name\":\"s\",\"value\":\"\(secret)\"}]}".utf8).write(to: manifest)
        let arguments = BackendInvocation.arguments(manifestURL: manifest)
        XCTAssertEqual(arguments, ["-m", "swinydl.main", "process-manifest", manifest.path])
        let log = JobLogs.logURL(directory: directory, manifestURL: manifest)
        try run("echo \"$@\"", log: log)
        XCTAssertFalse(try String(contentsOf: log, encoding: .utf8).contains(secret))
        XCTAssertFalse(arguments.joined(separator: " ").contains(secret))
    }

    func testALiveBackendHoldsTheLogEvenAfterTheAppClosesItsHandle() throws {
        let log = JobLogs.logURL(directory: directory, manifestURL: directory.appendingPathComponent("job.json"))
        XCTAssertFalse(JobLogs.backendIsAlive(logURL: log), "no log, no backend")
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sleep")
        process.arguments = ["30"]
        let handle = try JobLogs.attach(to: process, logURL: log, now: now)
        try process.run()
        try handle.close()
        defer { if process.isRunning { process.terminate(); process.waitUntilExit() } }
        XCTAssertTrue(JobLogs.backendIsAlive(logURL: log))
        process.terminate()
        process.waitUntilExit()
        XCTAssertFalse(JobLogs.backendIsAlive(logURL: log))
    }

    func testABackendThatIsKilledOutrightIsNotAlive() throws {
        let log = JobLogs.logURL(directory: directory, manifestURL: directory.appendingPathComponent("job.json"))
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sleep")
        process.arguments = ["30"]
        let handle = try JobLogs.attach(to: process, logURL: log, now: now)
        try process.run()
        try handle.close()
        kill(process.processIdentifier, SIGKILL)
        process.waitUntilExit()
        XCTAssertFalse(JobLogs.backendIsAlive(logURL: log))
    }

    func testLogsOlderThan30DaysAreRemoved() throws {
        let old = directory.appendingPathComponent("old.log")
        let recent = directory.appendingPathComponent("recent.log")
        let other = directory.appendingPathComponent("keep.txt")
        for (url, days) in [(old, 31.0), (recent, 29.0), (other, 90.0)] {
            try Data("x".utf8).write(to: url)
            try FileManager.default.setAttributes(
                [.modificationDate: now.addingTimeInterval(-days * 86_400)], ofItemAtPath: url.path)
        }
        XCTAssertEqual(JobLogs.removeExpired(in: directory, now: now), ["old.log"])
        XCTAssertFalse(FileManager.default.fileExists(atPath: old.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: recent.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: other.path))
        XCTAssertEqual(JobLogs.removeExpired(in: directory.appendingPathComponent("missing"), now: now), [])
    }
}
