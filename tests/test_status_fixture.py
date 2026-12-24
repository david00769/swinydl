"""The status file the Python backend writes is the file the Swift app reads.

`tests/fixtures/python_status.json` is a status written by `process_manifest` for an invented job.
This test regenerates it and compares; `safari/Tests/SharedTests/StatusDecodingTests.swift` decodes
the same file with the app's decoder. To change it deliberately, run with `REGENERATE_STATUS=1`.
"""

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from swinydl.manifest import status_path_for_manifest
from swinydl.models import TranscriptSegment
from swinydl.workflow import process_manifest
from tests.test_manifest import manifest_payload

FIXTURE = Path(__file__).parent / "fixtures" / "python_status.json"
FIXED_TIME = "2026-01-01T00:00:00.000000Z"


def written_status() -> dict:
    with tempfile.TemporaryDirectory() as temp_dir:
        manifest_path = Path(temp_dir) / "job.json"
        manifest_path.write_text(json.dumps(manifest_payload(temp_dir)), encoding="utf-8")
        with patch("swinydl.workflow.load_native_caption_segments") as load_native:
            load_native.return_value = [TranscriptSegment(start=0.0, end=1.0, text="Hello world")]
            process_manifest(manifest_path)
        text = status_path_for_manifest(manifest_path).read_text(encoding="utf-8").replace(temp_dir, "/TMP")
    status = json.loads(text)
    for key in ("started_at", "updated_at"):
        status[key] = FIXED_TIME
    status["elapsed_seconds"] = 0.0
    status["job_id"] = "invented-job"
    status["summary_path"] = re.sub(r"/_runs/[0-9a-f]+\.json$", "/_runs/RUN.json", status["summary_path"])
    for event in status.get("events", []):
        event["timestamp"] = FIXED_TIME
    return status


class StatusFixtureTests(unittest.TestCase):
    def test_the_fixture_is_what_the_backend_writes(self):
        status = written_status()
        if os.environ.get("REGENERATE_STATUS") == "1":
            FIXTURE.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.assertEqual(json.loads(FIXTURE.read_text(encoding="utf-8")), status)


if __name__ == "__main__":
    unittest.main()
