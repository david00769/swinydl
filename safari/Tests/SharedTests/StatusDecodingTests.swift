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
