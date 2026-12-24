"""
Orchestrator -- DAG-based parallel streaming pipeline for AI video editing.

Architecture: every independent action runs as its own async task.
Dependencies form a DAG (Directed Acyclic Graph):

    [extract_audio] ──┬──> [whisper] ──┬──> [fillers]
                       │               ├──> [emphasis]
                       │               └──> [subtitles_gen]
                       ├──> [silences]
                       └──> [vad]
    [gemini] ──────────┬──> [broll_0]  (parallel)
                       ├──> [broll_1]  (parallel)
                       ├──> ...
                       └──> [broll_N]  (parallel)
    [sfx_0] ─── (independent, parallel)
    [sfx_1] ─── (independent, parallel)
    [sfx_2] ─── (independent, parallel)
    [sfx_3] ─── (independent, parallel)

    After ALL complete:
    [compute_cuts] (needs: silences + fillers)

Each block emits events to the frontend as it completes.
"""

import asyncio
import logging
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from api import config
from api.ffmpeg_engine import (
    FFMPEG, FFPROBE, get_video_info, cut_clip, concat_clips,
    add_zoom_effect, overlay_broll, add_audio_track, add_sfx,
    apply_color_grade, export_final, convert_to_vertical,
    export_single_pass, _remap_timestamp,
    _run_command, _normalize_path,
)
from api.subtitle_engine import generate_ass_subtitles, burn_subtitles
from api.gemini_vision import analyze_video
from api.whisper_audio import transcribe, detect_emphasis
from api.audio_tools import extract_audio, detect_silences, detect_voice_segments
from api.image_gen import search_stock_video
from api.tts_service import generate_sfx
from api.subtitle_editor import correct_transcription, detect_language
from api.linea_tiempo import remapear_ass
from api import corte_fino
from api.heuristica import analisis_sin_llm

logger = logging.getLogger(__name__)

# Callback signature: (event_type: str, data: dict)
StreamCallback = Optional[Callable[[str, dict], None]]

FILLER_WORDS = {
    # English
    "eh", "um", "ah", "uh", "like", "you know", "actually",
    "basically", "literally", "right", "so", "well", "i mean",
    "em", "er", "hmm", "erm", "eeh", "mmm",
    # Spanish
    "este", "o sea", "como que", "digamos", "basicamente",
    "bueno", "entonces", "pues", "verdad", "sabes", "mira", "tipo",
}
_SINGLE_FILLERS = {w for w in FILLER_WORDS if " " not in w}
_MULTI_FILLERS = [w for w in FILLER_WORDS if " " in w]


async def _fetch_broll(query: str, out_path: str) -> Optional[str]:
    """AI B-roll via fal.ai only when FAL_KEY is set (paid); otherwise free stock (Pexels, then Pixabay)."""
    if config.get("FAL_KEY"):
        try:
            from api.fal_service import generate_ai_broll
            return await generate_ai_broll(query, out_path, preferred_model="wan")
        except Exception as exc:
            logger.warning("AI B-roll failed for '%s' (%s); using stock.", query, exc)
    try:
        return await asyncio.to_thread(search_stock_video, query, out_path)
    except Exception as exc:
        logger.warning("B-roll fetch failed for '%s': %s", query, exc)
        return None


def _emit(cb: StreamCallback, event: str, data: dict):
    """Safely emit an event to the callback."""
    if cb:
        try:
            cb(event, data)
        except Exception:
            pass


def _detect_fillers(transcription, extra=()):
    """Filler words without an LLM: only sure filler sounds (eh, mmm...) plus the person's own (brief).

    Ambiguous words (este, bueno, pues, like, so...) are NOT cut here: they often carry meaning.
    """
    return [
        {"word": h["texto"], "start": h["desde"], "end": h["hasta"], "type": "filler", "match": h["texto"].lower()}
        for h in corte_fino.detectar_muletillas(transcription, extra)
        if h["tipo"] == "muletilla"
    ]


def _detect_fillers_regex_legacy(transcription):
    """Old regex filler list (kept for reference; too aggressive for Spanish)."""
    fillers = []
    for w in transcription:
        word_lower = w.get("word", "").strip().lower().strip(".,!?;:\"'()[]")
        if word_lower in _SINGLE_FILLERS:
            fillers.append({
                "word": w["word"], "start": w["start"], "end": w["end"],
                "type": "filler", "match": word_lower,
            })
    for filler_phrase in _MULTI_FILLERS:
        parts = filler_phrase.split()
        n = len(parts)
        for i in range(len(transcription) - n + 1):
            window = [transcription[i+j].get("word","").strip().lower().strip(".,!?;:\"'()[]") for j in range(n)]
            if window == parts:
                fillers.append({
                    "word": filler_phrase, "start": transcription[i]["start"],
                    "end": transcription[i+n-1]["end"], "type": "filler",
                })
    fillers.sort(key=lambda f: f["start"])
    return fillers


def _detect_fillers_contextual(transcription, language="auto"):
    """Context-aware filler detection using Gemini Flash.

    Unlike regex matching, this understands context: 'like' in 'I like pizza'
    is NOT a filler, but 'like' in 'it was like... um' IS a filler.
    Falls back to regex detection if the API call fails.
    """
    import json as _json
    try:
        import google.generativeai as genai
        from api import config as _cfg

        api_key = _cfg.get_api_key("GOOGLE_API_KEY")
        genai.configure(api_key=api_key)

        # Build numbered transcript for Gemini
        lines = []
        for i, w in enumerate(transcription):
            lines.append(f"[{i}] {w.get('word', '')} ({w.get('start', 0):.2f}s)")
        transcript_text = "\n".join(lines)

        prompt = (
            f"Language: {language}\n\n"
            f"Transcript with word indices:\n{transcript_text}\n\n"
            "Identify ONLY the filler words/phrases that should be removed in video editing. "
            "Fillers are words like 'um', 'uh', 'eh', 'like' (when used as filler, NOT as verb), "
            "'you know' (when meaningless), 'o sea', 'este', 'bueno' (when filler), etc.\n\n"
            "IMPORTANT: Do NOT flag words that have semantic meaning in context. "
            "For example, 'like' in 'I like pizza' is NOT a filler. "
            "'right' in 'turn right' is NOT a filler.\n\n"
            "Return ONLY a JSON array of word indices that are fillers. Example: [3, 7, 12, 13]"
        )

        model = genai.GenerativeModel(
            "models/gemini-2.5-flash",
            system_instruction="You are a professional video editor identifying filler words for removal.",
        )
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )

        indices = _json.loads(response.text)
        if not isinstance(indices, list):
            raise ValueError("Expected JSON array")

        fillers = []
        for idx in indices:
            if 0 <= idx < len(transcription):
                w = transcription[idx]
                fillers.append({
                    "word": w["word"], "start": w["start"], "end": w["end"],
                    "type": "filler", "match": w["word"].lower().strip(),
                })

        # Merge consecutive filler indices into phrases
        fillers.sort(key=lambda f: f["start"])
        logger.info("Gemini detected %d contextual fillers (vs %d by regex)",
                     len(fillers), len(_detect_fillers(transcription)))
        return fillers

    except Exception as exc:
        logger.warning("Gemini filler detection failed (%s), falling back to rules", exc)
        return _detect_fillers(transcription)


