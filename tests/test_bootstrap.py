import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from swinydl import main
from swinydl.bootstrap import (
    DIARIZER_TARGET,
    PARAKEET_TARGET,
    bootstrap_models,
    ensure_runtime_model_artifacts,
)


class BootstrapTests(unittest.TestCase):
    def test_bootstrap_models_downloads_both_targets(self):
        calls = []

        def fake_snapshot_download(**kwargs):
            calls.append(kwargs)
            return kwargs["local_dir"]

        with tempfile.TemporaryDirectory() as temp_dir, patch(
            "swinydl.bootstrap._snapshot_download", return_value=fake_snapshot_download
        ):
            report = bootstrap_models(vendor_root=Path(temp_dir))

        self.assertEqual(len(report["results"]), 2)
        self.assertEqual({item["target"] for item in report["results"]}, {"parakeet", "diarizer"})
        self.assertEqual(
            {call["repo_id"] for call in calls},
            {
                "FluidInference/parakeet-tdt-0.6b-v3-coreml",
                "FluidInference/speaker-diarization-coreml",
            },
        )

    def test_bootstrap_downloads_the_pinned_revision_and_records_it_beside_the_files(self):
        calls = []

        def fake_snapshot_download(**kwargs):
            calls.append(kwargs)
            return kwargs["local_dir"]

        with tempfile.TemporaryDirectory() as temp_dir, patch(
            "swinydl.bootstrap._snapshot_download", return_value=fake_snapshot_download
        ):
            bootstrap_models(vendor_root=Path(temp_dir))
            recorded = {
                path.parent.name: path.read_text(encoding="utf-8").strip()
                for path in Path(temp_dir).glob("*/swinydl-revision.txt")
            }

        pins = {
            "FluidInference/parakeet-tdt-0.6b-v3-coreml": "7dd20fe6b1797d35f5e3307e8b1732d9a178edfe",
            "FluidInference/speaker-diarization-coreml": "df2625ac79a7ac6b65ad868fee6d80f320da4232",
        }
        self.assertEqual({call["repo_id"]: call["revision"] for call in calls}, pins)
        self.assertEqual(
            recorded,
            {
                "parakeet-tdt-0.6b-v3-coreml": pins["FluidInference/parakeet-tdt-0.6b-v3-coreml"],
                "speaker-diarization-coreml": pins["FluidInference/speaker-diarization-coreml"],
            },
        )

    def _run_with_present_files(self, recorded):
        calls = []

        def fake_snapshot_download(**kwargs):
            calls.append(kwargs)
            return kwargs["local_dir"]

        with tempfile.TemporaryDirectory() as temp_dir, patch(
            "swinydl.bootstrap._snapshot_download", return_value=fake_snapshot_download
        ), patch("swinydl.bootstrap._target_is_present", return_value=True):
            if recorded is not None:
                folder = Path(temp_dir) / PARAKEET_TARGET.local_dirname
                folder.mkdir(parents=True)
                (folder / "swinydl-revision.txt").write_text(recorded + "\n", encoding="utf-8")
            report = bootstrap_models(target="parakeet", vendor_root=Path(temp_dir))
        return report["results"][0], calls

    def test_present_files_with_the_pinned_revision_are_skipped(self):
        result, calls = self._run_with_present_files(PARAKEET_TARGET.revision)
        self.assertEqual(calls, [])
        self.assertTrue(result["skipped"])
        self.assertEqual(result["revision"], PARAKEET_TARGET.revision)

    def test_present_files_from_an_older_revision_are_downloaded_again(self):
        result, calls = self._run_with_present_files("0" * 40)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["revision"], PARAKEET_TARGET.revision)
        self.assertFalse(result["skipped"])
        self.assertEqual(result["revision"], PARAKEET_TARGET.revision)

    def test_present_files_with_no_record_are_kept_and_the_revision_is_reported_unknown(self):
        result, calls = self._run_with_present_files(None)
        self.assertEqual(calls, [])
        self.assertTrue(result["skipped"])
        self.assertIsNone(result["revision"])
        self.assertIn("--force", result["note"])

    def test_doctor_says_when_the_model_revision_is_unknown(self):
        import os

        from swinydl.health import _check_asr_backend_parakeet

        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(
            os.environ, {"ECHO360_PARAKEET_COREML_DIR": temp_dir}
        ), patch("swinydl.health.parakeet_backend_available", return_value=True), patch(
            "swinydl.health.parakeet_backend_status", return_value={"model_dir": temp_dir}
        ):
            unknown = _check_asr_backend_parakeet()
            (Path(temp_dir) / "swinydl-revision.txt").write_text("a" * 40 + "\n", encoding="utf-8")
            known = _check_asr_backend_parakeet()

        self.assertEqual(unknown["status"], "pass")
        self.assertIn("revision is unknown", unknown["summary"])
        self.assertIn("bootstrap-models --force", unknown["summary"])
        self.assertNotIn("unknown", known["summary"])

    def test_the_bootstrap_lock_lives_beside_the_models_whatever_the_temp_folder(self):
        import os

        with tempfile.TemporaryDirectory() as root:
            vendor, scratch = Path(root) / "vendor", Path(root) / "scratch"
            with patch.dict(os.environ, {"SWINYDL_TEMP_ROOT": str(scratch)}), patch(
                "swinydl.bootstrap.default_vendor_root", return_value=vendor
            ), patch("swinydl.bootstrap._missing_default_targets", return_value=None):
                ensure_runtime_model_artifacts("process")
            self.assertTrue((vendor / ".bootstrap.lock").exists())
            self.assertFalse(scratch.exists())

    def test_cli_bootstrap_models_routes_to_bootstrap_helper(self):
        with patch("swinydl.bootstrap.bootstrap_models", return_value={"results": []}) as bootstrap_fn:
            exit_code = main.main(["bootstrap-models"])

        self.assertEqual(exit_code, 0)
        bootstrap_fn.assert_called_once_with(target="all", force=False)

    def test_bootstrap_patterns_include_recursive_bundle_contents(self):
        all_patterns = set(PARAKEET_TARGET.allow_patterns) | set(DIARIZER_TARGET.allow_patterns)

        self.assertIn("Preprocessor.mlmodelc/**", all_patterns)
        self.assertIn("PldaRho.mlmodelc/**", all_patterns)
        self.assertIn("xvector-transform.json", all_patterns)

    def test_ensure_runtime_model_artifacts_bootstraps_process_when_defaults_are_missing(self):
        with patch("swinydl.bootstrap._missing_default_targets", return_value="all"), patch(
            "swinydl.bootstrap.bootstrap_models",
            return_value={"results": []},
        ) as bootstrap_fn, patch(
            "swinydl.bootstrap.normalize_local_model_layout",
            return_value={"actions": []},
        ):
            report = ensure_runtime_model_artifacts("process")

        self.assertTrue(report["bootstrapped"])
        bootstrap_fn.assert_called_once_with(target="all")

    def test_ensure_runtime_model_artifacts_bootstraps_process_manifest_when_defaults_are_missing(self):
        with patch("swinydl.bootstrap._missing_default_targets", return_value="parakeet"), patch(
            "swinydl.bootstrap.bootstrap_models",
            return_value={"results": []},
        ) as bootstrap_fn, patch(
            "swinydl.bootstrap.normalize_local_model_layout",
            return_value={"actions": []},
        ):
            report = ensure_runtime_model_artifacts("process-manifest")

        self.assertTrue(report["bootstrapped"])
        bootstrap_fn.assert_called_once_with(target="parakeet")

    def test_ensure_runtime_model_artifacts_never_runs_for_doctor(self):
        with patch("swinydl.bootstrap._missing_default_targets", return_value="all"), patch(
            "swinydl.bootstrap.bootstrap_models"
        ) as bootstrap_fn:
            self.assertIsNone(ensure_runtime_model_artifacts("doctor"))
        bootstrap_fn.assert_not_called()

    def test_bootstrap_models_still_normalizes_the_model_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            nested = root / "speaker-diarization-coreml" / "speaker-diarization"
            nested.mkdir(parents=True)
            (nested / "xvector-transform.json").write_text("{}", encoding="utf-8")
            with patch("swinydl.bootstrap._snapshot_download", return_value=lambda **kw: kw["local_dir"]):
                bootstrap_models(target="diarizer", vendor_root=root)
            self.assertTrue((root / "speaker-diarization-coreml" / "xvector-transform.json").exists())
            self.assertFalse(nested.exists())

    def test_ensure_runtime_model_artifacts_skips_inspect(self):
        self.assertIsNone(ensure_runtime_model_artifacts("inspect"))

    def test_bootstrap_models_skips_download_when_target_already_exists(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch(
            "swinydl.bootstrap._target_is_present",
            return_value=True,
        ), patch(
            "swinydl.bootstrap._snapshot_download"
        ) as snapshot_download:
            report = bootstrap_models(target="parakeet", vendor_root=Path(temp_dir))

        self.assertEqual(report["results"][0]["target"], "parakeet")
        self.assertTrue(report["results"][0]["skipped"])
        snapshot_download.assert_not_called()
