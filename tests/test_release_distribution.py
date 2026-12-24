import re
import subprocess
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


class ReleaseDistributionTests(unittest.TestCase):
    def test_package_release_script_has_valid_shell_syntax(self):
        subprocess.run(
            ["bash", "-n", str(REPO_ROOT / "scripts" / "package_release.sh")],
            check=True,
            cwd=REPO_ROOT,
        )

    def test_every_workflow_action_is_pinned_to_a_commit(self):
        uses = []
        for workflow in WORKFLOWS.glob("*.y*ml"):
            uses += re.findall(r"uses:\s*(\S+)", workflow.read_text(encoding="utf-8"))
        self.assertTrue(uses)
        for action in uses:
            self.assertRegex(action, r"@[0-9a-f]{40}$", action)

    def test_release_uploads_the_dmg_with_its_checksum(self):
        # The app's updater refuses a download without <dmg>.sha256 beside it.
        workflow = (WORKFLOWS / "release-dmg.yaml").read_text(encoding="utf-8")
        package = (REPO_ROOT / "scripts" / "package_release.sh").read_text(encoding="utf-8")

        self.assertEqual(workflow.count("dist/*.dmg.sha256"), 2)
        self.assertIn("shasum -a 256", package)
        self.assertIn(".sha256", package)

    def test_ci_runs_every_suite_and_an_app_build(self):
        workflow = (WORKFLOWS / "build.yaml").read_text(encoding="utf-8")

        for command in ("unittest discover", "npm test", "swift test", "scripts/build_app.sh"):
            self.assertIn(command, workflow)
        self.assertNotIn("secrets.", workflow)

    def test_package_release_stages_the_required_payload(self):
        # The staging itself is run by tests/test_release_staging.py; these are the names
        # the install script and the app look for in the release.
        script = "\n".join(
            (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
            for name in ("package_release.sh", "stage_release_files.sh")
        )

        for name in (
            "SWinyDLSafariApp.app",
            "bin/parakeet-coreml-runner",
            "bin/speaker-diarizer-coreml-runner",
            "swinydl/main.py",
            "pyproject.toml",
            "uv.lock",
            "install.sh",
            "SWinyDL-WebExtension.zip",
        ):
            self.assertIn(name, script)


if __name__ == "__main__":
    unittest.main()
