"""The Python and JavaScript discovery code must read the same course the same way.

`tests/fixtures/expected_discovery.json` is the shared answer: this test checks the Python parser
against it, and `safari/WebExtensionTests/discovery.test.mjs` checks the extension's.
To change the answer deliberately, run this file with `REGENERATE_DISCOVERY=1`.
"""

import json
import os
import unittest
from pathlib import Path

from swinydl.discovery import _parse_classic_lessons, _parse_cloud_lessons

FIXTURES = Path(__file__).parent / "fixtures"
CLOUD_HOST = "https://echo.example.test"


def lesson_view(lesson) -> dict:
    return {
        "lesson_id": lesson.lesson_id,
        "title": lesson.title,
        "date": lesson.date,
        "lesson_url": lesson.lesson_url,
        "index": lesson.index,
        "assets": [
            {"kind": a.kind, "url": a.url, "label": a.label, "ext": a.ext} for a in lesson.assets
        ],
    }


def python_answer() -> dict:
    classic = json.loads((FIXTURES / "classic_section.json").read_text(encoding="utf-8"))
    cloud = json.loads((FIXTURES / "cloud_syllabus.json").read_text(encoding="utf-8"))
    classic_lessons, course_id, classic_title = _parse_classic_lessons(classic)
    cloud_lessons, cloud_title = _parse_cloud_lessons(CLOUD_HOST, cloud)
    return {
        "cloud_host": CLOUD_HOST,
        "classic": {
            "course_id": course_id,
            "course_title": classic_title,
            "lessons": [lesson_view(item) for item in classic_lessons],
        },
        "cloud": {"course_title": cloud_title, "lessons": [lesson_view(item) for item in cloud_lessons]},
    }


class DiscoveryAgreementTests(unittest.TestCase):
    def test_python_parsers_match_the_shared_answer(self):
        path = FIXTURES / "expected_discovery.json"
        answer = python_answer()
        if os.environ.get("REGENERATE_DISCOVERY") == "1":
            path.write_text(json.dumps(answer, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), answer)


if __name__ == "__main__":
    unittest.main()
