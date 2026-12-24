import subprocess
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


class InstallScriptTests(unittest.TestCase):
    def test_install_script_has_valid_shell_syntax(self):
        subprocess.run(
            ["bash", "-n", str(REPO_ROOT / "install.sh")],
            check=True,
            cwd=REPO_ROOT,
        )

    def test_install_script_reports_an_old_browser_profile_but_never_deletes_it(self):
        script = (Path(__file__).resolve().parents[1] / "install.sh").read_text(encoding="utf-8")
        self.assertIn("swinydl/browser-profile", script)
        self.assertNotIn("rm -r", script.split("OLD_PROFILE_DIR=")[1].split("Running SWinyDL doctor")[0])

    def test_install_script_goes_on_when_doctor_reports_a_problem(self):
        lines = (REPO_ROOT / "install.sh").read_text(encoding="utf-8").splitlines()
        doctor = [line for line in lines if line.startswith('"$VENV_PYTHON" -m swinydl.main doctor')]
        self.assertEqual(len(doctor), 1)
        self.assertIn("||", doctor[0])

    def test_install_script_repair_mode_fails_before_prompt_without_prebuilt_app(self):
        result = subprocess.run(
            ["bash", str(REPO_ROOT / "install.sh"), "--repair", "--non-interactive", "--skip-open"],
            check=False,
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
        )

        self.assertNotEqual(result.returncode, 0)
        combined = result.stdout + result.stderr
        self.assertTrue(
            "Repair setup requires a prebuilt SWinyDLSafariApp.app" in combined
            or "This SWinyDL folder is missing required runtime files" in combined,
            combined,
        )
        self.assertNotIn("Press Enter to continue", combined)

    def test_install_script_is_tracked_executable(self):
        mode = (REPO_ROOT / "install.sh").stat().st_mode

        self.assertTrue(mode & 0o111)

    def test_build_app_script_has_valid_shell_syntax(self):
        subprocess.run(
            ["bash", "-n", str(REPO_ROOT / "scripts" / "build_app.sh")],
            check=True,
            cwd=REPO_ROOT,
        )

    def test_scripts_keep_the_flags_and_entitlements_others_call_them_with(self):
        install = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        build = (REPO_ROOT / "scripts" / "build_app.sh").read_text(encoding="utf-8")
        package = (REPO_ROOT / "scripts" / "package_release.sh").read_text(encoding="utf-8")

        for flag in ("--repair", "--non-interactive", "--skip-open", "--build-from-source"):
            self.assertIn(flag, install)
        for flag in ("--skip-register", "--build-root", "--output", "--version"):
            self.assertIn(flag, build)
        self.assertIn("SWinyDLSafariExtension.entitlements", build)
        self.assertIn("SWinyDLSafariApp.entitlements", build)
        self.assertIn("--skip-register", package)


if __name__ == "__main__":
    unittest.main()
