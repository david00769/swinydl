# SWinyDL: agent rules

SWinyDL downloads and transcribes Echo360 lecture recordings on Apple Silicon Macs.

## Working on this repository

- The maintainer commits directly to `master`, this repository's default branch; outside
  contributions come as pull requests.
- Keep the repository publishable: no secrets, cookies, lecture content, personal data, or
  paths from anyone's machine.
- If this checkout sits inside a private workspace, that workspace's own agent rules apply
  as well: look for an `AGENTS.md` in the directories above this repository.

## Model Weights

- SWinyDL's own CoreML models are not in a Hugging Face cache. `swinydl bootstrap-models` downloads them with `huggingface_hub.snapshot_download(local_dir=...)` into `vendor/parakeet-tdt-0.6b-v3-coreml` and `vendor/speaker-diarization-coreml` in the SWinyDL folder or checkout; run it from that folder. At runtime the backend reads them from `vendor/` next to the `swinydl` package. Both paths are gitignored. `swinydl/model_files.json` lists the files each one needs.
- To use models stored elsewhere, set `ECHO360_PARAKEET_COREML_DIR` and `ECHO360_DIARIZER_COREML_DIR`. Keep the `vendor/` default for the DMG and for users; the installer and doctor depend on it.
- Any other model weights used while working on this repository belong in the machine's shared Hugging Face cache (`HF_HOME`), not in new repo-local caches, unless isolated benchmarking is intentional. Do not set `TRANSFORMERS_CACHE`.

## Project Hints

- Python package: `swinydl`. CLI entry point: `swinydl` (`swinydl.main:main`), run as `uv run swinydl ...`. Subcommands: `inspect`, `process`, `download`, `process-manifest`, `transcribe`, `bootstrap-models`, `doctor`.
- `inspect`, `process` and `download` require one cookie source: `--cookies-from-browser {safari,chrome,chromium,firefox,edge,brave}` or `--cookies FILE`. Only unexpired cookies the course URL's host would receive (its own and parent domains) are kept (`swinydl/auth.py`). `process-manifest` gets its cookies from the job manifest the Safari extension writes. There is no Selenium or Chrome automation path.
- `./install.sh` is first-run setup and repair for a copied DMG folder. It needs a prebuilt `SWinyDLSafariApp.app` unless you pass `--build-from-source`. See `./install.sh --help`.
- `./scripts/build_app.sh` builds the Safari app and extension from source (needs `xcodegen` and Xcode command line tools).
- `./scripts/package_release.sh [vX.Y.Z]` builds the runtime-only DMG into `dist/`.
- Releases: push a `v*` tag. That runs `.github/workflows/release-dmg.yaml`, which runs `scripts/package_release.sh` and attaches the DMG to the GitHub release. The tag sets the DMG name and the app version. `swinydl/version.py` and `safari/SWinyDLSafariExtension/Resources/WebExtension/manifest.json` also hold the version; keep them in step with the tag.
- `docs/release-install.md` and `docs/user-guide.md` ship inside the DMG as `README.md` and `USER-GUIDE.md`, so links in them must be absolute URLs.
- Tests: `uv run pytest`; `(cd safari && npm test)` for the web extension scripts (no dependencies); `swift test --package-path safari` for the shared app logic. CI runs all three and an unsigned app build. Behaviour is tested with fixtures (`tests/fixtures/`, shared by Python, Swift and node), not by reading source text.
- The model files for each bundle are listed once in `swinydl/model_files.json`; do not repeat the list elsewhere.
- Safari app and extension sources live under `safari/`; the CoreML runner Swift package lives under `swift/ParakeetCoreMLRunner/`.
- Primary docs: `README.md` and `docs/`.
