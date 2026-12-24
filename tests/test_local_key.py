"""A damaged earlier transcript JSON must not stop a local file from being processed."""

import json
import tempfile
import unittest
from pathlib import Path

from swinydl.models import LessonManifest
from swinydl.workflow import _local_file_key


class LocalKeyTests(unittest.TestCase):
    def test_a_recorded_json_with_a_null_lesson_is_safe(self):
        lesson = LessonManifest(
            lesson_id="lecture", title="lecture", date=None, lesson_url="/x/lecture.wav", index=1, assets=[]
        )
        for recorded in ({"lesson": None}, {"lesson": "text"}, {"lesson": {"lesson_url": None}}, []):
            with tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                plain = _local_file_key(root, lesson, Path("/x/lecture.wav"))
                (root / f"{plain}.json").write_text(json.dumps(recorded), encoding="utf-8")
                self.assertEqual(_local_file_key(root, lesson, Path("/x/lecture.wav")), plain)


if __name__ == "__main__":
    unittest.main()
