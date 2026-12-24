from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from swinydl.models import TranscriptSegment, TranscriptWord, TranscribeOptions
from swinydl.workflow import transcribe_file


class LocalMediaEndToEndTests(unittest.TestCase):
    def test_transcript_json_records_the_model_revisions_used(self):
        import os

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            asr_dir, diarizer_dir = temp_path / "asr-models", temp_path / "diarizer-models"
            for directory, revision in ((asr_dir, "a" * 40), (diarizer_dir, "b" * 40)):
                directory.mkdir()
                (directory / "swinydl-revision.txt").write_text(revision + "\n", encoding="utf-8")
            source = temp_path / "lecture.wav"
            source.write_bytes(b"audio")
            segment = TranscriptSegment(start=0.0, end=1.0, text="Hello")
            environment = {"ECHO360_PARAKEET_COREML_DIR": str(asr_dir), "ECHO360_DIARIZER_COREML_DIR": str(diarizer_dir)}
            with patch.dict(os.environ, environment), patch("swinydl.workflow.normalize_media_to_wav"), patch(
                "swinydl.workflow.transcribe_audio",
                return_value=([segment], [], "en", True, "parakeet", "parakeet-tdt-0.6b-v3-coreml"),
            ):
                result = transcribe_file(source, TranscribeOptions(output_root=temp_path / "out"))

            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["model_revisions"], {"parakeet": "a" * 40, "diarizer": "b" * 40})

    def test_a_caption_file_records_no_model_revision(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "lecture.srt"
            source.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
            result = transcribe_file(source, TranscribeOptions(output_root=Path(temp_dir) / "out"))
            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertIsNone(payload["model_revisions"])

    def test_transcribe_local_srt_writes_expected_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source = temp_path / "lecture.srt"
            source.write_text(
                "\n".join(
                    [
                        "1",
                        "00:00:00,000 --> 00:00:01,200",
                        "Welcome everyone.",
                        "",
                        "2",
                        "00:00:01,500 --> 00:00:03,000",
                        "Let's begin.",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            result = transcribe_file(source, TranscribeOptions(output_root=temp_path / "out"))

            self.assertEqual(result.status, "success")
            self.assertEqual(result.transcript_source, "native")
            self.assertFalse(result.diarized)
            self.assertTrue(result.artifacts.txt_path.exists())
            self.assertTrue(result.artifacts.srt_path.exists())
            self.assertTrue(result.artifacts.json_path.exists())

            txt_output = result.artifacts.txt_path.read_text(encoding="utf-8")
            self.assertEqual(txt_output.strip(), "Welcome everyone.\nLet's begin.")

            srt_output = result.artifacts.srt_path.read_text(encoding="utf-8")
            self.assertIn("Welcome everyone.", srt_output)
            self.assertIn("Let's begin.", srt_output)

            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "success")
            self.assertEqual(payload["transcript_source"], "native")
            self.assertIn("artifacts", payload)
            self.assertIn("segments", payload)
            self.assertIn("lesson", payload)
            self.assertEqual(len(payload["segments"]), 2)

    def test_transcribe_local_srt_keeps_commas_and_splits_cues_without_blank_lines(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source = temp_path / "lecture.srt"
            # Numbered cues with no blank line between them, and commas in the spoken text.
            source.write_text(
                "\n".join(
                    [
                        "1",
                        "00:00:01,000 --> 00:00:03,000",
                        "Well, however, this is one sentence.",
                        "2",
                        "00:00:04,000 --> 00:00:06,500",
                        "Second cue, with a comma.",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            result = transcribe_file(source, TranscribeOptions(output_root=temp_path / "out"))

            self.assertEqual(result.status, "success")
            txt_output = result.artifacts.txt_path.read_text(encoding="utf-8")
            self.assertEqual(txt_output.strip(), "Well, however, this is one sentence.\nSecond cue, with a comma.")
            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [(s["start"], s["end"]) for s in payload["segments"]],
                [(1.0, 3.0), (4.0, 6.5)],
            )

    def test_transcribe_local_vtt_accepts_minute_timestamps_and_adjacent_cues(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source = temp_path / "lecture.vtt"
            # WebVTT may omit the hours field, and these cues have no blank line between them.
            source.write_text(
                "\n".join(
                    [
                        "WEBVTT",
                        "",
                        "00:01.000 --> 00:02.000",
                        "First cue.",
                        "00:03.000 --> 00:04.500",
                        "Second cue.",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            result = transcribe_file(source, TranscribeOptions(output_root=temp_path / "out"))

            self.assertEqual(result.status, "success")
            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [(s["text"], s["start"], s["end"]) for s in payload["segments"]],
                [("First cue.", 1.0, 2.0), ("Second cue.", 3.0, 4.5)],
            )

    def test_transcribe_local_vtt_drops_header_notes_cue_ids_and_markup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source = temp_path / "lecture.vtt"
            source.write_text(
                "\ufeff" + "\n".join(
                    [
                        "WEBVTT",
                        "Kind: captions",
                        "Language: en",
                        "",
                        "NOTE This file was generated by Echo360",
                        "",
                        "intro",
                        "00:00:01.000 --> 00:00:02.000 align:start",
                        "<v Lecturer>Hello class.</v>",
                        "",
                        "cue-2",
                        "00:00:02.500 --> 00:00:04.000",
                        "<c.yellow>Today</c> we cover <00:00:03.000>limits.",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            result = transcribe_file(source, TranscribeOptions(output_root=temp_path / "out"))

            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [s["text"] for s in payload["segments"]],
                ["Hello class.", "Today we cover limits."],
            )

    def test_transcribe_local_captions_keep_literal_text_and_skip_empty_cues(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            srt = temp_path / "maths.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:02,000\n<i>if a < b and c > d then</i>\n\n"
                "2\n00:00:03,000 --> 00:00:04,000\nTom &amp; Jerry\n",
                encoding="utf-8",
            )
            vtt = temp_path / "empty.vtt"
            vtt.write_text(
                "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n\nc2\n00:00:03.000 --> 00:00:04.000\nHello\n",
                encoding="utf-8",
            )

            srt_result = transcribe_file(srt, TranscribeOptions(output_root=temp_path / "out"))
            vtt_result = transcribe_file(vtt, TranscribeOptions(output_root=temp_path / "out"))

            srt_payload = json.loads(srt_result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual([s["text"] for s in srt_payload["segments"]], ["if a < b and c > d then", "Tom & Jerry"])
            vtt_payload = json.loads(vtt_result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual([(s["text"], s["start"]) for s in vtt_payload["segments"]], [("Hello", 3.0)])

    def test_transcribe_local_audio_writes_speaker_aware_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source = temp_path / "lecture.wav"
            source.write_bytes(b"placeholder-audio")

            def fake_normalize(_source: Path, destination: Path) -> Path:
                destination.write_bytes(b"normalized-audio")
                return destination

            with patch("swinydl.workflow.normalize_media_to_wav", side_effect=fake_normalize), patch(
                "swinydl.workflow.transcribe_audio",
                return_value=(
                    [
                        TranscriptSegment(start=0.0, end=2.0, text="Welcome back to class.", speaker="LECTURER"),
                        TranscriptSegment(start=2.0, end=3.2, text="Could you repeat that?", speaker="AUDIENCE"),
                    ],
                    [
                        TranscriptWord(start=0.0, end=0.8, word="Welcome", speaker="LECTURER"),
                        TranscriptWord(start=0.8, end=1.2, word="back", speaker="LECTURER"),
                        TranscriptWord(start=1.2, end=2.0, word="to class.", speaker="LECTURER"),
                        TranscriptWord(start=2.0, end=2.6, word="Could", speaker="AUDIENCE"),
                        TranscriptWord(start=2.6, end=3.2, word="you repeat that?", speaker="AUDIENCE"),
                    ],
                    "en",
                    True,
                    "parakeet",
                    "parakeet-tdt-0.6b-v3-coreml",
                ),
            ):
                result = transcribe_file(
                    source,
                    TranscribeOptions(output_root=temp_path / "out", keep_audio=True),
                )

            self.assertEqual(result.status, "success")
            self.assertEqual(result.transcript_source, "asr")
            self.assertEqual(result.asr_backend, "parakeet")
            self.assertTrue(result.diarized)
            self.assertIsNotNone(result.artifacts.audio_path)
            self.assertTrue(result.artifacts.audio_path.exists())
            self.assertTrue(result.artifacts.txt_path.exists())
            self.assertTrue(result.artifacts.srt_path.exists())
            self.assertTrue(result.artifacts.json_path.exists())

            txt_output = result.artifacts.txt_path.read_text(encoding="utf-8")
            self.assertIn("Welcome back to class.", txt_output)
            self.assertIn("Could you repeat that?", txt_output)

            srt_output = result.artifacts.srt_path.read_text(encoding="utf-8")
            self.assertIn("[LECTURER] Welcome back to class.", srt_output)
            self.assertIn("[AUDIENCE] Could you repeat that?", srt_output)

            payload = json.loads(result.artifacts.json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "success")
            self.assertTrue(payload["diarized"])
            self.assertEqual(payload["asr_backend"], "parakeet")
            self.assertEqual(payload["model_name"], "parakeet-tdt-0.6b-v3-coreml")
            self.assertEqual(payload["segments"][0]["speaker"], "LECTURER")
            self.assertEqual(payload["segments"][1]["speaker"], "AUDIENCE")
