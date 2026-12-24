"""
Subtitle Editing and Correction Service.

Provides language detection, spell/grammar correction, and CRUD operations
for ASS/SRT subtitle files.  Uses ``language_tool_python`` for grammar
checking (lazily initialized — requires Java) and ``pysubs2`` for subtitle
file manipulation.

All public functions are synchronous and intended to be called from async
handlers via ``asyncio.to_thread``.
"""

import logging
import os
import re
from typing import Any, Dict, List, Optional

import pysubs2

from . import config
from .subtitle_engine import STYLE_CONFIGS, get_style_config, create_ass_header

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Language Tool (lazy singleton)
# ---------------------------------------------------------------------------

_language_tools: Dict[str, Any] = {}
_language_tool_available: Optional[bool] = None


def _get_language_tool(language: str):
    """Return a cached ``language_tool_python.LanguageTool`` instance.

    The first call starts a background Java server, so it may take several
    seconds.  If Java is not installed or the library is missing the function
    returns ``None`` and logs a warning (correction will be silently skipped).
    """
    global _language_tool_available

    if _language_tool_available is False:
        return None

    # Map short codes to LanguageTool locale tags
    locale_map = {
        "es": "es",
        "en": "en-US",
        "pt": "pt-BR",
        "fr": "fr",
        "de": "de-DE",
    }
    locale = locale_map.get(language, language)

    if locale in _language_tools:
        return _language_tools[locale]

    try:
        import language_tool_python  # noqa: E402 — lazy import

        tool = language_tool_python.LanguageTool(locale)
        _language_tools[locale] = tool
        _language_tool_available = True
        logger.info("LanguageTool initialized for locale '%s'", locale)
        return tool
    except ImportError:
        logger.warning(
            "language_tool_python is not installed — grammar correction disabled. "
            "Install with: pip install language-tool-python"
        )
        _language_tool_available = False
        return None
    except Exception as exc:
        logger.warning(
            "Failed to initialize LanguageTool for '%s' (Java may not be installed): %s",
            locale,
            exc,
        )
        _language_tool_available = False
        return None


# ---------------------------------------------------------------------------
# Language Detection
# ---------------------------------------------------------------------------

# Common words used as a simple heuristic fallback when no ML detector is
# available.
_LANG_HINTS: Dict[str, List[str]] = {
    "es": [
        "el", "la", "los", "las", "de", "del", "en", "que", "por", "para",
        "con", "una", "uno", "es", "son", "como", "pero", "este", "esta",
        "tiene", "puede", "muy", "más", "también", "todo", "sobre",
        "cuando", "donde", "porque", "hacer", "hoy", "ahora", "siempre",
    ],
    "en": [
        "the", "is", "are", "was", "were", "have", "has", "had", "will",
        "would", "could", "should", "this", "that", "with", "from", "they",
        "them", "their", "what", "when", "where", "which", "there", "been",
        "being", "some", "about", "into", "more", "very", "just", "also",
    ],
    "pt": [
        "o", "os", "as", "do", "da", "dos", "das", "em", "que", "para",
        "com", "uma", "um", "são", "como", "mas", "este", "esta", "não",
        "muito", "também", "sobre", "quando", "porque", "fazer", "hoje",
    ],
    "fr": [
        "le", "la", "les", "des", "du", "de", "en", "que", "pour", "avec",
        "une", "est", "sont", "comme", "mais", "dans", "sur", "pas", "plus",
        "très", "aussi", "tout", "cette", "fait", "avoir", "être",
    ],
}


def detect_language(text: str, whisper_language: Optional[str] = None) -> str:
    """Detect the language of *text*.

    Strategy (in order):
    1. If *whisper_language* is provided (e.g. from Whisper output), use it.
    2. Try ``lingua`` for ML-based detection.
    3. Fall back to a simple word-frequency heuristic.

    Returns a 2-letter ISO 639-1 code (e.g. ``"es"``, ``"en"``).
    """
    if whisper_language:
        code = whisper_language.strip().lower()[:2]
        logger.debug("Using Whisper-provided language: %s", code)
        return code

    # Attempt lingua
    try:
        from lingua import Language, LanguageDetectorBuilder  # noqa: E402

        detector = LanguageDetectorBuilder.from_languages(
            Language.SPANISH, Language.ENGLISH, Language.PORTUGUESE, Language.FRENCH,
        ).build()
        result = detector.detect_language_of(text)
        if result is not None:
            code = result.iso_code_639_1.name.lower()
            logger.debug("Lingua detected language: %s", code)
            return code
    except ImportError:
        logger.debug("lingua not installed — falling back to heuristic detection")
    except Exception as exc:
        logger.debug("lingua detection failed: %s", exc)

    # Simple heuristic: count matches for each language's common words
    words_lower = set(re.findall(r"[a-záéíóúñüàèìòùâêîôûãõçäëïöü]+", text.lower()))
    scores: Dict[str, int] = {}
    for lang, hints in _LANG_HINTS.items():
        scores[lang] = sum(1 for w in hints if w in words_lower)

    if scores:
        best = max(scores, key=scores.get)  # type: ignore[arg-type]
        if scores[best] > 0:
            logger.debug("Heuristic detected language: %s (score=%d)", best, scores[best])
            return best

    logger.debug("Language detection inconclusive — defaulting to 'en'")
    return "en"


