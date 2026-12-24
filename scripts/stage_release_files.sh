#!/bin/bash
# Copy the files that go into the release folder (everything except the built app and the
# compiled runners) into STAGE_ROOT. Used by package_release.sh and by the staging test.
#
#   scripts/stage_release_files.sh STAGE_ROOT
#
# vendor/ is created empty: the speech models are third-party files that each user downloads
# with `swinydl bootstrap-models`, so a model folder on the build machine never ships.

set -euo pipefail

STAGE_ROOT="${1:?usage: stage_release_files.sh STAGE_ROOT}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

mkdir -p "$STAGE_ROOT"

for path in \
  install.sh \
  pyproject.toml \
  uv.lock \
  LICENSE \
  THIRD_PARTY_NOTICES.md
do
  [ -e "$path" ] || {
    printf 'Missing required release file: %s\n' "$path" >&2
    exit 1
  }
  ditto "$path" "$STAGE_ROOT/$path"
done
chmod +x "$STAGE_ROOT/install.sh"

# LICENSE and THIRD_PARTY_NOTICES.md point at these texts, so they travel with them.
[ -d LICENSES ] || {
  printf 'Missing required release directory: LICENSES\n' >&2
  exit 1
}
ditto LICENSES "$STAGE_ROOT/LICENSES"

ditto docs/release-install.md "$STAGE_ROOT/README.md"
ditto docs/user-guide.md "$STAGE_ROOT/USER-GUIDE.md"
ditto safari/SWinyDLSafariExtension/Resources/WebExtension "$STAGE_ROOT/WebExtension"
(
  cd "$STAGE_ROOT"
  /usr/bin/zip -qry SWinyDL-WebExtension.zip WebExtension
)

for dir in swinydl; do
  [ -d "$dir" ] || {
    printf 'Missing required runtime directory: %s\n' "$dir" >&2
    exit 1
  }
  rsync -a \
    --exclude '.cache/' \
    --exclude '__pycache__/' \
    "$dir" "$STAGE_ROOT/"
done
mkdir -p "$STAGE_ROOT/vendor"

/usr/bin/xattr -cr "$STAGE_ROOT" 2>/dev/null || true
