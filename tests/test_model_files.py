"""One list of model files: the Python runtime, the downloader and the Mac app all read it."""

import json
import tempfile
import unittest
from pathlib import Path

from swinydl import bootstrap, transcription

LIST = Path(transcription.__file__).with_name("model_files.json")


class ModelFilesTests(unittest.TestCase):
    def test_the_list_names_both_model_sets(self):
        data = json.loads(LIST.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"parakeet", "diarizer"})
        for entry in data.values():
            self.assertTrue(entry["dirname"])
            self.assertTrue(entry["files"])

    def test_readiness_needs_every_file_in_the_list(self):
        data = json.loads(LIST.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp_dir:
            for key, check in (
                ("parakeet", transcription._parakeet_coreml_models_exist),
                ("diarizer", transcription._diarizer_coreml_models_exist),
            ):
                directory = Path(temp_dir) / key
                directory.mkdir()
                files = data[key]["files"]
                for name in files:
                    (directory / name).mkdir() if name.endswith(".mlmodelc") else (directory / name).write_text("x")
                self.assertTrue(check(directory), key)
                last = directory / files[-1]
                last.rmdir() if last.is_dir() else last.unlink()
                self.assertFalse(check(directory), key)

    def test_the_downloader_fetches_exactly_the_listed_files(self):
        data = json.loads(LIST.read_text(encoding="utf-8"))
        for key, target in (("parakeet", bootstrap.PARAKEET_TARGET), ("diarizer", bootstrap.DIARIZER_TARGET)):
            expected = {f"{n}/**" if n.endswith(".mlmodelc") else n for n in data[key]["files"]}
            self.assertEqual(set(target.allow_patterns), expected)
            self.assertEqual(target.local_dirname, data[key]["dirname"])


if __name__ == "__main__":
    unittest.main()
