"""A transcript is never silently replaced, and a failed re-run never destroys a good one."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from swinydl.models import ProcessOptions, TranscribeOptions, TranscriptSegment
from swinydl.workflow import process_course, transcribe_file
from test_workflow import FakeBrowser, fake_course

SRT = "1\n00:00:00,000 --> 00:00:01,000\n{text}\n"


def write_srt(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SRT.format(text=text), encoding="utf-8")
    return path


class LocalFileTests(unittest.TestCase):
    def test_same_stem_in_two_folders_gives_two_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            options = TranscribeOptions(output_root=root / "out")
            first = transcribe_file(write_srt(root / "week1" / "lecture.srt", "first week"), options)
            second = transcribe_file(write_srt(root / "week2" / "lecture.srt", "second week"), options)

            self.assertEqual((first.status, second.status), ("success", "success"))
            self.assertNotEqual(first.artifacts.json_path, second.artifacts.json_path)
            self.assertIn("first week", first.artifacts.txt_path.read_text(encoding="utf-8"))
            self.assertIn("second week", second.artifacts.txt_path.read_text(encoding="utf-8"))

    def test_the_first_source_keeps_its_existing_output_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = transcribe_file(write_srt(root / "a" / "lecture.srt", "text"), TranscribeOptions(output_root=root / "out"))
            self.assertEqual(result.artifacts.json_path.name, "undated__lecture__lecture.json")

    def test_a_failed_rerun_leaves_the_earlier_json_byte_identical(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = write_srt(root / "lecture.srt", "good text")
            options = TranscribeOptions(output_root=root / "out", force=True)
            first = transcribe_file(source, options)
            before = first.artifacts.json_path.read_bytes()

            source.unlink()
            second = transcribe_file(source, options)

            self.assertEqual(second.status, "failed")
            self.assertEqual(first.artifacts.json_path.read_bytes(), before)
            self.assertEqual(json.loads(before)["status"], "success")
            self.assertNotEqual(second.artifacts.json_path, first.artifacts.json_path)
            self.assertTrue(second.artifacts.json_path.exists())

    def test_same_source_again_is_skipped_and_force_replaces_it(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = write_srt(root / "lecture.srt", "old text")
            first = transcribe_file(source, TranscribeOptions(output_root=root / "out"))
            write_srt(source, "new text")

            again = transcribe_file(source, TranscribeOptions(output_root=root / "out"))
            self.assertEqual(again.status, "skipped")
            self.assertIn("old text", first.artifacts.txt_path.read_text(encoding="utf-8"))

            forced = transcribe_file(source, TranscribeOptions(output_root=root / "out", force=True))
            self.assertEqual(forced.status, "success")
            self.assertIn("new text", forced.artifacts.txt_path.read_text(encoding="utf-8"))
            self.assertEqual(forced.artifacts.json_path, first.artifacts.json_path)


class CourseTests(unittest.TestCase):
    def test_a_failed_forced_rerun_leaves_the_earlier_json_byte_identical(self):
        segment = TranscriptSegment(start=0.0, end=1.0, text="Hello world")
        with tempfile.TemporaryDirectory() as temp_dir:
            url = "https://swinydl.org.au/section/uuid/home"
            patches = (
                patch("swinydl.workflow.course_session", lambda *_a, **_k: FakeBrowser()),
                patch("swinydl.workflow.discover_course", return_value=fake_course()),
            )
            with patches[0], patches[1]:
                with patch("swinydl.workflow.load_native_caption_segments", return_value=[segment]):
                    first = process_course(url, ProcessOptions(output_root=Path(temp_dir), diarization_mode="off"))
                json_path = first.results[0].artifacts.json_path
                before = json_path.read_bytes()
                with patch("swinydl.workflow.load_native_caption_segments", side_effect=RuntimeError("network down")):
                    second = process_course(
                        url, ProcessOptions(output_root=Path(temp_dir), diarization_mode="off", force=True)
                    )

            self.assertEqual(second.results[0].status, "failed")
            self.assertEqual(json_path.read_bytes(), before)
            self.assertTrue(second.results[0].artifacts.json_path.exists())
            self.assertNotEqual(second.results[0].artifacts.json_path, json_path)


if __name__ == "__main__":
    unittest.main()
