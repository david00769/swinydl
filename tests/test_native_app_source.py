"""Identifier and plist checks for the native app.

Behaviour of the app's logic is tested in safari/Tests/SharedTests (swift test);
what is left here are names that other components must keep agreeing on.
"""
import plistlib
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SAFARI = REPO_ROOT / "safari"
EXTENSION_HANDLER = SAFARI / "SWinyDLSafariExtension" / "Sources" / "SafariWebExtensionHandler.swift"


class NativeAppIdentifierTests(unittest.TestCase):
    def test_app_registers_the_url_scheme_the_extension_opens(self):
        with (SAFARI / "SWinyDLSafariApp" / "Info.plist").open("rb") as handle:
            info = plistlib.load(handle)
        schemes = [s for entry in info["CFBundleURLTypes"] for s in entry["CFBundleURLSchemes"]]
        self.assertIn("swinydl", schemes)
        self.assertIn('"swinydl://open"', EXTENSION_HANDLER.read_text(encoding="utf-8"))

    def test_native_bridge_operations_match_the_extension_messages(self):
        handler = EXTENSION_HANDLER.read_text(encoding="utf-8")
        background = (
            SAFARI / "SWinyDLSafariExtension" / "Resources" / "WebExtension" / "background.js"
        ).read_text(encoding="utf-8")
        for operation in ("open_app", "save_debug_log"):
            self.assertIn(operation, handler)
            self.assertIn(operation, background)

    def test_app_and_extension_entitlements_share_one_app_group(self):
        groups = []
        for target in ("SWinyDLSafariApp", "SWinyDLSafariExtension"):
            with (SAFARI / target / f"{target}.entitlements").open("rb") as handle:
                entitlements = plistlib.load(handle)
            self.assertTrue(entitlements["com.apple.security.app-sandbox"])
            groups.append(entitlements["com.apple.security.application-groups"])
        self.assertEqual(groups[0], groups[1])


if __name__ == "__main__":
    unittest.main()
