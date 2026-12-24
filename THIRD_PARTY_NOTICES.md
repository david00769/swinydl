# Third-Party Notices

This repository's [LICENSE](LICENSE) (MIT up to the boundary commit it names, PolyForm Noncommercial 1.0.0 for david00769's later work) applies to the source code in this repository unless a file states otherwise.

Separately staged model artifacts under `vendor/` are third-party assets and are not covered by the repository's licenses. Those assets are downloaded locally with `swinydl bootstrap-models` and remain subject to their upstream licenses and terms.

## Codebase Lineage

- Original Echo360 downloader project lineage:
  - repository history derived from the earlier `swinydl` project by Tin Lai (`@soraxas`)
  - the original MIT notice is preserved in [LICENSES/MIT.txt](LICENSES/MIT.txt)

## Runtime Dependencies

The project depends on third-party libraries installed through Python packaging, including:

- `requests`
- `truststore`
- `yt-dlp`
- `huggingface-hub`

Those libraries are distributed under their own licenses through the Python ecosystem. See the package metadata in [pyproject.toml](pyproject.toml) and the resolved versions in [uv.lock](uv.lock).

## Compiled Into The Runner Programs

The two speech runners shipped in `bin/` (`parakeet-coreml-runner` and `speaker-diarizer-coreml-runner`) are built from `swift/ParakeetCoreMLRunner` and link the FluidAudio Swift library.

- [FluidAudio](https://github.com/FluidInference/FluidAudio) by FluidInference, under the Apache License 2.0. The licence text is in [LICENSES/FluidAudio-Apache-2.0.txt](LICENSES/FluidAudio-Apache-2.0.txt). It is the version named in `swift/ParakeetCoreMLRunner/Package.resolved`.

## Staged CoreML Model Bundles

### ASR Bundle

- Preferred staged CoreML source:
  - [FluidInference/parakeet-tdt-0.6b-v3-coreml](https://huggingface.co/FluidInference/parakeet-tdt-0.6b-v3-coreml)
- Canonical upstream base model:
  - [nvidia/parakeet-tdt-0.6b-v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
- Intended local staging path:
  - `vendor/parakeet-tdt-0.6b-v3-coreml`

License note:
- Check the current Hugging Face model card before redistributing or repackaging the model bundle.

### Speaker Diarization Bundle

- Preferred staged CoreML source:
  - [FluidInference/speaker-diarization-coreml](https://huggingface.co/FluidInference/speaker-diarization-coreml)
- Canonical upstream pipeline:
  - [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)
- Related upstream components:
  - [pyannote/segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0)
  - [pyannote/wespeaker-voxceleb-resnet34-LM](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM)
- Intended local staging path:
  - `vendor/speaker-diarization-coreml`

License note:
- The current upstream diarization pipeline is published under `CC-BY-4.0` on its model card. Attribution and any other applicable upstream terms should be preserved when the bundle is used or redistributed.

## Distribution Guidance

- Do not assume the repository MIT license applies to downloaded model bundles.
- Each bundle is pinned to a Hugging Face revision, recorded in `swinydl-revision.txt` beside the model files; the files each bundle needs are listed in `swinydl/model_files.json`. The CI workflow's actions and the Xcode version are pinned too.
- The release DMG ships an empty `vendor/` folder: the packaging step never copies model directories into it.
- Do not commit or redistribute staged `vendor/` model directories unless you have verified the upstream license terms and any attribution requirements.
- When in doubt, treat the public upstream model cards as the authoritative source for current model-license information.
