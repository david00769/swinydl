"""A transcript and the kept media are two separate results of one request."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from swinydl.models import ProcessOptions
from swinydl.workflow import _record_result_state, process_course
from test_workflow import FakeBrowser, fake_course

URL = "https://swinydl.org.au/section/uuid/home"
KEY = "2026-04-01__lesson-1__lesson-one"


class KeptMediaTests(unittest.TestCase):
    def _run(self, root: Path, download):
        options = ProcessOptions(
            output_root=root,
            transcript_source="asr",
            requested_action="download_and_transcribe",
            delete_downloaded_media=False,
        )
        with patch("swinydl.workflow.course_session", lambda *_a, **_k: FakeBrowser()), patch(
            "swinydl.workflow.discover_course", return_value=fake_course()
        ), patch("swinydl.workflow.download_lesson_media", side_effect=download) as downloader, patch(
            "swinydl.workflow.transcribe_audio"
        ) as transcribe:
            summary = process_course(URL, options)
        return summary.results[0], downloader, transcribe

    def _existing_transcript(self, root: Path) -> tuple[Path, Path]:
        course_dir = root / "cloud-course"
        course_dir.mkdir(parents=True)
        json_path = course_dir / f"{KEY}.json"
        json_path.write_text(json.dumps({"status": "success", "transcript_source": "asr"}), encoding="utf-8")
        (course_dir / f"{KEY}.txt").write_text("earlier text", encoding="utf-8")
        return course_dir, json_path

    def test_existing_transcript_still_gets_its_media_once(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            course_dir, json_path = self._existing_transcript(Path(temp_dir))
            before = json_path.read_bytes()
            audio, video = course_dir / f"{KEY}__audio.m4a", course_dir / f"{KEY}__video.mp4"

            def download(_session, _lesson, destination, *, media, file_stem):
                self.assertEqual((destination, media, file_stem), (course_dir, "both", KEY))
                audio.write_text("a", encoding="utf-8")
                video.write_text("v", encoding="utf-8")
                return [audio, video]

            result, downloader, transcribe = self._run(Path(temp_dir), download)

            self.assertEqual(downloader.call_count, 1)
            transcribe.assert_not_called()
            self.assertEqual(result.status, "skipped")
            self.assertEqual(result.artifacts.downloaded_media_paths, [audio, video])
            self.assertEqual(json_path.read_bytes(), before)
            self.assertEqual((course_dir / f"{KEY}.txt").read_text(encoding="utf-8"), "earlier text")

            # The media is there now: a second click downloads nothing and still lists it.
            again, downloader, _ = self._run(Path(temp_dir), download=[])
            downloader.assert_not_called()
            self.assertEqual(sorted(again.artifacts.downloaded_media_paths), sorted([audio, video]))

    def test_a_failed_media_download_is_a_warning_and_leaves_the_transcript(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            _, json_path = self._existing_transcript(Path(temp_dir))
            before = json_path.read_bytes()
            result, _, _ = self._run(Path(temp_dir), [RuntimeError("HTTP Error 403")])

            self.assertEqual(result.status, "skipped")
            self.assertIn("HTTP Error 403", result.warning)
            self.assertEqual(json_path.read_bytes(), before)

    def test_a_missing_srt_is_not_reported_as_present(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            course_dir, _ = self._existing_transcript(Path(temp_dir))
            options = ProcessOptions(output_root=Path(temp_dir), transcript_source="asr")
            with patch("swinydl.workflow.course_session", lambda *_a, **_k: FakeBrowser()), patch(
                "swinydl.workflow.discover_course", return_value=fake_course()
            ):
                result = process_course(URL, options).results[0]
            states = {result.lesson.lesson_id: {}}
            _record_result_state(states, [], result)

            reported = [Path(path).name for path in states[result.lesson.lesson_id]["transcript_files"]]
            self.assertEqual(sorted(reported), [f"{KEY}.json", f"{KEY}.txt"])


if __name__ == "__main__":
    unittest.main()
