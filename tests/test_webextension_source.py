import json
import unittest
from pathlib import Path

from swinydl.version import __version__


REPO_ROOT = Path(__file__).resolve().parents[1]
WEBEXTENSION = REPO_ROOT / "safari" / "SWinyDLSafariExtension" / "Resources" / "WebExtension"


class WebExtensionSourceTests(unittest.TestCase):
    def test_manifest_version_matches_package_version(self):
        manifest = json.loads((WEBEXTENSION / "manifest.json").read_text(encoding="utf-8"))

        self.assertEqual(__version__, manifest["version"])

    def test_manifest_covers_echo360_australia_iframes(self):
        manifest = json.loads((WEBEXTENSION / "manifest.json").read_text(encoding="utf-8"))
        content_script = manifest["content_scripts"][0]

        self.assertIn("*://echo360.net.au/*", manifest["host_permissions"])
        self.assertIn("*://*.echo360.net.au/*", manifest["host_permissions"])
        self.assertIn("*://echo360.net.au/*", content_script["matches"])
        self.assertIn("*://*.echo360.net.au/*", content_script["matches"])
        self.assertTrue(content_script["all_frames"])

    def test_popup_elements_the_script_uses_exist(self):
        html = (WEBEXTENSION / "popup.html").read_text(encoding="utf-8")
        script = (WEBEXTENSION / "popup.js").read_text(encoding="utf-8")

        for element in ("open-app", "check-all", "uncheck-all", "selection-controls",
                        "selection-count", "export-debug", "handoff", "course", "lesson-list"):
            self.assertIn(f'id="{element}"', html)
        self.assertNotIn("createObjectURL", script)

    def test_service_worker_does_not_use_domparser(self):
        # background.js is an MV3 service worker, where DOMParser does not exist.
        manifest = json.loads((WEBEXTENSION / "manifest.json").read_text(encoding="utf-8"))
        contents = (WEBEXTENSION / "background.js").read_text(encoding="utf-8")

        self.assertEqual(manifest["background"], {"service_worker": "background.js"})
        self.assertNotIn("new DOMParser", contents)


if __name__ == "__main__":
    unittest.main()
