import XCTest
@testable import SWinyDLShared

final class ModelFilesTests: XCTestCase {
    private var vendor: URL!

    override func setUpWithError() throws {
        vendor = FileManager.default.temporaryDirectory.appendingPathComponent("swinydl-models-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: vendor, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: vendor)
    }

    private func sharedList() throws -> ModelFiles {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("swinydl/model_files.json")
        return try XCTUnwrap(ModelFiles.load(from: url))
    }

    func testReadsTheListThePythonCodeReads() throws {
        let list = try sharedList()
        XCTAssertEqual(list.parakeet.dirname, "parakeet-tdt-0.6b-v3-coreml")
        XCTAssertTrue(list.parakeet.files.contains("Encoder.mlmodelc"))
        XCTAssertEqual(list.diarizer.dirname, "speaker-diarization-coreml")
        XCTAssertTrue(list.diarizer.files.contains("PldaRho.mlmodelc"))
    }

    func testReadyOnlyWhenEveryListedFileExists() throws {
        let set = try sharedList().parakeet
        XCTAssertFalse(set.isReady(in: vendor))
        let directory = vendor.appendingPathComponent(set.dirname, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        for name in set.files {
            let url = directory.appendingPathComponent(name)
            if name.hasSuffix(".mlmodelc") {
                try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
            } else {
                try Data("x".utf8).write(to: url)
            }
        }
        XCTAssertTrue(set.isReady(in: vendor))
        try FileManager.default.removeItem(at: directory.appendingPathComponent(set.files[0]))
        XCTAssertFalse(set.isReady(in: vendor))
    }

    func testAMissingOrBrokenListIsNil() {
        XCTAssertNil(ModelFiles.load(from: vendor.appendingPathComponent("absent.json")))
        let broken = vendor.appendingPathComponent("broken.json")
        try? Data("{".utf8).write(to: broken)
        XCTAssertNil(ModelFiles.load(from: broken))
    }
}
