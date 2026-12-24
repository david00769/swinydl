from __future__ import annotations

"""System-level helpers for local tools, SSL setup, and runtime diagnostics."""

import importlib.util
from pathlib import Path
import ssl
import shutil
import subprocess

import requests

_TRUSTSTORE_CONFIGURED = False


def find_xcodebuild_binary() -> str | None:
    """Return the `xcodebuild` executable on PATH, if present."""
    return shutil.which("xcodebuild")


def xcode_select_path() -> str | None:
    """Return the active Xcode developer directory, if configured."""
    xcode_select = shutil.which("xcode-select")
    if xcode_select is None:
        return None
    try:
        completed = subprocess.run(
            [xcode_select, "-p"],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:  # pragma: no cover - depends on local Xcode tooling
        return None
    path = completed.stdout.strip()
    return path or None


def xcode_first_launch_ready() -> bool | None:
    """Return whether Xcode first-launch tasks and license acceptance are complete."""
    xcodebuild = find_xcodebuild_binary()
    if xcodebuild is None:
        return None
    try:
        completed = subprocess.run(
            [xcodebuild, "-checkFirstLaunchStatus"],
            check=False,
            capture_output=True,
            text=True,
        )
    except Exception:  # pragma: no cover - depends on local Xcode tooling
        return None
    return completed.returncode == 0


def find_swift_binary() -> str | None:
    """Return the `swift` executable on PATH, if present."""
    return shutil.which("swift")


def find_xcodegen_binary() -> str | None:
    """Return the `xcodegen` executable on PATH, if present."""
    return shutil.which("xcodegen")


def swift_version() -> str | None:
    """Return the installed Swift version string for diagnostics."""
    swift = find_swift_binary()
    if swift is None:
        return None
    try:
        completed = subprocess.run(
            [swift, "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:  # pragma: no cover - depends on local swift toolchain
        return None
    first_line = completed.stdout.splitlines()[0] if completed.stdout else ""
    return first_line.strip() or None


def _repo_root(base_dir: Path | None) -> Path:
    """The folder holding `swinydl/`, not the working folder, unless a base is given."""
    return (base_dir or Path(__file__).resolve().parents[1]).resolve()


def safari_project_path(base_dir: Path | None = None) -> Path:
    """Return the generated Safari Xcode project path."""
    root = _repo_root(base_dir)
    return root / "safari" / "SWinyDLSafari.xcodeproj"


def safari_project_spec_path(base_dir: Path | None = None) -> Path:
    """Return the Safari XcodeGen project spec path."""
    root = _repo_root(base_dir)
    return root / "safari" / "project.yml"


def safari_built_app_path(base_dir: Path | None = None) -> Path:
    """Return the deterministic local build output path for the Safari wrapper app."""
    root = _repo_root(base_dir)
    return root / "safari" / ".build" / "Debug" / "SWinyDLSafariApp.app"


def safari_extension_bundle_path(base_dir: Path | None = None) -> Path:
    """Return the embedded Safari extension bundle path inside the built app."""
    return safari_built_app_path(base_dir) / "Contents" / "PlugIns" / "SWinyDLSafariExtension.appex"


def configure_runtime_ssl() -> bool:
    """Inject the macOS trust store into Python SSL handling when available."""
    global _TRUSTSTORE_CONFIGURED
    if _TRUSTSTORE_CONFIGURED:
        return True
    if importlib.util.find_spec("truststore") is None:
        return False
    import truststore

    truststore.inject_into_ssl()
    _TRUSTSTORE_CONFIGURED = True
    return True


def ffmpeg_version() -> str | None:
    """Return the local ffmpeg version string for diagnostics."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return None
    try:
        completed = subprocess.run(
            [ffmpeg, "-version"],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:  # pragma: no cover - depends on local ffmpeg install
        return None
    first_line = completed.stdout.splitlines()[0] if completed.stdout else ""
    return first_line.strip() or None


def https_error_hint(exc: Exception, *, service: str) -> str:
    """Convert low-level HTTPS failures into a user-facing troubleshooting hint."""
    if isinstance(exc, (requests.exceptions.SSLError, ssl.SSLError)):
        return (
            f"{service} failed TLS certificate verification. "
            "This Python runtime is not trusting the required certificate chain. "
            "Use the macOS system trust store via truststore, or configure SSL_CERT_FILE / REQUESTS_CA_BUNDLE."
        )
    if isinstance(exc, requests.exceptions.RequestException):
        return f"{service} failed: {exc}"
    return str(exc)
