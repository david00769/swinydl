"""A job that fails for any reason leaves a failed status holding the message, and never a cookie."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from swinydl import main
from swinydl.workflow import process_manifest

COOKIE_VALUE = "invented-cookie-value-0123456789"


def write_manifest(root: Path, **overrides) -> Path:
    payload = {
        "source_page_url": "https://swinydl.org.au/section/uuid/home",
        "course_url": "https://swinydl.org.au/section/uuid/home",
        "host": "https://swinydl.org.au",
        "selected_lesson_ids": ["lesson-1"],
        "cookies": [
            {"name": "session", "value": COOKIE_VALUE, "domain": "swinydl.org.au", "path": "/", "secure": True}
        ],
        "output_root": str(root / "out"),
        "temp_root": str(root / "temp"),
        "log_root": str(root / "logs"),
        "course": {
            "source_url": "https://swinydl.org.au/section/uuid/home",
            "hostname": "https://swinydl.org.au",
            "platform": "cloud",
            "course_uuid": "uuid",
            "course_id": None,
            "course_title": "Cloud Course",
            "lessons": [],
        },
    }
    payload.update(overrides)
    path = root / "job.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class ManifestFailureTests(unittest.TestCase):
    def test_an_unexpected_error_leaves_a_failed_status_with_the_message(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = write_manifest(root)
            with patch("swinydl.workflow._course_from_manifest", side_effect=RuntimeError("course load exploded")):
                with self.assertRaises(RuntimeError):
                    process_manifest(manifest)

            status = json.loads((root / "job.status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["overall_status"], "failed")
            self.assertIn("course load exploded", status["error"])
            self.assertIn("course load exploded", status["detail"])
            self.assertNotIn(COOKIE_VALUE, json.dumps(status))

    def test_an_unreadable_manifest_still_leaves_a_failed_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = root / "job.json"
            manifest.write_text('{"course_url": "https://swinydl.org.au/section/uuid/home"}', encoding="utf-8")
            with self.assertRaises(KeyError):
                process_manifest(manifest)

            status = json.loads((root / "job.status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["overall_status"], "failed")
            self.assertIn("source_page_url", status["error"])

    def test_the_command_exits_with_an_error_and_prints_no_cookie_value(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = write_manifest(root)
            stderr = io.StringIO()
            with patch("swinydl.bootstrap.ensure_runtime_model_artifacts", return_value=None), patch(
                "swinydl.workflow._course_from_manifest", side_effect=RuntimeError("course load exploded")
            ), redirect_stderr(stderr):
                with self.assertRaises(RuntimeError):
                    main.main(["process-manifest", str(manifest)])

            self.assertNotIn(COOKIE_VALUE, stderr.getvalue())
            self.assertEqual(json.loads((root / "job.status.json").read_text())["overall_status"], "failed")


if __name__ == "__main__":
    unittest.main()
