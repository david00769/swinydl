from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from swinydl.auth import CookieSession
from swinydl.manifest import load_process_manifest, status_path_for_manifest
from swinydl.models import BrowserCookie, CourseManifest, LessonAsset, LessonManifest
from swinydl.workflow import process_manifest


def manifest_payload(temp_dir: str) -> dict[str, object]:
    return {
        "source_page_url": "https://swinburne.instructure.com/courses/72339/external_tools/405",
        "course_url": "https://echo360.org.au/section/uuid/home",
        "host": "https://echo360.org.au",
        "selected_lesson_ids": ["lesson-1"],
        "requested_action": "transcribe",
        "delete_downloaded_media": True,
        "cookies": [
            {
                "name": "sessionid",
                "value": "abc123",
                "domain": ".echo360.org.au",
                "path": "/",
                "secure": True,
                "httpOnly": True,
            }
        ],
        "course": {
            "source_url": "https://echo360.org.au/section/uuid/home",
            "hostname": "https://echo360.org.au",
            "platform": "cloud",
            "course_uuid": "uuid",
            "course_id": None,
            "course_title": "Cloud Course",
            "lessons": [
                {
                    "lesson_id": "lesson-1",
                    "title": "Lesson One",
                    "date": "2026-04-01",
                    "lesson_url": "https://echo360.org.au/lesson/lesson-1/classroom",
                    "index": 1,
                    "assets": [
                        {
                            "kind": "caption",
                            "url": "https://cdn.example/lesson-1.vtt",
                            "ext": "vtt",
                        }
                    ],
                }
            ],
        },
        "output_root": temp_dir,
        "temp_root": str(Path(temp_dir) / "bridge-temp"),
        "log_root": str(Path(temp_dir) / "bridge-logs"),
        "keep_audio": False,
        "keep_video": False,
        "transcript_source": "auto",
        "asr_backend": "auto",
        "diarization_mode": "off",
    }


