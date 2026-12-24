#!/bin/bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-${GITHUB_REF_NAME:-}}"

if [ -z "$VERSION" ]; then
  VERSION="$(
    cd "$REPO_ROOT"
    python3 - <<'PY'
from swinydl.version import __version__
print(f"v{__version__}")
PY
  )"
fi

case "$VERSION" in
  v*) ;;
  *) VERSION="v$VERSION" ;;
esac

BUILD_ROOT="$REPO_ROOT/dist/build"
STAGE_PARENT="$REPO_ROOT/dist/release/$VERSION"
STAGE_ROOT="$STAGE_PARENT/SWinyDL"
DMG_PATH="$REPO_ROOT/dist/SWinyDL-$VERSION.dmg"
RUNNER_PACKAGE="$REPO_ROOT/swift/ParakeetCoreMLRunner"

rm -rf "$STAGE_PARENT" "$DMG_PATH" "$DMG_PATH.sha256"
mkdir -p "$STAGE_ROOT"

cd "$REPO_ROOT"

APP_PATH="$STAGE_ROOT/SWinyDLSafariApp.app"
"$REPO_ROOT/scripts/build_app.sh" \
  --configuration Release \
  --build-root "$BUILD_ROOT" \
  --output "$APP_PATH" \
  --version "${VERSION#v}" \
  --skip-register

[ -d "$APP_PATH" ] || {
  printf 'Expected built app at %s\n' "$APP_PATH" >&2
  exit 1
}
[ -d "$APP_PATH/Contents/PlugIns/SWinyDLSafariExtension.appex" ] || {
  printf 'Built app is missing the embedded Safari extension.\n' >&2
  exit 1
}
[ -f "$APP_PATH/Contents/PlugIns/SWinyDLSafariExtension.appex/Contents/Resources/manifest.json" ] || {
  printf 'Built app is missing the Safari WebExtension manifest.\n' >&2
  exit 1
}

command -v swift >/dev/null 2>&1 || {
  printf 'swift is required to build release CoreML runner binaries.\n' >&2
  exit 1
}
[ -d "$RUNNER_PACKAGE" ] || {
  printf 'Missing Swift runner package at %s\n' "$RUNNER_PACKAGE" >&2
  exit 1
}

printf 'Building release CoreML runner binaries...\n'
swift build --package-path "$RUNNER_PACKAGE" -c release --product parakeet-coreml-runner
swift build --package-path "$RUNNER_PACKAGE" -c release --product speaker-diarizer-coreml-runner
RUNNER_BIN_DIR="$(swift build --package-path "$RUNNER_PACKAGE" -c release --show-bin-path)"
mkdir -p "$STAGE_ROOT/bin"
for runner in parakeet-coreml-runner speaker-diarizer-coreml-runner; do
  [ -x "$RUNNER_BIN_DIR/$runner" ] || {
    printf 'Expected built runner at %s\n' "$RUNNER_BIN_DIR/$runner" >&2
    exit 1
  }
  ditto "$RUNNER_BIN_DIR/$runner" "$STAGE_ROOT/bin/$runner"
  /usr/bin/codesign --force --sign - "$STAGE_ROOT/bin/$runner"
done

"$REPO_ROOT/scripts/stage_release_files.sh" "$STAGE_ROOT"

REQUIRED_PAYLOAD_PATHS=(
  "SWinyDLSafariApp.app"
  "SWinyDLSafariApp.app/Contents/PlugIns/SWinyDLSafariExtension.appex/Contents/Resources/manifest.json"
  "install.sh"
  "LICENSE"
  "LICENSES/MIT.txt"
  "LICENSES/PolyForm-Noncommercial-1.0.0.md"
  "THIRD_PARTY_NOTICES.md"
  "pyproject.toml"
  "uv.lock"
  "README.md"
  "USER-GUIDE.md"
  "WebExtension/manifest.json"
  "SWinyDL-WebExtension.zip"
  "bin/parakeet-coreml-runner"
  "bin/speaker-diarizer-coreml-runner"
  "swinydl"
  "swinydl/main.py"
  "swinydl/version.py"
  "vendor"
)
for required_path in "${REQUIRED_PAYLOAD_PATHS[@]}"; do
  if [ ! -e "$STAGE_ROOT/$required_path" ]; then
    printf 'Release package is missing required payload: %s\n' "$required_path" >&2
    exit 1
  fi
done
[ -x "$STAGE_ROOT/install.sh" ] || {
  printf 'Release install.sh is not executable.\n' >&2
  exit 1
}
[ -x "$STAGE_ROOT/bin/parakeet-coreml-runner" ] || {
  printf 'Release parakeet runner is not executable.\n' >&2
  exit 1
}
[ -x "$STAGE_ROOT/bin/speaker-diarizer-coreml-runner" ] || {
  printf 'Release speaker diarizer runner is not executable.\n' >&2
  exit 1
}

UNEXPECTED_ZIP="$(find "$STAGE_ROOT" -type f -name '*.zip' ! -name 'SWinyDL-WebExtension.zip' -print -quit)"
if [ -n "$UNEXPECTED_ZIP" ]; then
  printf 'Unexpected nested zip in release package: %s\n' "$UNEXPECTED_ZIP" >&2
  exit 1
fi

hdiutil create \
  -volname "SWinyDL $VERSION" \
  -srcfolder "$STAGE_PARENT" \
  -ov \
  -format UDZO \
  "$DMG_PATH"

# The app's updater checks the download against this file (see ReleaseChecksum).
(cd "$(dirname "$DMG_PATH")" && shasum -a 256 "$(basename "$DMG_PATH")" > "$(basename "$DMG_PATH").sha256")

LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
if [ -x "$LSREGISTER" ]; then
  while IFS= read -r app_path; do
    "$LSREGISTER" -u "$app_path" 2>/dev/null || true
  done < <(find "$STAGE_PARENT" "$BUILD_ROOT" -path '*/SWinyDLSafariApp.app' -type d -prune 2>/dev/null)
fi

printf '%s\n' "$DMG_PATH"
