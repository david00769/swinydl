from __future__ import annotations

"""Runtime paths used for logs, caches, and outputs."""

import os
from pathlib import Path

def logs_dir() -> Path | None:
    """Return the log folder the app asked for, or None: the backend keeps no log folder of its own."""
    return _path_from_env("SWINYDL_LOG_ROOT")


def cache_dir() -> Path:
    """Return the package-local directory used for temporary downloads and run caches."""
    return temp_dir()


def temp_dir() -> Path:
    """Return the package-local temp directory for runtime scratch files."""
    if override := _path_from_env("SWINYDL_TEMP_ROOT"):
        return override
    return Path.cwd() / "temp"


def default_output_root() -> Path:
    """Return the default output directory in the current working tree."""
    return Path.cwd() / "swinydl-output"


def ensure_runtime_dirs() -> None:
    """Create the runtime directories needed by the app if they do not exist."""
    for directory in (logs_dir(), cache_dir()):
        if directory is not None:
            directory.mkdir(parents=True, exist_ok=True)


def _path_from_env(name: str) -> Path | None:
    value = os.environ.get(name)
    if not value:
        return None
    return Path(value).expanduser()