def _filter_breaths(silences, min_breath_ms=300, keep_breath_ms=100):
    """Distinguish breaths from real silences.

    Silences shorter than *min_breath_ms* are likely breaths.  Instead of
    removing them entirely, only trim them to *keep_breath_ms* so the
    speech rhythm sounds natural.
    """
    filtered = []
    for s in silences:
        dur_ms = (s["end"] - s["start"]) * 1000
        if dur_ms < min_breath_ms:
            # Keep a small portion of the breath
            keep_s = keep_breath_ms / 1000
            if dur_ms <= keep_breath_ms:
                continue  # too short to trim, skip removal entirely
            # Trim the middle, keep the start portion
            filtered.append({
                "start": s["start"] + keep_s,
                "end": s["end"],
                "type": "silence",
            })
        else:
            filtered.append(s)
    return filtered


def _compute_keep_segments(duration, silences, fillers, min_seg=0.3, pad=0.15):
    """Compute segments to keep by removing silences and fillers.

    Uses 150ms padding (up from 50ms) to avoid cutting mid-phoneme.
    Breaths (short silences) are filtered before processing.
    """
    # Filter breaths from silence list
    silences = _filter_breaths(silences)

    remove = []
    for s in silences:
        remove.append((max(0, s["start"]-pad), min(duration, s["end"]+pad)))
    for f in fillers:
        remove.append((max(0, f["start"]-pad), min(duration, f["end"]+pad)))
    if not remove:
        return [(0, duration)]
    remove.sort()
    merged = [remove[0]]
    for s, e in remove[1:]:
        if s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    keep = []
    cursor = 0.0
    for rs, re_ in merged:
        if rs > cursor:
            keep.append((cursor, rs))
        cursor = re_
    if cursor < duration:
        keep.append((cursor, duration))
    return [(s, e) for s, e in keep if (e - s) >= min_seg]


# ---------------------------------------------------------------------------
# DAG Task Tracker
# ---------------------------------------------------------------------------

