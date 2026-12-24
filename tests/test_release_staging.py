import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STAGE_SCRIPT = REPO_ROOT / "scripts" / "stage_release_files.sh"


class ReleaseStagingTests(unittest.TestCase):
    """The folder that goes into the DMG, built without compiling anything."""

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.stage = Path(cls._temp.name) / "SWinyDL"
        subprocess.run(["bash", str(STAGE_SCRIPT), str(cls.stage)], check=True, cwd=REPO_ROOT)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def test_every_licence_file_named_by_license_and_notices_is_staged(self):
        named = set()
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            named |= set(re.findall(r"LICENSES/[A-Za-z0-9._-]+\.(?:txt|md)", (REPO_ROOT / name).read_text(encoding="utf-8")))
        self.assertIn("LICENSES/MIT.txt", named)
        self.assertIn("LICENSES/PolyForm-Noncommercial-1.0.0.md", named)
        for relative in sorted(named):
            self.assertTrue((self.stage / relative).is_file(), f"{relative} is not in the staged folder")

    def test_notices_name_fluidaudio_and_ship_its_licence(self):
        notices = (self.stage / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("FluidAudio", notices)
        self.assertIn("Apache", notices)

    def test_vendor_is_empty_even_when_models_are_downloaded_here(self):
        self.assertTrue((self.stage / "vendor").is_dir())
        self.assertEqual(list((self.stage / "vendor").iterdir()), [])

    def test_runtime_files_are_staged(self):
        for relative in (
            "install.sh",
            "pyproject.toml",
            "uv.lock",
            "README.md",
            "USER-GUIDE.md",
            "WebExtension/manifest.json",
            "SWinyDL-WebExtension.zip",
            "swinydl/main.py",
        ):
            self.assertTrue((self.stage / relative).exists(), relative)
        self.assertNotIn("__pycache__", {path.name for path in (self.stage / "swinydl").iterdir()})


if __name__ == "__main__":
    unittest.main()
