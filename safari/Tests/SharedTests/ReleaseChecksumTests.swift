import XCTest
@testable import SWinyDLShared

final class ReleaseChecksumTests: XCTestCase {
    private var file: URL!
    // SHA-256 of the bytes "invented dmg bytes\n".
    private var digest = ""

    override func setUpWithError() throws {
        file = FileManager.default.temporaryDirectory.appendingPathComponent("swinydl-\(UUID().uuidString).dmg")
        try Data("invented dmg bytes\n".utf8).write(to: file)
        digest = try ReleaseChecksum.sha256(of: file)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: file)
    }

    func testDigestOfKnownBytes() {
        XCTAssertEqual(digest.count, 64)
        XCTAssertEqual(
            try ReleaseChecksum.sha256(of: {
                let url = FileManager.default.temporaryDirectory.appendingPathComponent("empty-\(UUID().uuidString)")
                try? Data().write(to: url)
                return url
            }()),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    }

    func testAcceptsTheMatchingFile() throws {
        try ReleaseChecksum.verify(fileURL: file, fileName: "App.dmg", checksumText: "\(digest)  App.dmg\n")
        try ReleaseChecksum.verify(fileURL: file, fileName: "App.dmg", checksumText: "\(digest.uppercased()) *App.dmg")
    }

    func testRefusesAWrongDigest() {
        let wrong = String(repeating: "0", count: 64)
        XCTAssertThrowsError(try ReleaseChecksum.verify(fileURL: file, fileName: "App.dmg", checksumText: "\(wrong)  App.dmg")) {
            XCTAssertEqual($0 as? ReleaseChecksum.Failure, .mismatch)
        }
    }

    func testRefusesAMissingChecksum() {
        XCTAssertThrowsError(try ReleaseChecksum.verify(fileURL: file, fileName: "App.dmg", checksumText: nil)) {
            XCTAssertEqual($0 as? ReleaseChecksum.Failure, .missing)
        }
    }

    func testRefusesAChecksumForAnotherFileOrJunk() {
        for text in ["\(digest)  Other.dmg", "not a checksum", "", "\(digest.dropLast())  App.dmg"] {
            XCTAssertThrowsError(try ReleaseChecksum.verify(fileURL: file, fileName: "App.dmg", checksumText: text)) {
                XCTAssertEqual($0 as? ReleaseChecksum.Failure, .malformed, text)
            }
        }
    }

    func testChecksumNameFollowsTheDownload() {
        XCTAssertEqual(ReleaseChecksum.checksumName(for: "App.dmg"), "App.dmg.sha256")
    }

    func testAChecksumThatCouldNotBeDownloadedIsNotReportedAsMissing() {
        let unavailable = ReleaseChecksum.Failure.unavailable.errorDescription ?? ""
        XCTAssertTrue(unavailable.contains("Try again"))
        XCTAssertNotEqual(unavailable, ReleaseChecksum.Failure.missing.errorDescription)
    }
}
