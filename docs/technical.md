# SWinyDL Technical Overview

SWinyDL downloads and transcribes Echo360 lecture recordings on Apple Silicon Macs. This page covers how it works, the command line, the speech models, building from source and releases.

For installing and using the app, see the [README](https://github.com/david00769/swinydl#readme) and the [user guide](user-guide.md).

## Parts

- **Safari extension** (`safari/SWinyDLSafariExtension/`). Runs on Canvas (`*.instructure.com`) and Echo360 pages (`echo360.net.au`, `*.echo360.net.au`, `*.echo360.org`, `*.echo360.net`, `*.streaming.sydney.edu.au`). It finds the lessons on the page and lets you pick them.
- **Mac app** (`safari/SWinyDLSafariApp/`). `SWinyDLSafariApp.app` contains the extension. It keeps the job queue, the output folder setting and the readiness checks, and it starts the Python backend for each job.
- **Python backend** (`swinydl/`). The `swinydl` command line tool. It finds lessons, downloads media with yt-dlp, and writes the transcripts.
- **CoreML runners** (`swift/ParakeetCoreMLRunner/`). Two Swift programs, `parakeet-coreml-runner` and `speaker-diarizer-coreml-runner`. The release DMG ships them prebuilt in `bin/`. A source checkout builds them with `swift build` when they are first needed.

## How a Safari Job Runs

1. You pick lessons in the extension popup.
2. The extension exports only the cookies Safari would send to the course page and the source page (`browser.cookies.getAll({url})` for each URL).
3. It writes a job manifest with those cookies into the app-group container and opens the app.
   The file is owner-only. The app replaces the cookies with an empty list when the job succeeds and 24 hours after it fails (`Shared/Sources/JobCleanup.swift`), also for a job that never started, 24 hours after it was created, and for an unreadable status file by its age. It marks a job left `running` or `launching` as failed only when its backend is gone: the app locks the job's log file, the backend inherits the lock, and a job whose lock can be taken has no backend (`Shared/Sources/JobLogs.swift`).
4. The app runs `swinydl process-manifest` on the manifest. Jobs wait until an output folder is chosen.
5. The backend writes progress to a status file next to the manifest. The app shows it. If the job stops for any reason, the status becomes `failed` and holds the error message; the backend then exits non-zero.

Job manifests, logs, temporary files and debug exports live in the app-group container, in the `Jobs`, `Logs`, `Temp` and `DebugExports` folders. Transcripts go only to the output folder chosen in the app.

### Login data in job files

The cookies in a job manifest are cleared by the app, so they are cleared only while the app is open: nothing is cleared while it stays closed. The rules, applied at every refresh (every two seconds, and when the app starts):

- a job that succeeded: at once;
- a job that failed: 24 hours after it failed, so `Retry` works for a day;
- a job that never started (no output folder, Python missing, or a status of `queued` or `retry_requested`): 24 hours after it was created or queued;
- a job whose status file cannot be read: 24 hours after the status file was last written;
- a job that is running is never touched.

Job and status files are made owner-only at the first sweep, and temporary files an interrupted write left behind (`.<name>.<id>.tmp`) are removed after an hour. Python's temporary cookie file for yt-dlp is created owner-only and deleted after the download. After a clear, `Retry` and `Start` say to queue the lessons again from Safari.

### Backends that outlive the app

The Python backend is a child process that keeps running if the app quits. The app opens each job's log file, takes an exclusive `flock` on it and gives it to the backend as stdout and stderr. The backend (and any helper it starts) inherits the lock, so the lock lasts exactly as long as the backend, also after an app crash. At every refresh, a `launching` or `running` job whose log lock can be taken has no backend and is marked failed; one whose lock is held is left alone, its progress is shown from its status file, and its cookies are cleared by the rules above when it finishes. `Start` and `Retry` do not start a second backend while the lock is held. A job that was already running when the app was updated to this version has no locked log, so it may be shown as failed once. A job whose cookies have been cleared is never launched: every launch checks for them, and the job is marked failed with a message to queue the lessons again from Safari.

### Logs

Both output streams of the backend, tracebacks included, go to `Logs/<job-id>.log` (owner-only; a retry appends). Logs not written for 30 days are deleted at each app start. `Remove` on a finished job deletes its job file, status file and log; a job that cannot be removed keeps its log. The job file is passed to Python by path, never its contents, and no cookie value is written to a log.

## Transcription Pipeline

1. The lesson's media is downloaded and converted to mono 16 kHz WAV with `ffmpeg`.
2. `parakeet-coreml-runner` transcribes it with the Parakeet CoreML model and returns token timings as JSON.
3. `speaker-diarizer-coreml-runner` separates speakers, unless diarization is off.
4. Python rebuilds words and segments and writes `.txt`, `.srt` and `.json`. The `.txt` file is the main transcript.

Speaker separation is on by default. With `--diarization off`, `process` uses a lesson's existing Echo360 captions when it has them (`--transcript-source auto`), and falls back to speech recognition when it does not. The caption parser reads SRT and WebVTT. It accepts WebVTT timestamps with or without hours and cues that are not separated by blank lines.

## Command Line

Run commands with `uv run` from the copied `SWinyDL` folder or a source checkout, after `./install.sh`. `uv run swinydl <command> --help` shows every option.

| Command | What it does |
| --- | --- |
| `inspect COURSE_URL` | Lists a course's lessons and assets. `--json` prints JSON. |
| `process COURSE_URL` | Downloads and transcribes lessons. |
| `download COURSE_URL` | Downloads media only. `--media audio` (default), `video` or `both`. Exits 1 if any lesson failed. |
| `process-manifest PATH` | Runs a job manifest written by the Safari extension. The manifest carries its own cookies. |
| `transcribe PATH` | Transcribes a local media file. A `.srt` or `.vtt` file is converted without speech recognition. |
| `bootstrap-models` | Downloads the CoreML models. `--target all` (default), `parakeet` or `diarizer`. `--force` downloads again. |
| `doctor` | Checks the runtime and downloads nothing. `--json` prints JSON. Exits 1 if a check failed. |

### Exit codes

- `0`: every unit of work succeeded (a skipped lesson is not a failure). For `doctor`: no check failed.
- `1`: at least one lesson or file failed (`process`, `process-manifest`, `download`, `transcribe`), a `doctor` check failed, or no command was given.
- `2`: an expected error stopped the command (a bad option value, no cookies for the host, a missing output folder); the message is printed as `Error: ...`.

`bootstrap-models` and `inspect` return 0 unless an error stops them.

### Cookies

`inspect`, `process` and `download` need exactly one cookie source:

- `--cookies-from-browser {safari,chrome,chromium,firefox,edge,brave}` reads that browser's cookie store through yt-dlp. Log in to the course in that browser first. Reading Safari's cookies needs Full Disk Access for your terminal app. Chrome asks for Keychain access.
- `--cookies FILE` reads a Netscape-format `cookies.txt` file.

Only cookies for the course URL's host and its parent domains are used. If none match, the command stops and says so.

`process-manifest` and `transcribe` take no cookie options.

### Lesson selection

`inspect`, `process` and `download` accept:

- `--lesson-id ID` (repeatable)
- `--title-match TEXT`
- `--after-date DATE` and `--before-date DATE`
- `--latest N`
- `--limit N`

### Output and processing options

- `--output`, `-o` sets the output folder. The default is `swinydl-output/` in the current folder.
- `--asr-backend auto` resolves to the local Parakeet CoreML runner. `parakeet` is the only other choice.
- `--diarization {auto,on,off}` controls speaker separation. The default is `on`.
- `--transcript-source {auto,native,asr}` (`process` only) chooses between existing captions and speech recognition when diarization is off.
- `--keep-audio` (`process`, `transcribe`) keeps the converted `.wav` file in the output folder.
- `--force` (`process`, `transcribe`) transcribes again even when the output's `.json` already holds a successful transcript. Without it that lesson or file is skipped. A failed run never replaces a successful `.json`: the failure is written to `<name>.failed.json` beside it.
- `download` takes `--media` and the course filters only. It does not take `--force`, `--keep-audio` or `--keep-video`, which it never read.
- `transcribe` names its output after the file's name. If a different file already owns that name, the new output gets a short hash of the file's path added (`undated__lecture__lecture__1a2b3c4d.json`); earlier outputs are never renamed.

### Output files

`process` writes, per lesson, into a folder named after the course inside the output folder:

- `<date>__<lesson-id>__<title>.txt`, `.srt` and `.json`. The `.txt` file is the main transcript; the `.json` records the status, the model revisions used and the timed segments. A lesson without a date uses `undated`.
- `<name>.failed.json` instead of the `.json` when a run failed and a successful `.json` already exists. A failed run never replaces a successful transcript.
- `<name>.wav` with `--keep-audio`.
- With `Download + Transcribe` and `Delete downloaded media after transcription` off (the Mac app), the media is kept beside the transcript as `<name>__audio.<ext>` and `<name>__video.<ext>`. A finished file already there is listed, not fetched again; a missing part is fetched; `--force` fetches both again. Unfinished yt-dlp files are ignored. A media download that fails is a warning on a lesson that still has its transcript.
- `_runs/<run-id>.json`, a summary of each run.

Examples:

```bash
uv run swinydl inspect COURSE_URL --cookies-from-browser safari --json
uv run swinydl process COURSE_URL --cookies-from-browser safari --latest 3
uv run swinydl download COURSE_URL --cookies cookies.txt --media both
uv run swinydl transcribe ~/Downloads/lecture.mp4 --output ~/Documents/transcripts
```

When run from the command line, temporary files go to `temp/` in the current folder. `SWINYDL_TEMP_ROOT` overrides this.

### Doctor

`swinydl doctor` checks Python (3.11 or newer), macOS on Apple Silicon, `ffmpeg`, the macOS trust store for HTTPS, yt-dlp, and both CoreML models. It also checks the Xcode tools, Swift, `xcodegen` and the Safari project. Those developer checks pass automatically in a DMG folder, where the prebuilt app and runners are present. A missing model is reported, not downloaded: run `swinydl bootstrap-models`. The command exits 1 when any check fails and 0 otherwise (warnings do not fail it).

## Speech Models

`swinydl bootstrap-models` downloads the models from Hugging Face into the `vendor/` folder of the SWinyDL folder or source checkout:

- `vendor/parakeet-tdt-0.6b-v3-coreml`
- `vendor/speaker-diarization-coreml`

The backend reads the models from `vendor/` next to the `swinydl` package. Run the command from the SWinyDL folder or checkout. `./install.sh` runs it for you. Existing models are skipped unless you pass `--force`, or unless their recorded revision differs from the pinned one (then they are downloaded again). Files with no recorded revision are kept and reported as unknown; `--force` downloads the pinned revision and records it.

To use models stored elsewhere, set `ECHO360_PARAKEET_COREML_DIR` and `ECHO360_DIARIZER_COREML_DIR`.

The model files each bundle needs are listed once, in `swinydl/model_files.json`. The backend checks them before a run, `bootstrap-models` downloads only them, and the app's readiness panel reads the same list (the file is bundled into the app). A bundle counts as ready only when every listed file exists.

### Model sources

- ASR CoreML download: [FluidInference/parakeet-tdt-0.6b-v3-coreml](https://huggingface.co/FluidInference/parakeet-tdt-0.6b-v3-coreml), pinned to commit `7dd20fe6b1797d35f5e3307e8b1732d9a178edfe`
- ASR base model: [nvidia/parakeet-tdt-0.6b-v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
- Diarizer CoreML download: [FluidInference/speaker-diarization-coreml](https://huggingface.co/FluidInference/speaker-diarization-coreml), pinned to commit `df2625ac79a7ac6b65ad868fee6d80f320da4232`
- `bootstrap-models` downloads exactly those commits (set in `swinydl/bootstrap.py`), writes the commit to `swinydl-revision.txt` beside the model files, and each speech-recognition transcript JSON records them under `model_revisions`. Change a pin only after checking the new files.
- Diarizer base pipeline: [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)

The diarizer corresponds to:

- segmentation from [pyannote/segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0)
- speaker embeddings from [pyannote/wespeaker-voxceleb-resnet34-LM](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM)
- VBx-style clustering parameters from the `community-1` pipeline

When updating models, use the CoreML repositories for the files and the base model cards to check architecture or license changes. See [THIRD_PARTY_NOTICES.md](https://github.com/david00769/swinydl/blob/master/THIRD_PARTY_NOTICES.md) for licenses.

## Building From Source

The DMG is the normal install. Build from source only to change or inspect the app, backend or packaging.

You need:

- an Apple Silicon Mac with Safari
- Apple's command line tools (`xcode-select --install`), with Xcode first-launch setup complete
- Homebrew, `uv`, `ffmpeg` and `xcodegen`. `./install.sh --build-from-source` offers to install any that are missing.

```bash
git clone https://github.com/david00769/swinydl.git
cd swinydl
./scripts/build_app.sh
./install.sh
```

Or in one step:

```bash
./install.sh --build-from-source
```

`scripts/build_app.sh` regenerates `safari/SWinyDLSafari.xcodeproj` from `safari/project.yml` with `xcodegen`, builds `SWinyDLSafariApp.app` with `xcodebuild`, copies the WebExtension files into the extension, ad-hoc signs the app and verifies it, and places it at `SWinyDLSafariApp.app` in the repository root. Run `./scripts/build_app.sh --help` for its options.

`./install.sh` without `--build-from-source` does not compile anything. It needs a prebuilt `SWinyDLSafariApp.app` in the folder.

To check that macOS has registered the extension:

```bash
pluginkit -mAvvv -p com.apple.Safari.web-extension | grep com.davidsiroky.swinydl
```

Run the tests with:

```bash
uv run pytest
(cd safari && npm test)          # web extension tests, no dependencies (they name their files, so any Node version runs them)
swift test --package-path safari   # Shared logic: status, job cleanup, logs, model list, checksum
```

Dependency ranges are in `pyproject.toml`. The tested resolution is in `uv.lock`.

## Releases

GitHub Releases are the update source. The app's update check reads the latest release from GitHub.

Pushing a tag that starts with `v` runs `.github/workflows/release-dmg.yaml`. It installs `xcodegen`, runs `scripts/package_release.sh`, and attaches the unsigned `SWinyDL-vX.Y.Z.dmg` and its `SWinyDL-vX.Y.Z.dmg.sha256` to the GitHub release. The app's update check downloads the checksum with the DMG and keeps the DMG only if the SHA-256 matches. A checksum that cannot be downloaded stops the update with a "try again" message; a release without one is refused. The checksum comes from the same release as the DMG, so it catches a damaged or incomplete download, not a replaced release: someone who can change the release can change both files. The DMG is unsigned. The workflow's actions are pinned by commit. The workflow can also be run by hand with a version. Every run also uploads the DMG as a workflow artifact.

`scripts/package_release.sh` builds a Release app and the two CoreML runners, then stages a runtime-only folder with `scripts/stage_release_files.sh`, which the packaging test also runs without a build. The DMG contains:

- `SWinyDLSafariApp.app`
- `install.sh`, `pyproject.toml` and `uv.lock`
- the `swinydl` Python package
- `bin/parakeet-coreml-runner` and `bin/speaker-diarizer-coreml-runner`
- `vendor/`, empty: setup downloads the models into it
- `WebExtension/` and `SWinyDL-WebExtension.zip`, for Safari's temporary-extension fallback
- `README.md` (from [release-install.md](release-install.md)) and `USER-GUIDE.md` (from [user-guide.md](user-guide.md))
- `LICENSE`, the licence texts in `LICENSES/` (including FluidAudio's) and `THIRD_PARTY_NOTICES.md`

It does not contain the Xcode project, Swift sources, build scripts or tests.

The app is unsigned. Signing and notarization would remove the need for the Control-click open, the `Allow unsigned extensions` setting and the Terminal repair steps.
