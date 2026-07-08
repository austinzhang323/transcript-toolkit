"""Audio transcription via faster-whisper with subtitle formatting."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from toolkit.progress import ProgressCallback, ProgressEvent
from toolkit.subtitle_format import SubtitleFormat, SubtitleFormatter, Word
from toolkit.srt_utils import Cue

AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
    ".opus",
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
}


def require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg is not installed or not on PATH. "
            "Install it with: brew install ffmpeg"
        )
    return ffmpeg


def require_faster_whisper():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. "
            "Install transcription dependencies with: pip install -r requirements.txt"
        ) from exc
    return WhisperModel


def is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTENSIONS


def decode_audio_to_wav(audio_path: Path, on_progress: ProgressCallback | None = None) -> Path:
    ffmpeg = require_ffmpeg()
    if on_progress:
        on_progress(ProgressEvent(level="info", message=f"Decoding {audio_path.name} with ffmpeg..."))
    temp_dir = Path(tempfile.mkdtemp(prefix="transcript-toolkit-"))
    wav_path = temp_dir / f"{audio_path.stem}.wav"
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(audio_path),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        shutil.rmtree(temp_dir, ignore_errors=True)
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"ffmpeg failed to decode audio: {detail[-500:]}")
    return wav_path


def transcribe_audio(
    audio_path: Path,
    *,
    model: str = "base",
    language: str | None = None,
    subtitle_format: SubtitleFormat | None = None,
    compute_type: str = "int8",
    on_progress: ProgressCallback | None = None,
) -> list[Cue]:
    if not audio_path.is_file():
        raise FileNotFoundError(f"audio file not found: {audio_path}")

    fmt = subtitle_format or SubtitleFormat()
    formatter = SubtitleFormatter(fmt)

    wav_path: Path | None = None
    cleanup_dir: Path | None = None
    try:
        if audio_path.suffix.lower() == ".wav":
            input_path = audio_path
        else:
            wav_path = decode_audio_to_wav(audio_path, on_progress)
            cleanup_dir = wav_path.parent
            input_path = wav_path

        WhisperModel = require_faster_whisper()
        if on_progress:
            on_progress(ProgressEvent(level="info", message=f"Loading Whisper model '{model}'..."))

        whisper = WhisperModel(model, device="auto", compute_type=compute_type)
        if on_progress:
            on_progress(ProgressEvent(level="info", message=f"Transcribing {audio_path.name}..."))

        segments, info = whisper.transcribe(
            str(input_path),
            language=language,
            word_timestamps=True,
            vad_filter=True,
        )

        all_words: list[Word] = []
        segment_fallback: list[tuple[str, float, float]] = []
        segment_count = 0

        for segment in segments:
            segment_count += 1
            if on_progress and segment_count % 10 == 0:
                on_progress(
                    ProgressEvent(
                        level="info",
                        message=f"Processing segment {segment_count}...",
                        current=segment_count,
                    )
                )

            if segment.words:
                for word in segment.words:
                    text = (word.word or "").strip()
                    if not text:
                        continue
                    all_words.append(
                        Word(text=text, start_sec=word.start, end_sec=word.end)
                    )
            elif segment.text and segment.text.strip():
                segment_fallback.append((segment.text.strip(), segment.start, segment.end))

        if all_words:
            cues = formatter.format_words(all_words)
        elif segment_fallback:
            cues = formatter.format_segments(segment_fallback)
        else:
            cues = []

        if on_progress:
            detected = getattr(info, "language", None) or language or "unknown"
            on_progress(
                ProgressEvent(
                    level="ok",
                    message=(
                        f"Transcription complete: {len(cues)} cues, language={detected}"
                    ),
                )
            )

        return cues
    finally:
        if cleanup_dir is not None:
            shutil.rmtree(cleanup_dir, ignore_errors=True)
