import XCTest
@testable import SWinyDLShared

final class StatusDecodingTests: XCTestCase {
    func testDecodesStatusWrittenWithSnakeCaseKeys() throws {
        let json = """
        {
          "job_id": "job-1", "command": "process-manifest", "overall_status": "success",
          "course_title": "Invented Course", "source_page_url": "https://example.invalid/course",
          "output_root": "/tmp/out", "total_lessons": 1, "completed_lessons": 1,
          "lessons": [{"lesson_id": "lesson-1", "title": "Week 1", "status": "success", "stage": "done"}]
        }
        """
        let status = try JSONDecoder.bridgeDecoder().decode(JobStatusPayload.self, from: Data(json.utf8))
        XCTAssertEqual(status.jobID, "job-1")
        XCTAssertEqual(status.overallStatus, "success")
        XCTAssertEqual(status.sourcePageURL, "https://example.invalid/course")
        XCTAssertEqual(status.lessons.first?.lessonID, "lesson-1")
    }
}

final class PythonStatusFixtureTests: XCTestCase {
    /// `tests/fixtures/python_status.json` is written by the Python backend; a Python test
    /// regenerates and compares it, so a renamed key on either side turns a test red.
    func testDecodesTheStatusThePythonBackendWrites() throws {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("tests/fixtures/python_status.json")
        let status = try JSONDecoder.bridgeDecoder().decode(JobStatusPayload.self, from: Data(contentsOf: url))
        XCTAssertEqual(status.jobID, "invented-job")
        XCTAssertEqual(status.overallStatus, "success")
        XCTAssertEqual(status.courseTitle, "Cloud Course")
        XCTAssertEqual(status.totalLessons, 1)
        XCTAssertEqual(status.completedLessons, 1)
        XCTAssertEqual(status.sourcePageURL, "https://swinburne.instructure.com/courses/72339/external_tools/405")
        XCTAssertEqual(status.requestedAction, "transcribe")
        XCTAssertEqual(status.deleteDownloadedMedia, true)
        XCTAssertEqual(status.lessons.first?.lessonID, "lesson-1")
        XCTAssertEqual(status.lessons.first?.status, "success")
        XCTAssertEqual(status.events.count, 4)
        XCTAssertEqual(status.events.last?.level, "success")
        XCTAssertNotNil(status.summaryPath)
    }
}

final class StatusCopyTests: XCTestCase {
    private func sample() -> JobStatusPayload {
        JobStatusPayload(
            jobID: "job-1", command: "process-manifest", overallStatus: "running",
            courseTitle: "Invented Course", sourcePageURL: "https://example.invalid/page",
            outputRoot: "/tmp/out", totalLessons: 2, completedLessons: 1,
            startedAt: "2026-01-01T00:00:00Z", updatedAt: "2026-01-01T00:01:00Z",
            elapsedSeconds: 60, activeLessonID: "l1", activeLessonTitle: "One",
            detail: "Working", requestedAction: "transcribe", diarizationMode: "off",
            deleteDownloadedMedia: true,
            lessons: [JobLessonStatus(lessonID: "l1", title: "One", status: "running", stage: "audio", detail: nil, error: nil)],
            events: [JobStatusEventPayload(timestamp: "t", level: "info", message: "m")],
            summaryPath: "/tmp/out/summary.json", error: nil)
    }

    func testWithChangesOnlyTheNamedFields() throws {
        let original = sample()
        let copy = original.with {
            $0.overallStatus = "failed"
            $0.error = "boom"
            $0.activeLessonID = nil
        }
        XCTAssertEqual(copy.overallStatus, "failed")
        XCTAssertEqual(copy.error, "boom")
        XCTAssertNil(copy.activeLessonID)
        // Everything else is carried over, so a field added later cannot be dropped by a copy.
        let encoder = JSONEncoder.bridgeEncoder()
        var restored = try JSONSerialization.jsonObject(with: encoder.encode(copy)) as! [String: Any]
        var expected = try JSONSerialization.jsonObject(with: encoder.encode(original)) as! [String: Any]
        for key in ["overall_status", "error", "active_lesson_id"] {
            restored.removeValue(forKey: key)
            expected.removeValue(forKey: key)
        }
        XCTAssertEqual(NSDictionary(dictionary: restored), NSDictionary(dictionary: expected))
    }
}
