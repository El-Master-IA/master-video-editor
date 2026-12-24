"""
Local Audio Processing Tools
=============================
Audio extraction, silence/speech detection, energy analysis, normalization,
fades, and multi-track mixing.  Uses pydub, Silero VAD, and ffmpeg.
"""

import json
import logging
import os
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pydub import AudioSegment
from pydub.silence import detect_silence as _pydub_detect_silence

from . import config

logger = logging.getLogger(__name__)


def _ensure_output_path(output_path: Optional[str], suffix: str) -> str:
    """Return *output_path* or generate a temp path with the given suffix."""
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        return output_path
    tmp_dir = config.get("temp_dir", tempfile.gettempdir())
    os.makedirs(tmp_dir, exist_ok=True)
    return os.path.join(tmp_dir, f"{uuid.uuid4().hex}{suffix}")


# ---------------------------------------------------------------------------
# 1. Extract Audio
# ---------------------------------------------------------------------------


def extract_audio(video_path: str, output_path: Optional[str] = None) -> str:
    """Extract audio from a video file using ffmpeg.

    Parameters
    ----------
    video_path : str
        Path to the input video file.
    output_path : str, optional
        Where to save the extracted audio (WAV).  A temp file is created
        when *None*.

    Returns
    -------
    str
        Path to the extracted audio file.

    Raises
    ------
    FileNotFoundError
        If *video_path* does not exist.
    RuntimeError
        If ffmpeg fails.
    """
    if not Path(video_path).is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    output_path = _ensure_output_path(output_path, ".wav")

    cmd = [
        config.FFMPEG, "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        output_path,
    ]

    logger.info("Extracting audio: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("ffmpeg stderr: %s", result.stderr)
        raise RuntimeError(f"ffmpeg failed (exit {result.returncode}): {result.stderr[:500]}")

    logger.info("Audio extracted to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 2. Silence Detection
# ---------------------------------------------------------------------------


def detect_silences(
    audio_path: str,
    min_silence_ms: int = 500,
    silence_thresh: int = -40,
) -> List[Tuple[int, int]]:
    """Detect silent segments in an audio file.

    Parameters
    ----------
    audio_path : str
        Path to the audio file.
    min_silence_ms : int
        Minimum silence duration in milliseconds to be detected (default 500).
    silence_thresh : int
        Silence threshold in dBFS (default -40).  Segments quieter than this
        are considered silence.

    Returns
    -------
    list[tuple[int, int]]
        List of ``(start_ms, end_ms)`` tuples marking silent segments.
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    logger.info(
        "Detecting silences in %s (min=%dms, thresh=%ddBFS)",
        audio_path, min_silence_ms, silence_thresh,
    )

    audio = AudioSegment.from_file(audio_path)
    silences = _pydub_detect_silence(
        audio,
        min_silence_len=min_silence_ms,
        silence_thresh=silence_thresh,
    )

    logger.info("Found %d silent segment(s) in %s", len(silences), audio_path)
    return silences


# ---------------------------------------------------------------------------
# 3. Voice Activity Detection (Silero VAD)
# ---------------------------------------------------------------------------


def detect_voice_segments(audio_path: str) -> List[Dict[str, float]]:
    """Detect speech segments using Silero VAD.

    Downloads and caches the Silero VAD model on first use.  The audio is
    resampled to 16 kHz mono internally.

    Parameters
    ----------
    audio_path : str
        Path to the audio file.

    Returns
    -------
    list[dict]
        Each dict has ``start`` and ``end`` keys (float, in seconds)
        indicating where speech occurs.
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    logger.info("Running Silero VAD on %s", audio_path)

    try:
        import torch  # noqa: F401 -- required by silero
    except ImportError:
        raise ImportError(
            "PyTorch is required for Silero VAD. Install with: pip install torch"
        )

    # Load the Silero VAD model. torch.hub.load exposes no timeout param for
    # the underlying download -- if the network to GitHub stalls, it hangs
    # forever. Bound it with a temporary global socket timeout so a network
    # issue raises instead of blocking the whole DAG indefinitely.
    _prev_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(30)
    try:
        model, utils = torch.hub.load(
            repo_or_dir="snakers4/silero-vad",
            model="silero_vad",
            trust_repo=True,
        )
    finally:
        socket.setdefaulttimeout(_prev_timeout)
    (get_speech_timestamps, _, read_audio, _, _) = utils

    # Read and resample audio to 16 kHz
    wav = read_audio(audio_path, sampling_rate=16000)

    # Get speech timestamps (in samples)
    speech_timestamps = get_speech_timestamps(wav, model, sampling_rate=16000)

    # Convert sample indices to seconds
    segments: List[Dict[str, float]] = []
    for ts in speech_timestamps:
        segments.append({
            "start": round(ts["start"] / 16000, 3),
            "end": round(ts["end"] / 16000, 3),
        })

    logger.info("Detected %d speech segment(s) in %s", len(segments), audio_path)
    return segments


# ---------------------------------------------------------------------------
# 4. Audio Energy Analysis
# ---------------------------------------------------------------------------


def analyze_audio_energy(
    audio_path: str,
    chunk_ms: int = 100,
) -> List[Dict[str, float]]:
    """Compute audio energy (loudness) over time.

    Useful for detecting emphasis, loud moments, or beats.

    Parameters
    ----------
    audio_path : str
        Path to the audio file.
    chunk_ms : int
        Duration of each analysis chunk in milliseconds (default 100).

    Returns
    -------
    list[dict]
        Each dict has ``time`` (float, seconds) and ``energy`` (float, dBFS).
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    logger.info("Analyzing audio energy in %s (chunk=%dms)", audio_path, chunk_ms)

    audio = AudioSegment.from_file(audio_path)
    results: List[Dict[str, float]] = []

    for i in range(0, len(audio), chunk_ms):
        chunk = audio[i : i + chunk_ms]
        time_sec = round(i / 1000.0, 3)
        energy = chunk.dBFS if len(chunk) > 0 else -float("inf")
        results.append({
            "time": time_sec,
            "energy": round(energy, 2),
        })

    logger.info("Energy analysis complete: %d data points", len(results))
    return results


# ---------------------------------------------------------------------------
# 5. Audio Normalization
# ---------------------------------------------------------------------------


def normalize_audio(
    audio_path: str,
    output_path: Optional[str] = None,
    target_dbfs: float = -14.0,
) -> str:
    """Normalize audio to a target loudness level.

    Parameters
    ----------
    audio_path : str
        Path to the input audio file.
    output_path : str, optional
        Where to save the normalized audio.
    target_dbfs : float
        Target loudness in dBFS (default -14.0, typical for podcasts/video).

    Returns
    -------
    str
        Path to the normalized audio file.
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    output_path = _ensure_output_path(output_path, ".wav")

    logger.info("Normalizing %s to %.1f dBFS", audio_path, target_dbfs)

    audio = AudioSegment.from_file(audio_path)
    change_in_dbfs = target_dbfs - audio.dBFS
    normalized = audio.apply_gain(change_in_dbfs)

    normalized.export(output_path, format="wav")
    logger.info("Normalized audio saved to %s (gain applied: %.1f dB)", output_path, change_in_dbfs)
    return output_path


# ---------------------------------------------------------------------------
# 6. Fade In / Fade Out
# ---------------------------------------------------------------------------


def add_fade(
    audio_path: str,
    output_path: Optional[str] = None,
    fade_in_ms: int = 500,
    fade_out_ms: int = 500,
) -> str:
    """Add fade-in and/or fade-out to an audio file.

    Parameters
    ----------
    audio_path : str
        Path to the input audio file.
    output_path : str, optional
        Where to save the result.
    fade_in_ms : int
        Fade-in duration in milliseconds (default 500).  Set to 0 to skip.
    fade_out_ms : int
        Fade-out duration in milliseconds (default 500).  Set to 0 to skip.

    Returns
    -------
    str
        Path to the audio file with fades applied.
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    output_path = _ensure_output_path(output_path, ".wav")

    logger.info("Adding fades to %s (in=%dms, out=%dms)", audio_path, fade_in_ms, fade_out_ms)

    audio = AudioSegment.from_file(audio_path)

    if fade_in_ms > 0:
        audio = audio.fade_in(fade_in_ms)
    if fade_out_ms > 0:
        audio = audio.fade_out(fade_out_ms)

    audio.export(output_path, format="wav")
    logger.info("Audio with fades saved to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 7. Multi-Track Mixing
# ---------------------------------------------------------------------------


def mix_audio_tracks(
    tracks: List[Dict],
    output_path: Optional[str] = None,
) -> str:
    """Mix multiple audio tracks together into a single file.

    Parameters
    ----------
    tracks : list[dict]
        Each dict describes a track with keys:
        - ``path`` (str) -- path to the audio file
        - ``volume`` (float, optional) -- volume adjustment in dB (default 0)
        - ``start_ms`` (int, optional) -- offset in ms where this track
          starts in the mix (default 0)
    output_path : str, optional
        Where to save the mixed audio.

    Returns
    -------
    str
        Path to the mixed audio file.

    Raises
    ------
    ValueError
        If *tracks* is empty.
    """
    if not tracks:
        raise ValueError("At least one track must be provided.")

    output_path = _ensure_output_path(output_path, ".wav")

    logger.info("Mixing %d audio track(s)", len(tracks))

    # Determine the total duration needed
    loaded_tracks: List[Tuple[AudioSegment, int]] = []
    max_duration_ms = 0

    for track_info in tracks:
        track_path = track_info["path"]
        if not Path(track_path).is_file():
            raise FileNotFoundError(f"Track not found: {track_path}")

        audio = AudioSegment.from_file(track_path)

        volume_db = track_info.get("volume", 0)
        if volume_db != 0:
            audio = audio.apply_gain(volume_db)

        start_ms = track_info.get("start_ms", 0)
        loaded_tracks.append((audio, start_ms))

        track_end = start_ms + len(audio)
        if track_end > max_duration_ms:
            max_duration_ms = track_end

    # Create a silent base track of the required duration
    # Use the sample rate / channels of the first track
    first_audio = loaded_tracks[0][0]
    mixed = AudioSegment.silent(
        duration=max_duration_ms,
        frame_rate=first_audio.frame_rate,
    )

    # Overlay each track at its start position
    for audio, start_ms in loaded_tracks:
        mixed = mixed.overlay(audio, position=start_ms)

    mixed.export(output_path, format="wav")
    logger.info("Mixed audio saved to %s (%d ms total)", output_path, max_duration_ms)
    return output_path
