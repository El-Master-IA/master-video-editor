"""
Whisper Audio service -- word-level transcription.

Two engines, chosen with TRANSCRIPTION in .env:
- ``local`` (default): faster-whisper on this computer. Free, no account;
  the model (WHISPER_MODEL, default "small") downloads once on first use.
- ``openai``: OpenAI Whisper API (needs OPENAI_API_KEY, paid, faster on
  machines without a GPU).
If the local engine can't load and OPENAI_API_KEY is set, it falls back to the API.
Also provides a helper to detect emphasis-worthy words (Spanish + English).
"""

import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from . import config

logger = logging.getLogger(__name__)

# Words that often carry emphasis in speech
_EMPHASIS_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(never|always|absolutely|incredible|amazing|critical"
               r"|essential|important|unbelievable|huge|massive|tiny"
               r"|love|hate|worst|best|must|need|now|stop|wow"
               r"|danger|urgent|breaking|shocking|finally)\b", re.I),
    re.compile(r"\b(nunca|siempre|jamás|increíble|importante|clave|secreto|gratis"
               r"|ahora|hoy|error|errores|dinero|ventas|vender|mejor|peor|nadie"
               r"|todos|nada|ojo|atención|urgente|cuidado|fácil|rápido"
               r"|millones?|cero|nuevo|truco|verdad|mentira|prohibido|único)\b", re.I),
]

_local_model = None


def _engine() -> str:
    return os.environ.get("TRANSCRIPTION", "local").strip().lower() or "local"


def _get_local_model(force_cpu: bool = False):
    """Load faster-whisper once (GPU if CUDA is available, else CPU int8).

    WHISPER_DEVICE=cpu forces the CPU. A GPU without the CUDA libraries (cuBLAS/cuDNN) is detected at the
    first transcription and the model is reloaded on the CPU (see _transcribe_local).
    """
    global _local_model
    if force_cpu:
        _local_model = None
    if _local_model is None:
        from faster_whisper import WhisperModel

        name = os.environ.get("WHISPER_MODEL", "small")
        logger.info("Loading local Whisper model '%s' (first time downloads it)...", name)
        try:
            import ctranslate2

            gpu = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            gpu = False
        if force_cpu or os.environ.get("WHISPER_DEVICE", "").strip().lower() == "cpu":
            gpu = False
        if gpu:
            _local_model = WhisperModel(name, device="cuda", compute_type="float16")
        else:
            _local_model = WhisperModel(name, device="cpu", compute_type="int8")
    return _local_model


def _transcribe_local(audio_path: str, language: str = None) -> tuple:
    import numpy as np
    import soundfile as sf

    model = _get_local_model()
    # Pass the 16 kHz mono WAV as an array: skips PyAV, whose API changes between versions.
    audio, _ = sf.read(audio_path, dtype="float32")
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    def run(m):
        segments, info = m.transcribe(audio, language=language, word_timestamps=True, beam_size=5)
        words = [{"word": w.word.strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)}
                 for seg in segments for w in (seg.words or []) if w.word.strip()]
        return words, info.language

    try:
        return run(model)
    except RuntimeError as exc:
        texto = str(exc).lower()
        if not any(k in texto for k in ("cublas", "cudnn", "cuda", "libcu")):
            raise
        # GPU visible pero sin librerías de CUDA: se sigue en la CPU (más lento, mismo resultado).
        logger.warning("Whisper on GPU failed (%s); retrying on CPU.", exc)
        return run(_get_local_model(force_cpu=True))


def _transcribe_openai(audio_path: str, language: str = None) -> tuple:
    import openai

    client = openai.OpenAI(api_key=config.get_api_key("OPENAI_API_KEY"))
    logger.info("Sending audio to Whisper API (language=%s)...", language or "auto")
    with open(audio_path, "rb") as audio_fh:
        params = {
            "model": "whisper-1",
            "file": audio_fh,
            "response_format": "verbose_json",
            "timestamp_granularities": ["word"],
        }
        if language:
            params["language"] = language
        response = client.audio.transcriptions.create(**params)

    detected_lang = getattr(response, "language", language or "unknown")

    # The response object has a .words attribute when word timestamps are requested
    words: List[Dict[str, Any]] = []
    for w in getattr(response, "words", []):
        words.append({
            "word": (w.word if hasattr(w, "word") else w.get("word", "")).strip(),
            "start": w.start if hasattr(w, "start") else w.get("start", 0.0),
            "end": w.end if hasattr(w, "end") else w.get("end", 0.0),
        })
    return words, detected_lang