# ---------------------------------------------------------------------------
# Text Correction
# ---------------------------------------------------------------------------

def correct_text(text: str, language: Optional[str] = None) -> str:
    """Apply spell-checking and grammar correction to *text*.

    If *language* is ``None`` it will be auto-detected.  Returns the
    corrected text, or the original text unchanged if LanguageTool is
    unavailable.
    """
    if not text or not text.strip():
        return text

    if language is None:
        language = detect_language(text)

    tool = _get_language_tool(language)
    if tool is None:
        return text

    try:
        corrected = tool.correct(text)
        if corrected != text:
            logger.debug("Corrected '%s' -> '%s'", text[:60], corrected[:60])
        return corrected
    except Exception as exc:
        logger.warning("LanguageTool correction failed: %s", exc)
        return text


def correct_transcription(
    words: List[Dict[str, Any]],
    whisper_language: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Correct an entire Whisper word-level transcription.

    Takes a list of word dicts (each with ``word``, ``start``, ``end`` and
    optionally other keys) and returns a new list with corrected ``word``
    values.  Timing information is preserved.

    The strategy is to reconstruct the full sentence, correct it, then map
    corrected words back to the original timing slots.  If the number of
    words changes after correction the function falls back to per-word
    correction to preserve alignment.
    """
    if not words:
        return words

    # Detect language from the combined text
    full_text = " ".join(w["word"] for w in words)
    language = detect_language(full_text, whisper_language=whisper_language)

    tool = _get_language_tool(language)
    if tool is None:
        return words  # no correction available

    try:
        corrected_text = tool.correct(full_text)
    except Exception as exc:
        logger.warning("Transcription correction failed: %s", exc)
        return words

    corrected_words = corrected_text.split()

    # If word count matches, map 1:1
    if len(corrected_words) == len(words):
        result = []
        for orig, new_word in zip(words, corrected_words):
            entry = dict(orig)
            entry["word"] = new_word
            result.append(entry)
        return result

    # Word count mismatch — fall back to per-word correction to keep timing
    logger.debug(
        "Word count changed after correction (%d -> %d); using per-word fallback",
        len(words),
        len(corrected_words),
    )
    result = []
    for w in words:
        entry = dict(w)
        try:
            corrected_single = tool.correct(w["word"])
            # Only accept single-word corrections
            if " " not in corrected_single.strip():
                entry["word"] = corrected_single.strip()
        except Exception:
            pass
        result.append(entry)
    return result


# ---------------------------------------------------------------------------
# Subtitle File I/O  (pysubs2-based)
# ---------------------------------------------------------------------------

def _ms_to_seconds(ms: int) -> float:
    """Convert milliseconds to seconds."""
    return round(ms / 1000.0, 3)


def _seconds_to_ms(sec: float) -> int:
    """Convert seconds to milliseconds."""
    return int(round(sec * 1000))


def load_subtitles(path: str) -> List[Dict[str, Any]]:
    """Load an ASS or SRT subtitle file and return a JSON-friendly list.

    Each entry is a dict with keys:
    ``id`` (int), ``text`` (str), ``start`` (float seconds),
    ``end`` (float seconds), ``style`` (str).
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Subtitle file not found: {path}")

    subs = pysubs2.load(path)
    entries: List[Dict[str, Any]] = []
    for i, event in enumerate(subs):
        if event.is_comment:
            continue
        entries.append({
            "id": i,
            "text": event.plaintext,
            "start": _ms_to_seconds(event.start),
            "end": _ms_to_seconds(event.end),
            "style": event.style,
        })
    return entries


def save_subtitles(
    entries: List[Dict[str, Any]],
    path: str,
    style: str = "hormozi",
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Save a list of subtitle entries to an ASS file.

    *entries* should be a list of dicts with at least ``text``, ``start``
    (seconds), ``end`` (seconds).  Optional: ``style`` (ASS style name).

    If the target *path* has an ``.srt`` extension, pysubs2 will
    automatically convert to SRT format.

    Returns the output path.
    """
    ext = os.path.splitext(path)[1].lower()

    if ext == ".ass":
        # Build a proper ASS with our style system
        sc = get_style_config(style)
        subs = pysubs2.SSAFile()
        subs.info["PlayResX"] = str(width)
        subs.info["PlayResY"] = str(height)

        # Create the Default style from our config
        default_style = pysubs2.SSAStyle()
        default_style.fontname = sc["font_name"]
        default_style.fontsize = sc["font_size"]
        default_style.bold = sc["bold"] != 0
        default_style.alignment = sc["alignment"]
        default_style.marginl = sc["margin_l"]
        default_style.marginr = sc["margin_r"]
        default_style.marginv = sc["margin_v"]
        default_style.outline = sc["outline_width"]
        default_style.shadow = sc["shadow_depth"]
        subs.styles["Default"] = default_style

        for entry in entries:
            evt = pysubs2.SSAEvent(
                start=_seconds_to_ms(entry["start"]),
                end=_seconds_to_ms(entry["end"]),
                text=entry.get("text", ""),
                style=entry.get("style", "Default"),
            )
            subs.append(evt)
    else:
        # SRT or other format
        subs = pysubs2.SSAFile()
        for entry in entries:
            evt = pysubs2.SSAEvent(
                start=_seconds_to_ms(entry["start"]),
                end=_seconds_to_ms(entry["end"]),
                text=entry.get("text", ""),
            )
            subs.append(evt)

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    subs.save(path)
    logger.info("Saved subtitles to %s (%d entries)", path, len(entries))
    return path


def _load_and_save(path: str):
    """Internal helper: load a pysubs2 file, yield it, then save."""
    # This is used as a context-manager-like pattern; callers load, modify,
    # and then call subs.save(path).
    pass  # not actually used — helpers below load/save explicitly


def update_subtitle(
    path: str,
    index: int,
    text: Optional[str] = None,
    start: Optional[float] = None,
    end: Optional[float] = None,
) -> Dict[str, Any]:
    """Update a single subtitle entry in-place.

    Only the provided fields (text, start, end) are changed; the rest remain
    untouched.  Returns the updated entry as a dict.
    """
    subs = pysubs2.load(path)
    if index < 0 or index >= len(subs):
        raise IndexError(f"Subtitle index {index} out of range (file has {len(subs)} events)")

    event = subs[index]
    if text is not None:
        event.text = text
    if start is not None:
        event.start = _seconds_to_ms(start)
    if end is not None:
        event.end = _seconds_to_ms(end)

    subs.save(path)
    logger.info("Updated subtitle #%d in %s", index, path)

    return {
        "id": index,
        "text": event.plaintext,
        "start": _ms_to_seconds(event.start),
        "end": _ms_to_seconds(event.end),
        "style": event.style,
    }


def add_subtitle(
    path: str,
    text: str,
    start: float,
    end: float,
    index: int = -1,
) -> Dict[str, Any]:
    """Add a new subtitle entry.

    If *index* is -1 (default), the entry is appended at the end.
    Otherwise it is inserted at the given position.  Returns the new entry.
    """
    subs = pysubs2.load(path)

    evt = pysubs2.SSAEvent(
        start=_seconds_to_ms(start),
        end=_seconds_to_ms(end),
        text=text,
    )

    if index < 0 or index >= len(subs):
        subs.append(evt)
        actual_index = len(subs) - 1
    else:
        subs.insert(index, evt)
        actual_index = index

    subs.save(path)
    logger.info("Added subtitle at #%d in %s", actual_index, path)

    return {
        "id": actual_index,
        "text": evt.plaintext,
        "start": _ms_to_seconds(evt.start),
        "end": _ms_to_seconds(evt.end),
        "style": evt.style,
    }


def remove_subtitle(path: str, index: int) -> bool:
    """Remove the subtitle entry at *index*.  Returns ``True`` on success."""
    subs = pysubs2.load(path)
    if index < 0 or index >= len(subs):
        raise IndexError(f"Subtitle index {index} out of range (file has {len(subs)} events)")

    del subs[index]
    subs.save(path)
    logger.info("Removed subtitle #%d from %s", index, path)
    return True


def split_subtitle(path: str, index: int, split_time: float) -> List[Dict[str, Any]]:
    """Split a subtitle entry into two at *split_time* (seconds).

    The first half keeps text up to the midpoint of the words; the second
    half gets the remainder.  *split_time* must fall between the entry's
    start and end.

    Returns the two new entries as a list of dicts.
    """
    subs = pysubs2.load(path)
    if index < 0 or index >= len(subs):
        raise IndexError(f"Subtitle index {index} out of range (file has {len(subs)} events)")

    event = subs[index]
    split_ms = _seconds_to_ms(split_time)

    if split_ms <= event.start or split_ms >= event.end:
        raise ValueError(
            f"split_time {split_time}s must be between entry start "
            f"({_ms_to_seconds(event.start)}s) and end ({_ms_to_seconds(event.end)}s)"
        )

    # Split text roughly at the midpoint
    words = event.plaintext.split()
    if len(words) <= 1:
        mid = 1
    else:
        # Divide words proportionally based on where split_time falls
        ratio = (split_ms - event.start) / (event.end - event.start)
        mid = max(1, min(len(words) - 1, round(len(words) * ratio)))

    text1 = " ".join(words[:mid])
    text2 = " ".join(words[mid:])

    # Create two events
    evt1 = pysubs2.SSAEvent(
        start=event.start,
        end=split_ms,
        text=text1,
        style=event.style,
    )
    evt2 = pysubs2.SSAEvent(
        start=split_ms,
        end=event.end,
        text=text2,
        style=event.style,
    )

    # Replace the original event with the two new ones
    subs[index] = evt1
    subs.insert(index + 1, evt2)
    subs.save(path)

    logger.info("Split subtitle #%d at %.3fs in %s", index, split_time, path)

    return [
        {
            "id": index,
            "text": evt1.plaintext,
            "start": _ms_to_seconds(evt1.start),
            "end": _ms_to_seconds(evt1.end),
            "style": evt1.style,
        },
        {
            "id": index + 1,
            "text": evt2.plaintext,
            "start": _ms_to_seconds(evt2.start),
            "end": _ms_to_seconds(evt2.end),
            "style": evt2.style,
        },
    ]


def merge_subtitles(path: str, index1: int, index2: int) -> Dict[str, Any]:
    """Merge two subtitle entries into one.

    The entries at *index1* and *index2* are combined: the merged entry uses
    the earlier start time, later end time, and concatenated text.  The
    higher-indexed entry is removed.

    Returns the merged entry.
    """
    subs = pysubs2.load(path)
    for idx in (index1, index2):
        if idx < 0 or idx >= len(subs):
            raise IndexError(
                f"Subtitle index {idx} out of range (file has {len(subs)} events)"
            )

    # Ensure index1 < index2
    if index1 > index2:
        index1, index2 = index2, index1

    evt1 = subs[index1]
    evt2 = subs[index2]

    # Merge into the first event
    merged_text = evt1.plaintext.rstrip() + " " + evt2.plaintext.lstrip()
    evt1.text = merged_text
    evt1.start = min(evt1.start, evt2.start)
    evt1.end = max(evt1.end, evt2.end)

    # Remove the second event
    del subs[index2]
    subs.save(path)

    logger.info("Merged subtitles #%d and #%d in %s", index1, index2, path)

    return {
        "id": index1,
        "text": evt1.plaintext,
        "start": _ms_to_seconds(evt1.start),
        "end": _ms_to_seconds(evt1.end),
        "style": evt1.style,
    }


# ---------------------------------------------------------------------------
# JSON Export / Import for Frontend
# ---------------------------------------------------------------------------

def export_subtitles_json(path: str) -> List[Dict[str, Any]]:
    """Export subtitles from a file as a JSON-serializable list.

    Alias for :func:`load_subtitles` — kept as a separate entry point for
    clarity in API routing.
    """
    return load_subtitles(path)


def import_subtitles_json(
    entries: List[Dict[str, Any]],
    path: str,
    style: str = "hormozi",
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Import a list of edited subtitle entries from the frontend and save
    them to an ASS file.

    Each entry should have ``text``, ``start`` (seconds), ``end`` (seconds),
    and optionally ``style``.

    Returns the output path.
    """
    return save_subtitles(entries, path, style=style, width=width, height=height)