class ManifestTests(unittest.TestCase):
    def test_load_process_manifest_rebuilds_course_and_cookies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "job.json"
            path.write_text(json.dumps(manifest_payload(temp_dir)), encoding="utf-8")

            manifest = load_process_manifest(path)

        self.assertEqual(manifest.selected_lesson_ids, ("lesson-1",))
        self.assertEqual(manifest.course.course_title, "Cloud Course")
        self.assertEqual(manifest.cookies[0].name, "sessionid")
        self.assertTrue(manifest.delete_downloaded_media)
        self.assertEqual(manifest.temp_root, Path(temp_dir) / "bridge-temp")
        self.assertEqual(manifest.log_root, Path(temp_dir) / "bridge-logs")

    def test_load_process_manifest_tolerates_redacted_diagnostic_cookies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            payload = manifest_payload(temp_dir)
            payload["cookies"] = "[REDACTED]"
            path = Path(temp_dir) / "job.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            manifest = load_process_manifest(path)

        self.assertEqual(manifest.cookies, [])
        self.assertEqual(manifest.course.course_title, "Cloud Course")

    def test_load_process_manifest_accepts_the_cookie_free_file_the_app_leaves(self):
        # The app replaces the cookies with an empty list once a job has finished.
        with tempfile.TemporaryDirectory() as temp_dir:
            payload = manifest_payload(temp_dir)
            payload["cookies"] = []
            path = Path(temp_dir) / "job.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            manifest = load_process_manifest(path)

        self.assertEqual(manifest.cookies, [])
        self.assertEqual(manifest.selected_lesson_ids, ("lesson-1",))

    def test_cookie_session_exports_cookie_file(self):
        session = CookieSession(
            [BrowserCookie(name="sessionid", value="abc123", domain=".echo360.org.au", secure=True)]
        )

        cookie_file = Path(session.cookie_file())
        self.addCleanup(cookie_file.unlink, missing_ok=True)
        content = cookie_file.read_text(encoding="utf-8")

        self.assertIn("sessionid", content)
        self.assertIn(".echo360.org.au", content)

    def test_cookie_file_is_owner_only_from_the_start(self):
        import os
        import stat

        session = CookieSession(
            [BrowserCookie(name="sessionid", value="abc123", domain=".echo360.org.au", secure=True)]
        )
        old_umask = os.umask(0o022)
        self.addCleanup(os.umask, old_umask)
        modes = []
        real_open = os.open

        def recording_open(path, flags, mode=0o777, **kwargs):
            if str(path).endswith(".txt") and "swinydl-cookies" in str(path):
                modes.append((flags, mode))
            return real_open(path, flags, mode, **kwargs)

        with patch("swinydl.auth.os.open", side_effect=recording_open):
            cookie_file = Path(session.cookie_file())
        self.addCleanup(cookie_file.unlink, missing_ok=True)
        first_flags, first_mode = modes[0]
        self.assertTrue(first_flags & os.O_EXCL, "the file is created new, before any cookie is written")
        self.assertTrue(all(mode == 0o600 for _, mode in modes), modes)
        self.assertEqual(stat.S_IMODE(cookie_file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(cookie_file.parent.stat().st_mode) & 0o077, 0)

    def test_a_late_failure_keeps_the_lessons_already_recorded(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "job.json"
            manifest_path.write_text(json.dumps(manifest_payload(temp_dir)), encoding="utf-8")
            from swinydl.models import TranscriptSegment

            with patch("swinydl.workflow.load_native_caption_segments") as load_native, patch(
                "swinydl.workflow._write_run_manifest", side_effect=RuntimeError("late boom")
            ):
                load_native.return_value = [TranscriptSegment(start=0.0, end=1.0, text="Hello world")]
                with self.assertRaises(RuntimeError):
                    process_manifest(manifest_path)
            status = json.loads(status_path_for_manifest(manifest_path).read_text(encoding="utf-8"))

        self.assertEqual(status["overall_status"], "failed")
        self.assertIn("late boom", status["error"])
        self.assertEqual(len(status["lessons"]), 1)
        self.assertEqual(status["lessons"][0]["stage"], "done")
        self.assertEqual(status["total_lessons"], 1)
        self.assertEqual(status["completed_lessons"], 1)

    def test_process_manifest_uses_manifest_course_and_writes_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "job.json"
            manifest_path.write_text(json.dumps(manifest_payload(temp_dir)), encoding="utf-8")
            with patch("swinydl.workflow.load_native_caption_segments") as load_native:
                load_native.return_value = [
                    __import__("swinydl.models", fromlist=["TranscriptSegment"]).TranscriptSegment(
                        start=0.0, end=1.0, text="Hello world"
                    )
                ]
                summary = process_manifest(manifest_path)

            self.assertEqual(summary.command, "process-manifest")
            self.assertEqual(summary.results[0].status, "success")
            status_payload = json.loads(status_path_for_manifest(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(status_payload["overall_status"], "success")
            self.assertEqual(status_payload["completed_lessons"], 1)
            self.assertEqual(status_payload["requested_action"], "transcribe")
            self.assertEqual(status_payload["diarization_mode"], "off")
            self.assertTrue(status_payload["delete_downloaded_media"])
            self.assertIsNotNone(status_payload["started_at"])
            self.assertIsNotNone(status_payload["updated_at"])
            self.assertGreaterEqual(status_payload["elapsed_seconds"], 0)
            self.assertTrue(status_payload["events"])
            self.assertEqual(status_payload["lessons"][0]["stage"], "done")
            self.assertIn("TXT transcript", status_payload["lessons"][0]["detail"])
            self.assertEqual(
                [Path(path).name for path in status_payload["lessons"][0]["transcript_files"]],
                [
                    "2026-04-01__lesson-1__lesson-one.txt",
                    "2026-04-01__lesson-1__lesson-one.srt",
                    "2026-04-01__lesson-1__lesson-one.json",
                ],
            )
            self.assertTrue(status_payload["lessons"][0]["transcript_folder"].endswith("cloud-course"))

    def test_process_manifest_rediscovers_empty_manifest_assets(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            payload = manifest_payload(temp_dir)
            payload["course"]["lessons"][0]["assets"] = []
            manifest_path = Path(temp_dir) / "job.json"
            manifest_path.write_text(json.dumps(payload), encoding="utf-8")
            discovered = CourseManifest(
                source_url="https://echo360.org.au/section/uuid/home",
                hostname="https://echo360.org.au",
                platform="cloud",
                course_uuid="uuid",
                course_id=None,
                course_title="Cloud Course",
                lessons=[
                    LessonManifest(
                        lesson_id="lesson-1",
                        title="Lesson One",
                        date="2026-04-01",
                        lesson_url="https://echo360.org.au/lesson/lesson-1/classroom",
                        index=1,
                        assets=[
                            LessonAsset(
                                kind="caption",
                                url="https://cdn.example/lesson-1.vtt",
                                ext="vtt",
                            )
                        ],
                    )
                ],
            )
            with patch("swinydl.workflow.discover_course") as discover, patch(
                "swinydl.workflow.load_native_caption_segments"
            ) as load_native:
                discover.return_value = discovered
                load_native.return_value = [
                    __import__("swinydl.models", fromlist=["TranscriptSegment"]).TranscriptSegment(
                        start=0.0, end=1.0, text="Rediscovered captions"
                    )
                ]
                summary = process_manifest(manifest_path)

            self.assertEqual(summary.results[0].status, "success")
            discover.assert_called_once()
            status_payload = json.loads(status_path_for_manifest(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(status_payload["overall_status"], "success")

    def test_empty_asset_failure_names_selected_lesson(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            payload = manifest_payload(temp_dir)
            payload["course"]["lessons"][0]["assets"] = []
            manifest_path = Path(temp_dir) / "job.json"
            manifest_path.write_text(json.dumps(payload), encoding="utf-8")
            discovered = CourseManifest(
                source_url="https://echo360.org.au/section/uuid/home",
                hostname="https://echo360.org.au",
                platform="cloud",
                course_uuid="uuid",
                course_id=None,
                course_title="Cloud Course",
                lessons=[
                    LessonManifest(
                        lesson_id="lesson-1",
                        title="Lesson One",
                        date="2026-04-01",
                        lesson_url="https://echo360.org.au/lesson/lesson-1/classroom",
                        index=1,
                        assets=[],
                    )
                ],
            )
            with patch("swinydl.workflow.discover_course") as discover:
                discover.return_value = discovered
                summary = process_manifest(manifest_path)

            self.assertEqual(summary.results[0].status, "failed")
            self.assertIn(
                "No downloadable media or caption asset was found for this lesson: Lesson One (lesson-1).",
                summary.results[0].error,
            )
            status_payload = json.loads(status_path_for_manifest(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(status_payload["overall_status"], "failed")
            self.assertIn("No downloadable media or caption asset", status_payload["lessons"][0]["error"])
