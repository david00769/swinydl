import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from unittest.mock import patch

from swinydl import main
from swinydl.bootstrap import ensure_runtime_model_artifacts as real_ensure
from swinydl.echo_exceptions import DiscoveryError


class CliTests(unittest.TestCase):
    def setUp(self):
        # main() fetches missing CoreML models before process/transcribe/doctor; a unit test
        # must never download them (a fresh clone or CI would pull about 1 GB).
        bootstrap = patch("swinydl.bootstrap.ensure_runtime_model_artifacts", return_value=None)
        bootstrap.start()
        self.addCleanup(bootstrap.stop)

    def test_cli_help_uses_verified_uv_run_examples(self):
        help_text = main.build_parser().format_help()

        self.assertIn("uv run swinydl process COURSE_URL --cookies-from-browser safari", help_text)
        self.assertIn("uv run swinydl process COURSE_URL --cookies cookies.txt", help_text)
        self.assertIn("uv run swinydl doctor", help_text)
        self.assertIn("copied SWinyDL folder or a source checkout", help_text)
        self.assertNotIn("app.py", help_text)
        self.assertNotIn("\n  swinydl process COURSE_URL", help_text)

    def test_url_without_subcommand_defaults_to_process(self):
        summary = SimpleNamespace(
            results=[],
            course=SimpleNamespace(course_title="Course"),
        )
        with patch("swinydl.workflow.process_course", return_value=summary) as process_course:
            exit_code = main.main(["https://swinydl.org.au/section/123/home", "--cookies-from-browser", "safari"])

        self.assertEqual(exit_code, 0)
        process_course.assert_called_once()
        self.assertEqual(process_course.call_args.args[1].cookies_from_browser, "safari")

    def test_extract_course_helpers_still_work(self):
        from swinydl.discovery import (
            extract_course_hostname,
            extract_course_uuid,
            is_echo360_cloud_host,
        )

        self.assertEqual(
            extract_course_hostname("https://swinydl.org.au/section/123/home"),
            "https://swinydl.org.au",
        )
        self.assertTrue(is_echo360_cloud_host("https://echo360.org.au"))
        self.assertEqual(
            extract_course_uuid("https://swinydl.org.au/section/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/home", True),
            "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        )

    def test_cli_returns_actionable_error_for_echo360_failures(self):
        stderr = MagicMock()
        with patch("swinydl.workflow.inspect_course", side_effect=DiscoveryError("TLS certificate verification failed")), patch(
            "sys.stderr", stderr
        ):
            exit_code = main.main(["inspect", "https://swinydl.org.au/section/123/home", "--cookies", "cookies.txt"])

        self.assertEqual(exit_code, 2)
        stderr.write.assert_called()

    def test_process_manifest_routes_to_manifest_workflow(self):
        summary = SimpleNamespace(
            results=[],
            course=SimpleNamespace(course_title="Course"),
        )
        with patch("swinydl.workflow.process_manifest", return_value=summary) as process_manifest:
            exit_code = main.main(["process-manifest", "/tmp/job.json"])

        self.assertEqual(exit_code, 0)
        process_manifest.assert_called_once_with("/tmp/job.json")


class ExitCodeTests(unittest.TestCase):
    """A command returns 1 when any unit of work failed."""

    def setUp(self):
        bootstrap = patch("swinydl.bootstrap.ensure_runtime_model_artifacts", return_value=None)
        bootstrap.start()
        self.addCleanup(bootstrap.stop)

    def _download(self, downloads):
        summary = SimpleNamespace(downloads=downloads, course=SimpleNamespace(course_title="Course"))
        with patch("swinydl.workflow.download_course", return_value=summary), patch("builtins.print"), patch(
            "swinydl.main.export_dataclass", return_value={}
        ):
            return main.main(["download", "https://swinydl.org.au/section/123/home", "--cookies", "cookies.txt"])

    def test_download_with_one_failed_entry_exits_1(self):
        downloads = [
            {"lesson_id": "a", "artifacts": ["a.m4a"]},
            {"lesson_id": "b", "artifacts": [], "error": "no media"},
        ]
        self.assertEqual(self._download(downloads), 1)

    def test_download_with_all_entries_good_exits_0(self):
        self.assertEqual(self._download([{"lesson_id": "a", "artifacts": ["a.m4a"]}]), 0)

    def _doctor(self, fail):
        report = {"summary": {"pass": 1, "warn": 0, "fail": fail, "ready": fail == 0}, "checks": []}
        with patch("swinydl.health.doctor", return_value=report), patch(
            "swinydl.health.format_doctor_report", return_value="report"
        ), patch("builtins.print"):
            return main.main(["doctor"])

    def test_doctor_exits_1_on_a_failed_check(self):
        self.assertEqual(self._doctor(1), 1)

    def test_doctor_exits_0_when_no_check_failed(self):
        self.assertEqual(self._doctor(0), 0)

    def test_doctor_never_calls_the_model_download(self):
        report = {"summary": {"pass": 1, "warn": 0, "fail": 0, "ready": True}, "checks": []}
        with patch("swinydl.bootstrap.ensure_runtime_model_artifacts", side_effect=real_ensure), patch(
            "swinydl.bootstrap._missing_default_targets", return_value="all"
        ), patch("swinydl.bootstrap.bootstrap_models") as download, patch(
            "swinydl.bootstrap.normalize_local_model_layout"
        ) as normalize, patch("swinydl.health.doctor", return_value=report), patch(
            "swinydl.health.format_doctor_report", return_value="report"
        ), patch("builtins.print"):
            main.main(["doctor"])
        download.assert_not_called()
        normalize.assert_not_called()