def _extract_audio(video_path: str, audio_path: str) -> str:
    """
    Extract audio from *video_path* to *audio_path* using ffmpeg.

    Returns the path to the generated audio file.

    Raises
    ------
    RuntimeError
        If ffmpeg exits with a non-zero code.
    """
    cmd = [
        config.FFMPEG, "-y",
        "-i", video_path,
        "-vn",                  # no video
        "-acodec", "pcm_s16le", # WAV 16-bit
        "-ar", "16000",         # 16 kHz sample rate (Whisper sweet-spot)
        "-ac", "1",             # mono
        audio_path,
    ]
    logger.info("Extracting audio: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("ffmpeg stderr: %s", result.stderr)
        raise RuntimeError(f"ffmpeg failed (exit {result.returncode}): {result.stderr[:500]}")
    return audio_path


def transcribe(video_path: str, language: str = None) -> dict:
    """
    Transcribe a video and return word-level timestamps + detected language.

    Parameters
    ----------
    video_path : str
        Path to a video (or audio) file.
    language : str, optional
        ISO-639-1 language code hint (e.g. 'es', 'en'). Improves accuracy.

    Returns
    -------
    dict
        - ``words``    (list[dict]) -- word objects with word/start/end
        - ``language`` (str)        -- detected language code
    """
    video = Path(video_path)
    if not video.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    # Extract audio to a temp WAV file
    tmp_dir = config.get("temp_dir", tempfile.gettempdir())
    os.makedirs(tmp_dir, exist_ok=True)
    audio_path = os.path.join(tmp_dir, f"{video.stem}_audio.wav")
    _extract_audio(str(video), audio_path)

    engine = _engine()
    if engine == "openai":
        words, detected_lang = _transcribe_openai(audio_path, language)
    else:
        try:
            words, detected_lang = _transcribe_local(audio_path, language)
        except Exception as exc:
            if not config.get("OPENAI_API_KEY"):
                raise RuntimeError(f"Local transcription failed: {exc}. Install faster-whisper "
                                   "or set TRANSCRIPTION=openai with OPENAI_API_KEY.") from exc
            logger.warning("Local transcription failed (%s); falling back to OpenAI API.", exc)
            engine = "openai"
            words, detected_lang = _transcribe_openai(audio_path, language)

    logger.info("Transcription complete (%s) -- %d words, language=%s", engine, len(words), detected_lang)

    # Clean up temp audio
    try:
        os.remove(audio_path)
    except OSError:
        pass

    return {"words": words, "language": detected_lang}


def detect_emphasis(transcription: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Analyze a transcription to flag words that should be visually
    highlighted (e.g., for subtitle emphasis or text animations).

    Heuristics used:
    - Matches against a curated list of emphasis keywords (Spanish + English).
    - Words in ALL CAPS.
    - Words longer than 8 characters (often important terms).

    Parameters
    ----------
    transcription : list[dict]
        Output of :func:`transcribe` -- each dict has ``word``, ``start``,
        and ``end``.

    Returns
    -------
    list[dict]
        Subset of input dicts that should receive emphasis, with an added
        ``reason`` key explaining why.
    """
    emphasized: List[Dict[str, Any]] = []

    for entry in transcription:
        word = entry.get("word", "")
        clean = word.strip(".,!?;:\"'()[]¿¡")
        reasons: List[str] = []

        # Keyword match
        for pat in _EMPHASIS_PATTERNS:
            if pat.search(clean):
                reasons.append("keyword")
                break

        # ALL CAPS (at least 2 letters)
        if len(clean) >= 2 and clean.isupper():
            reasons.append("all_caps")

        # Long word
        if len(clean) > 8:
            reasons.append("long_word")

        if reasons:
            emphasized.append({**entry, "reason": ", ".join(reasons)})

    logger.info(
        "Emphasis detection: %d / %d words flagged.",
        len(emphasized),
        len(transcription),
    )
    return emphasized