class TaskTracker:
    """Track completion of DAG tasks and their results."""

    def __init__(self):
        self.results: Dict[str, Any] = {}
        self.events: Dict[str, asyncio.Event] = {}
        self.errors: Dict[str, str] = {}
        self._lock = asyncio.Lock()

    def _get_event(self, name: str) -> asyncio.Event:
        if name not in self.events:
            self.events[name] = asyncio.Event()
        return self.events[name]

    async def complete(self, name: str, result: Any = None):
        """Mark a task as complete and store its result."""
        async with self._lock:
            self.results[name] = result
            self._get_event(name).set()
            logger.info("DAG task '%s' completed", name)

    async def fail(self, name: str, error: str):
        """Mark a task as failed."""
        async with self._lock:
            self.errors[name] = error
            self._get_event(name).set()  # Unblock waiters
            logger.error("DAG task '%s' failed: %s", name, error)

    async def wait_for(self, *names: str, timeout: float = 300) -> Dict[str, Any]:
        """Wait for multiple tasks to complete. Returns their results."""
        events = [self._get_event(n) for n in names]
        try:
            await asyncio.wait_for(
                asyncio.gather(*(e.wait() for e in events)),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            missing = [n for n in names if n not in self.results and n not in self.errors]
            raise TimeoutError(f"Tasks timed out: {missing}")
        return {n: self.results.get(n) for n in names}

    def get(self, name: str, default=None):
        return self.results.get(name, default)

    def has_error(self, name: str) -> bool:
        return name in self.errors


# ---------------------------------------------------------------------------
# Main Pipeline: prepare_video
# ---------------------------------------------------------------------------

async def prepare_video(video_path: str, stream_cb: StreamCallback = None, options: Optional[dict] = None) -> dict:
    """
    DAG-based parallel pipeline. Every independent block runs simultaneously.
    Results stream to frontend as each block completes.

    Returns a 'prepared' dict with everything needed for export.
    """
    job_id = uuid.uuid4().hex[:8]
    tmp_dir = Path(config.get("temp_dir", "tmp")) / f"prep_{job_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    opts = options or {}
    guion = (opts.get("guion") or "").strip()
    muletillas_extra = [m for m in (opts.get("muletillas") or []) if isinstance(m, str)]
    sin_llm = bool(opts.get("sin_llm")) or config.sin_llm()

    t0 = time.monotonic()
    tracker = TaskTracker()
    _emit(stream_cb, "progress", {"percent": 2, "message": "Iniciando pipeline DAG..."
                                  + (" (modo sin LLM: reglas en vez de Gemini)" if sin_llm else "")})

    # Get video info (fast, synchronous)
    video_info = await asyncio.to_thread(get_video_info, video_path)
    duration = video_info.get("duration", 0)
    _emit(stream_cb, "video_info", {"video_info": video_info, "duration": duration})

    # Shared results container
    results = {
        "video_info": video_info,
        "duration": duration,
        "video_path": video_path,
        "tmp_dir": str(tmp_dir),
        "gemini": None,
        "transcription": [],
        "silences": [],
        "voice_segments": [],
        "fillers": [],
        "emphasis": [],
        "broll_clips": [],
        "sfx_clips": [],
        "subtitles_ass": None,
        "keep_segments": [],
        "language": "auto",
        "qa_corte": None,
        "modo": "sin_llm" if sin_llm else "gemini",
    }

    # ===================================================================
    # BLOCK: Extract Audio (prerequisite for whisper, silences, vad)
    # ===================================================================
    async def block_extract_audio():
        audio_path = str(tmp_dir / "audio.wav")
        try:
            await asyncio.to_thread(extract_audio, video_path, audio_path)
            _emit(stream_cb, "progress", {"percent": 5, "message": "Audio extraido"})
            await tracker.complete("audio", audio_path)
        except Exception as exc:
            logger.error("Audio extraction failed: %s", exc)
            await tracker.fail("audio", str(exc))
            _emit(stream_cb, "error", {"step": "extract_audio", "message": str(exc)})

    # ===================================================================
    # BLOCK: Gemini Analysis (independent - sends video directly)
    # ===================================================================
    async def block_gemini():
        try:
            if sin_llm:
                await tracker.wait_for("whisper")
                analysis = analisis_sin_llm(tracker.get("whisper") or [])
            else:
                _emit(stream_cb, "progress", {"percent": 5, "message": "Gemini analizando video..."})
                analysis = await asyncio.to_thread(analyze_video, video_path)
            results["gemini"] = analysis

            scenes = analysis.get("scenes", [])
            _emit(stream_cb, "scenes_detected", {"scenes": scenes})

            key_moments = analysis.get("key_moments", [])
            _emit(stream_cb, "key_moments_detected", {"key_moments": key_moments})

            broll_suggestions = analysis.get("broll_suggestions", [])
            _emit(stream_cb, "broll_suggestions", {"suggestions": broll_suggestions})

            await tracker.complete("gemini", analysis)
            _emit(stream_cb, "progress", {"percent": 25, "message": "Análisis por reglas listo" if sin_llm else "Gemini completo"})
        except Exception as exc:
            logger.error("Gemini failed: %s", exc)
            await tracker.fail("gemini", str(exc))
            _emit(stream_cb, "error", {"step": "gemini", "message": str(exc)})

    # ===================================================================
    # BLOCK: Whisper Transcription (needs audio)
    # ===================================================================
    async def block_whisper():
        try:
            await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("whisper", "Audio extraction failed")
                return
            _emit(stream_cb, "progress", {"percent": 8, "message": "Whisper transcribiendo..."})
            whisper_result = await asyncio.to_thread(transcribe, video_path)
            transcription = whisper_result["words"]
            whisper_lang = whisper_result.get("language", "auto")
            results["transcription"] = transcription
            results["language"] = whisper_lang
            _emit(stream_cb, "language_detected", {"language": whisper_lang})

            # Correct transcription spelling/grammar
            try:
                corrected = await asyncio.to_thread(correct_transcription, transcription)
                results["transcription"] = corrected
                transcription = corrected
                _emit(stream_cb, "transcription_corrected", {"word_count": len(corrected)})
            except Exception as exc:
                logger.warning("Transcription correction failed: %s", exc)

            _emit(stream_cb, "transcription_ready", {
                "words": transcription,
                "word_count": len(transcription),
            })
            await tracker.complete("whisper", transcription)
            _emit(stream_cb, "progress", {"percent": 30, "message": "Transcripcion lista"})
        except Exception as exc:
            logger.error("Whisper failed: %s", exc)
            await tracker.fail("whisper", str(exc))
            _emit(stream_cb, "error", {"step": "whisper", "message": str(exc)})

    # ===================================================================
    # BLOCK: Silence Detection (needs audio)
    # ===================================================================
    async def block_silences():
        try:
            deps = await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("silences", "Audio extraction failed")
                return
            audio_path = deps["audio"]
            _emit(stream_cb, "progress", {"percent": 8, "message": "Detectando silencios..."})
            sils = await asyncio.to_thread(detect_silences, audio_path, int(opts.get("silencio_min_ms") or 500), -40)
            silence_dicts = [{"start": s[0]/1000.0, "end": s[1]/1000.0, "type": "silence"} for s in sils]
            results["silences"] = silence_dicts
            _emit(stream_cb, "silences_detected", {"silences": silence_dicts, "count": len(silence_dicts)})
            await tracker.complete("silences", silence_dicts)
        except Exception as exc:
            logger.error("Silence detection failed: %s", exc)
            await tracker.fail("silences", str(exc))

    # ===================================================================
    # BLOCK: Voice Activity Detection (needs audio)
    # ===================================================================
    async def block_vad():
        try:
            deps = await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("vad", "Audio extraction failed")
                return
            audio_path = deps["audio"]
            vsegs = await asyncio.to_thread(detect_voice_segments, audio_path)
            results["voice_segments"] = vsegs
            await tracker.complete("vad", vsegs)
        except Exception as exc:
            logger.error("VAD failed: %s", exc)
            await tracker.fail("vad", str(exc))

    # ===================================================================
    # BLOCK: Filler Detection (needs whisper)
    # ===================================================================
    async def block_fillers():
        try:
            deps = await tracker.wait_for("whisper")
            if tracker.has_error("whisper"):
                await tracker.fail("fillers", "Whisper failed")
                return
            transcription = deps["whisper"]
            lang = results.get("language", "auto")
            if sin_llm:
                fillers = _detect_fillers(transcription, muletillas_extra)
            else:
                fillers = await asyncio.to_thread(_detect_fillers_contextual, transcription, lang)
            # Corte fino: muletillas propias (brief), repeticiones, tropiezos y, si se pide, lo dicho fuera de guion.
            informe = corte_fino.analizar(transcription, guion, muletillas_extra)
            results["qa_corte"] = informe
            extra_cuts = list(informe["cortes"])
            if guion and opts.get("cortar_fuera_de_guion"):
                extra_cuts += informe["cortes_fuera_de_guion"]
            vistos = {(round(f["start"], 2), round(f["end"], 2)) for f in fillers}
            for c in extra_cuts:
                if (round(c["start"], 2), round(c["end"], 2)) not in vistos:
                    fillers.append(c)
            fillers.sort(key=lambda f: f["start"])
            _emit(stream_cb, "qa_corte", {k: len(v) for k, v in informe.items() if isinstance(v, list)})
            results["fillers"] = fillers
            _emit(stream_cb, "fillers_detected", {"fillers": fillers, "count": len(fillers)})
            await tracker.complete("fillers", fillers)
        except Exception as exc:
            logger.error("Filler detection failed: %s", exc)
            await tracker.fail("fillers", str(exc))

    # ===================================================================
    # BLOCK: Emphasis Detection (needs whisper)
    # ===================================================================
    async def block_emphasis():
        try:
            deps = await tracker.wait_for("whisper")
            if tracker.has_error("whisper"):
                await tracker.fail("emphasis", "Whisper failed")
                return
            transcription = deps["whisper"]
            emphasis = await asyncio.to_thread(detect_emphasis, transcription)
            results["emphasis"] = emphasis
            _emit(stream_cb, "emphasis_ready", {"emphasis": emphasis})
            await tracker.complete("emphasis", emphasis)
        except Exception as exc:
            logger.error("Emphasis detection failed: %s", exc)
            await tracker.fail("emphasis", str(exc))

    # ===================================================================
    # BLOCK: Subtitle Generation (needs whisper + emphasis)
    # ===================================================================
    async def block_subtitles():
        try:
            await tracker.wait_for("whisper", "emphasis")
            if tracker.has_error("whisper"):
                await tracker.fail("subtitles", "Whisper failed")
                return
            transcription = tracker.get("whisper", [])
            emphasis_list = tracker.get("emphasis", [])
            if guion:
                # Texto exacto del guion con los tiempos de lo que se oyó.
                transcription = corte_fino.alinear_a_guion(transcription, guion)

            width = video_info.get("width", 1080)
            height = video_info.get("height", 1920)
            emphasis_set = {(e.get("start"), e.get("end")) for e in emphasis_list if "start" in e}

            words_for_subs = []
            for w in transcription:
                words_for_subs.append({
                    "word": w["word"], "start": w["start"], "end": w["end"],
                    "highlight": (w["start"], w["end"]) in emphasis_set,
                })

            ass_path = str(tmp_dir / "subtitles.ass")
            await asyncio.to_thread(generate_ass_subtitles, words_for_subs, opts.get("subtitle_style", "hormozi"),
                                    width, height, ass_path, opts.get("fuente"), opts.get("colores"),
                                    opts.get("palabras_por_pagina"))
            results["subtitles_ass"] = ass_path

            subtitle_groups = []
            for i in range(0, len(words_for_subs), 3):
                group = words_for_subs[i:i+3]
                if group:
                    subtitle_groups.append({
                        "text": " ".join(w["word"] for w in group),
                        "start": group[0]["start"],
                        "end": group[-1]["end"],
                    })
            _emit(stream_cb, "subtitles_ready", {"subtitles": subtitle_groups, "ass_path": ass_path})
            await tracker.complete("subtitles", ass_path)
        except Exception as exc:
            logger.error("Subtitle generation failed: %s", exc)
            await tracker.fail("subtitles", str(exc))

    # ===================================================================
    # BLOCK FACTORY: B-roll fetch (needs gemini, each clip is independent)
    # ===================================================================
    async def block_broll_single(idx, suggestion, broll_dir, total):
        keywords = suggestion.get("keywords", [])
        query = suggestion.get("query", "") or " ".join(keywords)
        if not query:
            return
        out_path = str(broll_dir / f"broll_{idx:02d}.mp4")

        clip_path = await _fetch_broll(query, out_path)
        if not clip_path:
            return

        broll_entry = {
            "path": clip_path,
            "start": suggestion.get("start", 0),
            "end": suggestion.get("end", suggestion.get("start", 0) + 3),
            "query": query,
            "index": idx,
            "source": "ai" if "generate" in str(type(clip_path)) else "stock",
        }
        results["broll_clips"].append(broll_entry)
        _emit(stream_cb, "broll_ready", {"clip": broll_entry, "total": total})

    async def block_broll_launcher():
        """Wait for Gemini, then launch ALL B-roll downloads in parallel."""
        try:
            await tracker.wait_for("gemini")
            if tracker.has_error("gemini"):
                await tracker.complete("broll_all", [])
                return
            analysis = tracker.get("gemini", {})
            suggestions = analysis.get("broll_suggestions", [])[:6]
            if not suggestions:
                await tracker.complete("broll_all", [])
                return

            broll_dir = tmp_dir / "broll"
            broll_dir.mkdir(exist_ok=True)

            # Launch ALL downloads simultaneously
            tasks = [
                block_broll_single(idx, sug, broll_dir, len(suggestions))
                for idx, sug in enumerate(suggestions)
            ]
            await asyncio.gather(*tasks, return_exceptions=True)
            _emit(stream_cb, "progress", {"percent": 50, "message": f"{len(results['broll_clips'])} B-roll descargados"})
            await tracker.complete("broll_all", results["broll_clips"])
        except Exception as exc:
            logger.error("B-roll launcher failed: %s", exc)
            await tracker.complete("broll_all", [])

    # ===================================================================
    # BLOCK FACTORY: SFX generation (independent, all parallel)
    # ===================================================================
    SFX_DESCRIPTIONS = [
        ("whoosh transition", 1.0),
        ("subtle impact hit", 0.8),
        ("soft swoosh", 1.0),
        ("pop notification", 0.5),
    ]

    async def block_sfx_single(idx: int, desc: str, dur: float, sfx_dir: Path, total: int):
        """Each SFX generates independently in parallel."""
        try:
            out_path = str(sfx_dir / f"sfx_{idx:02d}.mp3")
            sfx_path = await asyncio.to_thread(generate_sfx, desc, dur, out_path)
            sfx_entry = {
                "path": sfx_path,
                "description": desc,
                "duration": dur,
                "index": idx,
            }
            results["sfx_clips"].append(sfx_entry)
            _emit(stream_cb, "sfx_ready", {"clip": sfx_entry, "total": total})
        except Exception as exc:
            logger.warning("SFX generation failed for '%s': %s", desc, exc)

    async def block_sfx_launcher():
        """Launch ALL SFX generations in parallel (no dependencies)."""
        sfx_dir = tmp_dir / "sfx"
        sfx_dir.mkdir(exist_ok=True)
        tasks = [
            block_sfx_single(idx, desc, dur, sfx_dir, len(SFX_DESCRIPTIONS))
            for idx, (desc, dur) in enumerate(SFX_DESCRIPTIONS)
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        _emit(stream_cb, "progress", {"percent": 35, "message": f"{len(results['sfx_clips'])} SFX generados"})
        await tracker.complete("sfx_all", results["sfx_clips"])

    # ===================================================================
    # BLOCK: Compute Smart Cuts (needs silences + fillers)
    # ===================================================================
    async def block_compute_cuts():
        try:
            await tracker.wait_for("silences", "fillers")
            silences = tracker.get("silences", [])
            fillers = tracker.get("fillers", [])
            keep_segments = _compute_keep_segments(duration, silences, fillers)
            results["keep_segments"] = keep_segments
            _emit(stream_cb, "cuts_computed", {
                "keep_segments": [{"start": s, "end": e} for s, e in keep_segments],
                "original_duration": duration,
                "clean_duration": sum(e - s for s, e in keep_segments),
                "removed_duration": duration - sum(e - s for s, e in keep_segments),
            })
            await tracker.complete("cuts", keep_segments)
        except Exception as exc:
            logger.error("Cut computation failed: %s", exc)
            await tracker.fail("cuts", str(exc))

    # ===================================================================
    # LAUNCH THE ENTIRE DAG
    # ===================================================================
    _emit(stream_cb, "progress", {"percent": 3, "message": "Lanzando pipeline paralelo..."})

    all_blocks = [
        # Level 0: no dependencies (run immediately)
        block_extract_audio(),   # -> "audio"
        block_gemini(),          # -> "gemini"
        block_sfx_launcher(),    # -> "sfx_all" (no deps, all 4 SFX in parallel)

        # Level 1: depend on audio
        block_whisper(),         # audio -> "whisper"
        block_silences(),        # audio -> "silences"
        block_vad(),             # audio -> "vad"

        # Level 2: depend on whisper
        block_fillers(),         # whisper -> "fillers"
        block_emphasis(),        # whisper -> "emphasis"

        # Level 2b: depend on gemini
        block_broll_launcher(),  # gemini -> "broll_all" (each clip parallel)

        # Level 3: depend on whisper + emphasis
        block_subtitles(),       # whisper + emphasis -> "subtitles"

        # Level 3b: depend on silences + fillers
        block_compute_cuts(),    # silences + fillers -> "cuts"
    ]

    # Run ALL blocks concurrently - the DAG handles ordering via await tracker.wait_for()
    await asyncio.gather(*all_blocks, return_exceptions=True)

    # Clean up temp audio
    audio_path = tracker.get("audio")
    if audio_path:
        try:
            os.remove(audio_path)
        except OSError:
            pass

    elapsed = time.monotonic() - t0
    _emit(stream_cb, "all_ready", {
        "message": f"Todo listo en {elapsed:.1f}s. Revisa y exporta cuando quieras.",
        "elapsed": round(elapsed, 1),
        "stats": {
            "scenes": len(results.get("gemini", {}).get("scenes", []) if results.get("gemini") else []),
            "words": len(results["transcription"]),
            "silences": len(results["silences"]),
            "fillers": len(results["fillers"]),
            "language": results.get("language", "unknown"),
            "broll_clips": len(results["broll_clips"]),
            "sfx_clips": len(results["sfx_clips"]),
            "keep_segments": len(results.get("keep_segments", [])),
            "original_duration": round(duration, 1),
            "clean_duration": round(sum(e - s for s, e in results.get("keep_segments", [])), 1),
        },
        "dag_errors": tracker.errors if tracker.errors else None,
    })

    return results


# ---------------------------------------------------------------------------
# Analyze-Only Pipeline (Fase B: sin B-roll ni SFX)
# ---------------------------------------------------------------------------

async def analyze_video_pipeline(video_path: str, stream_cb: StreamCallback = None) -> dict:
    """
    Analysis-only DAG pipeline. Runs Gemini, Whisper, silence/filler detection,
    emphasis, subtitles, and cut computation — but NOT B-roll or SFX generation.
    Those are deferred to generate_assets() after the user configures via prompt.
    """
    job_id = uuid.uuid4().hex[:8]
    tmp_dir = Path(config.get("temp_dir", "tmp")) / f"prep_{job_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    tracker = TaskTracker()
    _emit(stream_cb, "progress", {"percent": 2, "message": "Iniciando analisis..."})

    video_info = await asyncio.to_thread(get_video_info, video_path)
    duration = video_info.get("duration", 0)
    _emit(stream_cb, "video_info", {"video_info": video_info, "duration": duration})

    results = {
        "video_info": video_info,
        "duration": duration,
        "video_path": video_path,
        "tmp_dir": str(tmp_dir),
        "gemini": None,
        "transcription": [],
        "silences": [],
        "voice_segments": [],
        "fillers": [],
        "emphasis": [],
        "broll_clips": [],
        "sfx_clips": [],
        "subtitles_ass": None,
        "keep_segments": [],
        "language": "auto",
    }

    # --- Reuse the same block definitions from prepare_video ---

    async def block_extract_audio():
        audio_path = str(tmp_dir / "audio.wav")
        try:
            await asyncio.to_thread(extract_audio, video_path, audio_path)
            _emit(stream_cb, "progress", {"percent": 5, "message": "Audio extraido"})
            await tracker.complete("audio", audio_path)
        except Exception as exc:
            logger.error("Audio extraction failed: %s", exc)
            await tracker.fail("audio", str(exc))
            _emit(stream_cb, "error", {"step": "extract_audio", "message": str(exc)})

    async def block_gemini():
        try:
            _emit(stream_cb, "progress", {"percent": 5, "message": "Gemini analizando video..."})
            analysis = await asyncio.to_thread(analyze_video, video_path)
            results["gemini"] = analysis
            _emit(stream_cb, "scenes_detected", {"scenes": analysis.get("scenes", [])})
            _emit(stream_cb, "key_moments_detected", {"key_moments": analysis.get("key_moments", [])})
            _emit(stream_cb, "broll_suggestions", {"suggestions": analysis.get("broll_suggestions", [])})
            await tracker.complete("gemini", analysis)
            _emit(stream_cb, "progress", {"percent": 30, "message": "Gemini completo"})
        except Exception as exc:
            logger.error("Gemini failed: %s", exc)
            await tracker.fail("gemini", str(exc))
            _emit(stream_cb, "error", {"step": "gemini", "message": str(exc)})

    async def block_whisper():
        try:
            await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("whisper", "Audio extraction failed")
                return
            _emit(stream_cb, "progress", {"percent": 8, "message": "Whisper transcribiendo..."})
            whisper_result = await asyncio.to_thread(transcribe, video_path)
            transcription = whisper_result["words"]
            whisper_lang = whisper_result.get("language", "auto")
            results["transcription"] = transcription
            results["language"] = whisper_lang
            _emit(stream_cb, "language_detected", {"language": whisper_lang})
            try:
                corrected = await asyncio.to_thread(correct_transcription, transcription)
                results["transcription"] = corrected
                transcription = corrected
                _emit(stream_cb, "transcription_corrected", {"word_count": len(corrected)})
            except Exception as exc:
                logger.warning("Transcription correction failed: %s", exc)
            _emit(stream_cb, "transcription_ready", {"words": transcription, "word_count": len(transcription)})
            await tracker.complete("whisper", transcription)
            _emit(stream_cb, "progress", {"percent": 40, "message": "Transcripcion lista"})
        except Exception as exc:
            logger.error("Whisper failed: %s", exc)
            await tracker.fail("whisper", str(exc))
            _emit(stream_cb, "error", {"step": "whisper", "message": str(exc)})

    async def block_silences():
        try:
            deps = await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("silences", "Audio extraction failed")
                return
            audio_path = deps["audio"]
            sils = await asyncio.to_thread(detect_silences, audio_path, 500, -40)
            silence_dicts = [{"start": s[0]/1000.0, "end": s[1]/1000.0, "type": "silence"} for s in sils]
            results["silences"] = silence_dicts
            _emit(stream_cb, "silences_detected", {"silences": silence_dicts, "count": len(silence_dicts)})
            await tracker.complete("silences", silence_dicts)
        except Exception as exc:
            logger.error("Silence detection failed: %s", exc)
            await tracker.fail("silences", str(exc))

    async def block_vad():
        try:
            deps = await tracker.wait_for("audio")
            if tracker.has_error("audio"):
                await tracker.fail("vad", "Audio extraction failed")
                return
            audio_path = deps["audio"]
            vsegs = await asyncio.to_thread(detect_voice_segments, audio_path)
            results["voice_segments"] = vsegs
            await tracker.complete("vad", vsegs)
        except Exception as exc:
            logger.error("VAD failed: %s", exc)
            await tracker.fail("vad", str(exc))

    async def block_fillers():
        try:
            deps = await tracker.wait_for("whisper")
            if tracker.has_error("whisper"):
                await tracker.fail("fillers", "Whisper failed")
                return
            lang = results.get("language", "auto")
            fillers = await asyncio.to_thread(_detect_fillers_contextual, deps["whisper"], lang)
            results["fillers"] = fillers
            _emit(stream_cb, "fillers_detected", {"fillers": fillers, "count": len(fillers)})
            await tracker.complete("fillers", fillers)
        except Exception as exc:
            logger.error("Filler detection failed: %s", exc)
            await tracker.fail("fillers", str(exc))

    async def block_emphasis():
        try:
            deps = await tracker.wait_for("whisper")
            if tracker.has_error("whisper"):
                await tracker.fail("emphasis", "Whisper failed")
                return
            emphasis = await asyncio.to_thread(detect_emphasis, deps["whisper"])
            results["emphasis"] = emphasis
            _emit(stream_cb, "emphasis_ready", {"emphasis": emphasis})
            await tracker.complete("emphasis", emphasis)
        except Exception as exc:
            logger.error("Emphasis detection failed: %s", exc)
            await tracker.fail("emphasis", str(exc))

    async def block_subtitles():
        try:
            await tracker.wait_for("whisper", "emphasis")
            if tracker.has_error("whisper"):
                await tracker.fail("subtitles", "Whisper failed")
                return
            transcription = tracker.get("whisper", [])
            emphasis_list = tracker.get("emphasis", [])
            width = video_info.get("width", 1080)
            height = video_info.get("height", 1920)
            emphasis_set = {(e.get("start"), e.get("end")) for e in emphasis_list if "start" in e}
            words_for_subs = [
                {"word": w["word"], "start": w["start"], "end": w["end"],
                 "highlight": (w["start"], w["end"]) in emphasis_set}
                for w in transcription
            ]
            ass_path = str(tmp_dir / "subtitles.ass")
            await asyncio.to_thread(generate_ass_subtitles, words_for_subs, "hormozi", width, height, ass_path)
            results["subtitles_ass"] = ass_path
            subtitle_groups = []
            for i in range(0, len(words_for_subs), 3):
                group = words_for_subs[i:i+3]
                if group:
                    subtitle_groups.append({
                        "text": " ".join(w["word"] for w in group),
                        "start": group[0]["start"], "end": group[-1]["end"],
                    })
            _emit(stream_cb, "subtitles_ready", {"subtitles": subtitle_groups, "ass_path": ass_path})
            await tracker.complete("subtitles", ass_path)
        except Exception as exc:
            logger.error("Subtitle generation failed: %s", exc)
            await tracker.fail("subtitles", str(exc))

    async def block_compute_cuts():
        try:
            await tracker.wait_for("silences", "fillers")
            silences = tracker.get("silences", [])
            fillers = tracker.get("fillers", [])
            keep_segments = _compute_keep_segments(duration, silences, fillers)
            results["keep_segments"] = keep_segments
            _emit(stream_cb, "cuts_computed", {
                "keep_segments": [{"start": s, "end": e} for s, e in keep_segments],
                "original_duration": duration,
                "clean_duration": sum(e - s for s, e in keep_segments),
                "removed_duration": duration - sum(e - s for s, e in keep_segments),
            })
            await tracker.complete("cuts", keep_segments)
        except Exception as exc:
            logger.error("Cut computation failed: %s", exc)
            await tracker.fail("cuts", str(exc))

    # Launch analysis DAG (NO B-roll, NO SFX)
    all_blocks = [
        block_extract_audio(),
        block_gemini(),
        block_whisper(),
        block_silences(),
        block_vad(),
        block_fillers(),
        block_emphasis(),
        block_subtitles(),
        block_compute_cuts(),
    ]
    await asyncio.gather(*all_blocks, return_exceptions=True)

    # Cleanup temp audio
    audio_path = tracker.get("audio")
    if audio_path:
        try:
            os.remove(audio_path)
        except OSError:
            pass

    elapsed = time.monotonic() - t0
    _emit(stream_cb, "all_ready", {
        "message": f"Analisis completo en {elapsed:.1f}s. Configura y exporta.",
        "elapsed": round(elapsed, 1),
        "stats": {
            "scenes": len((results.get("gemini") or {}).get("scenes", [])),
            "words": len(results["transcription"]),
            "silences": len(results["silences"]),
            "fillers": len(results["fillers"]),
            "language": results.get("language", "unknown"),
            "keep_segments": len(results.get("keep_segments", [])),
            "original_duration": round(duration, 1),
            "clean_duration": round(sum(e - s for s, e in results.get("keep_segments", [])), 1),
        },
        "dag_errors": tracker.errors if tracker.errors else None,
    })

    return results


# ---------------------------------------------------------------------------
# Generate Assets (B-roll + SFX, after user prompt)
# ---------------------------------------------------------------------------

async def generate_assets(
    prepared: dict,
    edit_plan: dict,
    stream_cb: StreamCallback = None,
) -> dict:
    """
    Generate B-roll and SFX assets based on the user's edit plan.
    Called AFTER analyze_video_pipeline and /interpret.
    Modifies the prepared dict in-place and returns it.
    """
    tmp_dir = Path(prepared["tmp_dir"])
    tracker = TaskTracker()
    t0 = time.monotonic()

    _emit(stream_cb, "progress", {"percent": 5, "message": "Generando assets..."})

    # --- B-roll generation ---
    broll_queries = edit_plan.get("broll_queries", [])
    enable_broll = edit_plan.get("enable_broll", True)

    async def gen_broll_single(idx, query_info, broll_dir, total):
        query = query_info if isinstance(query_info, str) else query_info.get("query", "")
        start = query_info.get("start", idx * 3) if isinstance(query_info, dict) else idx * 3
        end = query_info.get("end", start + 3) if isinstance(query_info, dict) else start + 3
        if not query:
            return
        out_path = str(broll_dir / f"broll_{idx:02d}.mp4")
        clip_path = await _fetch_broll(query, out_path)
        if not clip_path:
            return
        broll_entry = {
            "path": clip_path, "start": start, "end": end,
            "query": query, "index": idx,
        }
        prepared["broll_clips"].append(broll_entry)
        _emit(stream_cb, "broll_ready", {"clip": broll_entry, "total": total})

    if enable_broll and broll_queries:
        broll_dir = tmp_dir / "broll"
        broll_dir.mkdir(exist_ok=True)
        tasks = [gen_broll_single(i, q, broll_dir, len(broll_queries)) for i, q in enumerate(broll_queries)]
        await asyncio.gather(*tasks, return_exceptions=True)
        _emit(stream_cb, "progress", {"percent": 60, "message": f"{len(prepared['broll_clips'])} B-roll generados"})

    # --- SFX generation ---
    sfx_descriptions = edit_plan.get("sfx_descriptions", [])
    enable_sfx = edit_plan.get("enable_sfx", True)

    async def gen_sfx_single(idx, desc_info, sfx_dir, total):
        if isinstance(desc_info, str):
            desc, dur = desc_info, 1.0
        else:
            desc = desc_info.get("description", "whoosh")
            dur = desc_info.get("duration", 1.0)
        out_path = str(sfx_dir / f"sfx_{idx:02d}.mp3")
        try:
            sfx_path = await asyncio.to_thread(generate_sfx, desc, dur, out_path)
            sfx_entry = {
                "path": sfx_path, "description": desc,
                "duration": dur, "index": idx,
                "timestamp": desc_info.get("timestamp", (idx / max(total, 1)) * prepared["duration"]) if isinstance(desc_info, dict) else (idx / max(total, 1)) * prepared["duration"],
            }
            prepared["sfx_clips"].append(sfx_entry)
            _emit(stream_cb, "sfx_ready", {"clip": sfx_entry, "total": total})
        except Exception as exc:
            logger.warning("SFX generation failed for '%s': %s", desc, exc)

    if enable_sfx and sfx_descriptions:
        sfx_dir = tmp_dir / "sfx"
        sfx_dir.mkdir(exist_ok=True)
        tasks = [gen_sfx_single(i, d, sfx_dir, len(sfx_descriptions)) for i, d in enumerate(sfx_descriptions)]
        await asyncio.gather(*tasks, return_exceptions=True)
        _emit(stream_cb, "progress", {"percent": 90, "message": f"{len(prepared['sfx_clips'])} SFX generados"})

    elapsed = time.monotonic() - t0
    _emit(stream_cb, "assets_ready", {
        "message": f"Assets generados en {elapsed:.1f}s",
        "broll_count": len(prepared["broll_clips"]),
        "sfx_count": len(prepared["sfx_clips"]),
        "elapsed": round(elapsed, 1),
    })

    return prepared


# ---------------------------------------------------------------------------
# Export Pipeline
# ---------------------------------------------------------------------------

async def export_video(
    prepared: dict,
    options: Optional[dict] = None,
    stream_cb: StreamCallback = None,
) -> str:
    """
    Export the final video using a single FFmpeg pass.
    Falls back to legacy sequential export if single-pass fails.
    """
    opts = options or {}
    video_path = prepared["video_path"]
    tmp_dir = Path(prepared["tmp_dir"])
    final_path = str(tmp_dir / "final.mp4")

    keep_segments = prepared.get("keep_segments", [])
    duration = prepared["duration"]

    # Skip trivial segments (entire video = no cuts needed)
    if keep_segments and len(keep_segments) == 1:
        s, e = keep_segments[0]
        if abs(s) < 0.1 and abs(e - duration) < 0.1:
            keep_segments = []

    broll_clips = prepared.get("broll_clips", []) if not opts.get("skip_broll") else []
    sfx_clips = prepared.get("sfx_clips", []) if not opts.get("skip_sfx") else []
    ass_path = prepared.get("subtitles_ass") if not opts.get("skip_subtitles") else None
    if ass_path and keep_segments and Path(ass_path).is_file():
        # Los subtítulos están en tiempos del original: se pasan a la línea de tiempo ya cortada.
        ass_path = remapear_ass(ass_path, keep_segments, str(tmp_dir / "subtitles.cortado.ass"))
    color_grade = opts.get("color_grade", "dopamine")
    quality = opts.get("quality", "high")

    # Assign timestamps to SFX if not already set
    for idx, sfx in enumerate(sfx_clips):
        if "timestamp" not in sfx:
            sfx["timestamp"] = (idx / max(len(sfx_clips), 1)) * duration

    t0 = time.monotonic()
    _emit(stream_cb, "export_progress", {"percent": 10, "message": "Preparando export single-pass...", "step": 1, "total": 3})

    try:
        _emit(stream_cb, "export_progress", {"percent": 30, "message": "Exportando (single-pass FFmpeg)...", "step": 2, "total": 3})
        await asyncio.to_thread(
            export_single_pass,
            video_path,
            keep_segments,
            color_grade,
            broll_clips,
            ass_path,
            sfx_clips,
            quality,
            final_path,
        )
        _emit(stream_cb, "export_progress", {"percent": 100, "message": "Export completado!", "step": 3, "total": 3})
    except Exception as exc:
        logger.warning("Single-pass export failed (%s), falling back to legacy...", exc)
        _emit(stream_cb, "export_progress", {"percent": 30, "message": "Fallback: export secuencial...", "step": 2, "total": 3})
        final_path = await _export_video_legacy(prepared, options, stream_cb)

    elapsed = time.monotonic() - t0
    _emit(stream_cb, "export_complete", {
        "path": final_path,
        "elapsed": round(elapsed, 1),
        "message": f"Exportado en {elapsed:.1f}s",
    })

    return final_path


async def _export_video_legacy(
    prepared: dict,
    options: Optional[dict] = None,
    stream_cb: StreamCallback = None,
) -> str:
    """Legacy sequential FFmpeg export (fallback)."""
    opts = options or {}
    video_path = prepared["video_path"]
    tmp_dir = Path(prepared["tmp_dir"])
    render_dir = tmp_dir / "render"
    render_dir.mkdir(parents=True, exist_ok=True)

    duration = prepared["duration"]
    keep_segments = prepared.get("keep_segments", [])

    total_steps = 6
    step = 0

    def _step(msg):
        nonlocal step
        step += 1
        pct = int((step / total_steps) * 100)
        _emit(stream_cb, "export_progress", {"percent": pct, "message": msg, "step": step, "total": total_steps})

    # Step 1: Smart cut
    _step("Cortando silencios y muletillas...")
    if keep_segments and not (len(keep_segments) == 1 and abs(keep_segments[0][0]) < 0.1 and abs(keep_segments[0][1] - duration) < 0.1):
        cut_dir = render_dir / "cuts"
        cut_dir.mkdir(exist_ok=True)

        async def cut_one(idx, start, end):
            seg_out = str(cut_dir / f"seg_{idx:04d}.mp4")
            try:
                await asyncio.to_thread(cut_clip, video_path, start, end, seg_out)
                return seg_out
            except Exception as exc:
                logger.error("Cut segment %d failed: %s", idx, exc)
                return None

        cut_tasks = [cut_one(i, s, e) for i, (s, e) in enumerate(keep_segments)]
        cut_results = await asyncio.gather(*cut_tasks)
        seg_paths = [p for p in cut_results if p]

        if seg_paths:
            clean_path = str(render_dir / "01_clean.mp4")
            if len(seg_paths) == 1:
                shutil.copy2(seg_paths[0], clean_path)
            else:
                await asyncio.to_thread(concat_clips, seg_paths, clean_path)
            current = clean_path
        else:
            current = video_path
    else:
        current = video_path

    # Step 2: Color grade
    color = opts.get("color_grade", "dopamine")
    if color:
        _step(f"Aplicando color grade: {color}...")
        graded = str(render_dir / "02_graded.mp4")
        try:
            await asyncio.to_thread(apply_color_grade, current, graded, color)
            current = graded
        except Exception as exc:
            logger.error("Color grade failed: %s", exc)
    else:
        _step("Sin color grade.")

    # Step 3: Overlay B-roll
    broll_clips = prepared.get("broll_clips", [])
    if broll_clips and not opts.get("skip_broll"):
        _step(f"Insertando {len(broll_clips)} B-roll clips...")
        for idx, broll in enumerate(broll_clips):
            bp = broll.get("path")
            if not bp or not Path(bp).is_file():
                continue
            out = str(render_dir / f"03_broll_{idx:02d}.mp4")
            try:
                bstart = broll.get("start", 0)
                bdur = broll.get("end", bstart + 3) - bstart
                await asyncio.to_thread(overlay_broll, current, bp, out, bstart, bdur)
                current = out
            except Exception as exc:
                logger.warning("B-roll overlay %d failed: %s", idx, exc)
    else:
        _step("Sin B-roll.")

    # Step 4: Burn subtitles
    ass_path = prepared.get("subtitles_ass")
    if ass_path and Path(ass_path).is_file() and not opts.get("skip_subtitles"):
        if keep_segments:
            ass_path = remapear_ass(ass_path, keep_segments, str(render_dir / "subtitles.cortado.ass"))
        _step("Quemando subtitulos...")
        subs_out = str(render_dir / "04_subtitled.mp4")
        try:
            await asyncio.to_thread(burn_subtitles, current, ass_path, subs_out)
            current = subs_out
        except Exception as exc:
            logger.error("Subtitle burn failed: %s", exc)
    else:
        _step("Sin subtitulos.")

    # Step 5: Mix SFX
    sfx_clips = prepared.get("sfx_clips", [])
    if sfx_clips and not opts.get("skip_sfx"):
        _step(f"Mezclando {len(sfx_clips)} SFX...")
        for idx, sfx_clip in enumerate(sfx_clips):
            sp = sfx_clip.get("path")
            if not sp or not Path(sp).is_file():
                continue
            out = str(render_dir / f"05_sfx_{idx:02d}.mp4")
            try:
                t = (idx / max(len(sfx_clips), 1)) * prepared.get("duration", 30)
                await asyncio.to_thread(add_sfx, current, sp, out, t)
                current = out
            except Exception as exc:
                logger.warning("SFX %d failed: %s", idx, exc)
    else:
        _step("Sin SFX.")

    # Step 6: Final export
    _step("Exportando video final...")
    quality = opts.get("quality", "high")
    final_path = str(tmp_dir / "final.mp4")
    try:
        await asyncio.to_thread(export_final, current, final_path, quality)
    except Exception as exc:
        logger.error("Export failed: %s", exc)
        final_path = current

    return final_path


# =========================================================================
# Legacy compatibility
# =========================================================================

async def analyze_only(video_path, progress_cb=None):
    def adapter(event, data):
        if progress_cb and event == "progress":
            progress_cb(data.get("percent", 0), data.get("message", ""), data)
        elif progress_cb and event == "all_ready":
            progress_cb(100, "Analysis complete", {"analysis": data})
    result = await prepare_video(video_path, stream_cb=adapter)
    return result


async def process_video(video_path, instructions="", options=None, progress_cb=None):
    def adapter(event, data):
        if progress_cb:
            if event == "progress":
                progress_cb(data.get("percent", 0), data.get("message", ""), data)
            elif event == "all_ready":
                progress_cb(85, "Preparacion completa, exportando...", data)
            elif event == "export_progress":
                progress_cb(85 + data.get("percent", 0) * 0.15, data.get("message", ""), data)
            elif event == "export_complete":
                progress_cb(100, "Done!", data)
    prepared = await prepare_video(video_path, stream_cb=adapter)
    final = await export_video(prepared, options=options, stream_cb=adapter)
    return final


async def process_video_simple(video_path, progress_cb=None):
    return await process_video(video_path, options={"color_grade": "dopamine", "subtitle_style": "hormozi"}, progress_cb=progress_cb)


async def apply_cuts(video_path, analysis, options=None, progress_cb=None):
    def adapter(event, data):
        if progress_cb:
            if event == "export_progress":
                progress_cb(data.get("percent", 0), data.get("message", ""), data)
            elif event == "export_complete":
                progress_cb(100, "Done!", data)
    return await export_video(analysis, options=options, stream_cb=adapter)
