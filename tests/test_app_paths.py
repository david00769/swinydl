"""The backend creates only the folders it is told to use."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from swinydl.app_paths import ensure_runtime_dirs


class RuntimeDirTests(unittest.TestCase):
    def test_no_application_support_folder_is_created(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as temp_root:
            environment = {"HOME": home, "SWINYDL_TEMP_ROOT": temp_root}
            with patch.dict(os.environ, environment), patch("pathlib.Path.home", return_value=Path(home)):
                os.environ.pop("SWINYDL_LOG_ROOT", None)
                ensure_runtime_dirs()
            self.assertFalse((Path(home) / "Library").exists())

    def test_the_log_folder_named_by_the_app_is_created(self):
        with tempfile.TemporaryDirectory() as root:
            environment = {"SWINYDL_TEMP_ROOT": f"{root}/temp", "SWINYDL_LOG_ROOT": f"{root}/logs"}
            with patch.dict(os.environ, environment):
                ensure_runtime_dirs()
            self.assertTrue((Path(root) / "logs").is_dir())
            self.assertTrue((Path(root) / "temp").is_dir())



class SafariPathTests(unittest.TestCase):
    def test_project_paths_do_not_depend_on_the_working_folder(self):
        from swinydl.system import safari_built_app_path, safari_project_path

        before = (safari_project_path(), safari_built_app_path())
        with tempfile.TemporaryDirectory() as elsewhere:
            previous = os.getcwd()
            os.chdir(elsewhere)
            try:
                after = (safari_project_path(), safari_built_app_path())
            finally:
                os.chdir(previous)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
