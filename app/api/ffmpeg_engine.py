"""
FFmpeg Video Editing Engine
===========================
Handles all video editing operations through FFmpeg/FFprobe subprocess calls.
Designed for short-form vertical video editing pipelines.
"""

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

from .config import FFMPEG, FFPROBE

# Quality constants for intermediate operations (used in legacy pipeline)
_INTERMEDIATE_PRESET = "medium"
_INTERMEDIATE_CRF = "17"


def _normalize_path(path: str) -> str:
    """Normalize a file path for cross-platform compatibility."""
    return str(Path(path).resolve())


def _run_command(cmd: list[str], description: str = "FFmpeg command") -> subprocess.CompletedProcess:
    """Run a subprocess command with standardized error handling and logging."""
    cmd_str = " ".join(cmd)
    logger.info("Running %s: %s", description, cmd_str)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )
        logger.debug("%s completed successfully.", description)
        return result
    except FileNotFoundError:
        logger.error(
            "%s failed: executable not found. Ensure FFmpeg is installed and on PATH.",
            description,
        )
        raise RuntimeError(
            f"{description} failed: FFmpeg/FFprobe executable not found. "
            "Install FFmpeg and make sure it is available on your system PATH."
        )
    except subprocess.CalledProcessError as exc:
        logger.error(
            "%s failed (exit %d).\nstdout: %s\nstderr: %s",
            description,
            exc.returncode,
            exc.stdout,
            exc.stderr,
        )
        raise RuntimeError(f"{description} failed: {exc.stderr.strip()}") from exc


# ---------------------------------------------------------------------------
# 1. Probe / Info
# ---------------------------------------------------------------------------

def get_video_info(video_path: str) -> dict:
    """Return duration, resolution, fps, and codec information for a video file.

    Returns a dict with keys:
        duration (float), width (int), height (int), fps (float),
        video_codec (str), audio_codec (str | None), file_size (int)
    """
    video_path = _normalize_path(video_path)

    cmd = [
        FFPROBE,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path,
    ]

    result = _run_command(cmd, description="ffprobe get_video_info")
    probe = json.loads(result.stdout)

    video_stream = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    audio_stream = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "audio"),
        None,
    )

    if video_stream is None:
        raise RuntimeError(f"No video stream found in {video_path}")

    # Parse frame rate from ratio string like "30/1"
    fps_parts = video_stream.get("r_frame_rate", "30/1").split("/")
    fps = float(fps_parts[0]) / float(fps_parts[1]) if len(fps_parts) == 2 else float(fps_parts[0])

    fmt = probe.get("format", {})

    return {
        "duration": float(fmt.get("duration", video_stream.get("duration", 0))),
        "width": int(video_stream.get("width", 0)),
        "height": int(video_stream.get("height", 0)),
        "fps": round(fps, 3),
        "video_codec": video_stream.get("codec_name", "unknown"),
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "file_size": int(fmt.get("size", 0)),
    }


# ---------------------------------------------------------------------------
# 2. Cut / Trim
# ---------------------------------------------------------------------------

def cut_clip(
    input_path: str,
    start: float,
    end: float,
    output_path: str,
) -> str:
    """Cut a segment from *start* to *end* (seconds) and write to *output_path*.

    Uses input-seeking (-ss before -i) for speed, then trims with -t for accuracy.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)
    duration = end - start

    if duration <= 0:
        raise ValueError(f"Invalid cut range: start={start}, end={end}")

    cmd = [
        FFMPEG, "-y",
        "-ss", str(start),
        "-i", input_path,
        "-t", str(duration),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        output_path,
    ]

    _run_command(cmd, description="cut_clip")
    logger.info("Cut clip saved to %s (%.2fs - %.2fs)", output_path, start, end)
    return output_path


# ---------------------------------------------------------------------------
# 3. Concatenation
# ---------------------------------------------------------------------------

def concat_clips(clip_paths: list[str], output_path: str) -> str:
    """Concatenate multiple video clips in order using the demuxer concat protocol.

    All clips should share the same codec / resolution / fps for a lossless concat.
    If they differ the function falls back to re-encoding.
    Returns the resolved output path.
    """
    if not clip_paths:
        raise ValueError("No clips provided for concatenation.")

    clip_paths = [_normalize_path(p) for p in clip_paths]
    output_path = _normalize_path(output_path)

    # Write a temporary concat list file
    concat_file = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8",
    )
    try:
        for p in clip_paths:
            # Escape single quotes for the concat demuxer
            safe = p.replace("'", "'\\''")
            concat_file.write(f"file '{safe}'\n")
        concat_file.close()

        cmd = [
            FFMPEG, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_file.name,
            "-c", "copy",
            output_path,
        ]

        _run_command(cmd, description="concat_clips")
        logger.info("Concatenated %d clips into %s", len(clip_paths), output_path)
    finally:
        os.unlink(concat_file.name)

    return output_path


# ---------------------------------------------------------------------------
# 4. Zoom (Ken Burns / Punch-in)
# ---------------------------------------------------------------------------

def add_zoom_effect(
    input_path: str,
    output_path: str,
    start_time: float,
    duration: float,
    zoom_factor: float = 1.3,
) -> str:
    """Apply a smooth punch-in zoom starting at *start_time* for *duration* seconds.

    The zoom ramps from 1.0x to *zoom_factor* linearly over the given duration,
    keeping the center of the frame as the focal point.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    w, h, fps = info["width"], info["height"], info["fps"]

    start_frame = int(start_time * fps)
    dur_frames = int(duration * fps)
    end_frame = start_frame + dur_frames

    # zoompan expression: ramp zoom from 1 to zoom_factor during the window,
    # hold 1x outside the window.
    zoom_expr = (
        f"if(between(on,{start_frame},{end_frame}),"
        f"1+({zoom_factor}-1)*(on-{start_frame})/{dur_frames},"
        f"1)"
    )

    filter_complex = (
        f"zoompan=z='{zoom_expr}'"
        f":x='iw/2-(iw/zoom/2)'"
        f":y='ih/2-(ih/zoom/2)'"
        f":d=1:s={w}x{h}:fps={fps}"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", filter_complex,
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="add_zoom_effect")
    logger.info("Zoom effect applied to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 5. Shake Effect
# ---------------------------------------------------------------------------

def add_shake_effect(
    input_path: str,
    output_path: str,
    intensity: int = 5,
) -> str:
    """Add a subtle random shake/vibration effect to the entire video.

    *intensity* controls the maximum pixel displacement (default 5).
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    w, h = info["width"], info["height"]

    # Crop a slightly larger region with a random offset each frame, then
    # scale back to original size to simulate shake.
    pad_w = w + intensity * 2
    pad_h = h + intensity * 2

    filter_complex = (
        f"pad={pad_w}:{pad_h}:{intensity}:{intensity}:black,"
        f"crop={w}:{h}"
        f":'if(eq(mod(n,2),0),{intensity}+random(1)*{intensity},{intensity}-random(2)*{intensity})'"
        f":'if(eq(mod(n,3),0),{intensity}+random(3)*{intensity},{intensity}-random(4)*{intensity})'"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", filter_complex,
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="add_shake_effect")
    logger.info("Shake effect (intensity=%d) applied to %s", intensity, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 6. Color Grading
# ---------------------------------------------------------------------------

_COLOR_STYLES: dict[str, str] = {
    "dopamine": "eq=contrast=1.3:brightness=0.05:saturation=1.6,curves=m='0/0 0.25/0.20 0.5/0.55 0.75/0.85 1/1'",
    "cinematic": "eq=contrast=1.2:brightness=-0.03:saturation=0.85,colortemperature=temperature=5500",
    "warm": "eq=contrast=1.1:brightness=0.02:saturation=1.2,colortemperature=temperature=6500",
    "cool": "eq=contrast=1.15:brightness=0.0:saturation=1.1,colortemperature=temperature=4500",
    "bw": "eq=contrast=1.4:brightness=0.0:saturation=0.0",
}


def apply_color_grade(
    input_path: str,
    output_path: str,
    style: str = "dopamine",
) -> str:
    """Apply a color-grading preset to the video.

    Available styles: dopamine (default), cinematic, warm, cool, bw.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    vf = _COLOR_STYLES.get(style)
    if vf is None:
        available = ", ".join(_COLOR_STYLES.keys())
        raise ValueError(f"Unknown color-grade style '{style}'. Available: {available}")

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description=f"apply_color_grade ({style})")
    logger.info("Color grade '%s' applied to %s", style, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 7. Word-by-Word Animated Subtitles (Hormozi style)
# ---------------------------------------------------------------------------

def _escape_drawtext(text: str) -> str:
    """Escape special characters for FFmpeg drawtext filter."""
    # Order matters: backslash first, then the rest
    for ch in ("\\", "'", ":", "%"):
        text = text.replace(ch, f"\\{ch}")
    return text


def add_subtitle_word(
    input_path: str,
    output_path: str,
    words_data: list[dict],
) -> str:
    """Burn animated word-by-word subtitles onto the video.

    *words_data* is a list of dicts, each with:
        word (str) - the word to display
        start (float) - start timestamp in seconds
        end (float) - end timestamp in seconds
        highlight (bool) - if True the word is yellow and larger

    Highlighted words render in yellow at 1.3x font size; others in white.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    if not words_data:
        raise ValueError("words_data must be a non-empty list.")

    info = get_video_info(input_path)
    base_fontsize = max(int(info["width"] * 0.06), 28)
    highlight_fontsize = int(base_fontsize * 1.3)

    drawtext_filters: list[str] = []
    for entry in words_data:
        word = _escape_drawtext(entry["word"])
        start = entry["start"]
        end = entry["end"]
        is_highlight = entry.get("highlight", False)

        fontsize = highlight_fontsize if is_highlight else base_fontsize
        fontcolor = "yellow" if is_highlight else "white"

        dt = (
            f"drawtext="
            f"text='{word}':"
            f"fontsize={fontsize}:"
            f"fontcolor={fontcolor}:"
            f"borderw=3:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.78:"
            f"enable='between(t,{start},{end})'"
        )
        drawtext_filters.append(dt)

    vf = ",".join(drawtext_filters)

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="add_subtitle_word")
    logger.info("Burned %d subtitle words onto %s", len(words_data), output_path)
    return output_path


# ---------------------------------------------------------------------------
# 8. B-Roll Overlay
# ---------------------------------------------------------------------------

def overlay_broll(
    main_video: str,
    broll_path: str,
    output_path: str,
    start_time: float,
    duration: float,
) -> str:
    """Overlay a b-roll clip on top of the main video starting at *start_time*.

    The b-roll is scaled to match the main video dimensions and fades in/out
    over 0.3 seconds at its boundaries.
    Returns the resolved output path.
    """
    main_video = _normalize_path(main_video)
    broll_path = _normalize_path(broll_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(main_video)
    w, h = info["width"], info["height"]
    fade_dur = 0.3
    end_time = start_time + duration

    filter_complex = (
        f"[1:v]scale={w}:{h},setpts=PTS-STARTPTS,"
        f"fade=t=in:st=0:d={fade_dur},"
        f"fade=t=out:st={duration - fade_dur}:d={fade_dur}[broll];"
        f"[0:v][broll]overlay=0:0:"
        f"enable='between(t,{start_time},{end_time})'[vout]"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", main_video,
        "-i", broll_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        "-shortest",
        output_path,
    ]

    _run_command(cmd, description="overlay_broll")
    logger.info("B-roll overlaid on %s at %.2fs for %.2fs", output_path, start_time, duration)
    return output_path


# ---------------------------------------------------------------------------
# 9. Background Audio Mix
# ---------------------------------------------------------------------------

def add_audio_track(
    video_path: str,
    audio_path: str,
    output_path: str,
    volume: float = 0.3,
) -> str:
    """Mix a background audio track into the video at the given *volume* level.

    The original audio (voice) is kept at full volume. The background track is
    looped if shorter than the video and trimmed if longer.
    Returns the resolved output path.
    """
    video_path = _normalize_path(video_path)
    audio_path = _normalize_path(audio_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(video_path)
    duration = info["duration"]

    filter_complex = (
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{duration},"
        f"volume={volume}[bg];"
        f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", video_path,
        "-i", audio_path,
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]

    _run_command(cmd, description="add_audio_track")
    logger.info("Background audio mixed into %s at volume=%.2f", output_path, volume)
    return output_path


# ---------------------------------------------------------------------------
# 10. Sound Effect at Timestamp
# ---------------------------------------------------------------------------

def add_sfx(
    video_path: str,
    sfx_path: str,
    output_path: str,
    timestamp: float,
) -> str:
    """Insert a sound effect at a specific *timestamp* (seconds) in the video.

    The SFX is mixed on top of the existing audio without replacing it.
    Returns the resolved output path.
    """
    video_path = _normalize_path(video_path)
    sfx_path = _normalize_path(sfx_path)
    output_path = _normalize_path(output_path)

    filter_complex = (
        f"[1:a]adelay={int(timestamp * 1000)}|{int(timestamp * 1000)}[sfx];"
        f"[0:a][sfx]amix=inputs=2:duration=first:dropout_transition=0[aout]"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", video_path,
        "-i", sfx_path,
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]

    _run_command(cmd, description="add_sfx")
    logger.info("SFX added at %.2fs in %s", timestamp, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 11. Convert to Vertical (9:16) with Smart Center
# ---------------------------------------------------------------------------

def convert_to_vertical(
    input_path: str,
    output_path: str,
) -> str:
    """Crop a landscape/square video to 9:16 portrait using center detection.

    Uses FFmpeg's cropdetect-aware center crop: the output is 9:16 at the
    original height (or scaled if needed), anchored to the horizontal center.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    src_w, src_h = info["width"], info["height"]

    # Target 9:16 aspect ratio
    target_w = int(src_h * 9 / 16)
    target_h = src_h

    # If the source is narrower than 9:16, scale to fit width instead
    if target_w > src_w:
        target_w = src_w
        target_h = int(src_w * 16 / 9)

    # Ensure even dimensions (required by many codecs)
    target_w = target_w - (target_w % 2)
    target_h = target_h - (target_h % 2)

    vf = f"crop={target_w}:{target_h}:(iw-{target_w})/2:(ih-{target_h})/2"

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", _INTERMEDIATE_PRESET, "-crf", _INTERMEDIATE_CRF,
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="convert_to_vertical")
    logger.info("Converted to vertical %dx%d: %s", target_w, target_h, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 12. Final Export
# ---------------------------------------------------------------------------

_QUALITY_PRESETS: dict[str, dict] = {
    "high": {
        "crf": "17",
        "preset": "slow",
        "maxrate": "12M",
        "bufsize": "24M",
        "audio_bitrate": "256k",
    },
    "medium": {
        "crf": "23",
        "preset": "medium",
        "maxrate": "6M",
        "bufsize": "12M",
        "audio_bitrate": "192k",
    },
    "low": {
        "crf": "28",
        "preset": "fast",
        "maxrate": "3M",
        "bufsize": "6M",
        "audio_bitrate": "128k",
    },
}


def export_final(
    input_path: str,
    output_path: str,
    quality: str = "high",
) -> str:
    """Export the final video with optimized encoding settings.

    Quality presets: high, medium, low.
    Uses H.264 + AAC in an MP4 container with faststart for web playback.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    preset = _QUALITY_PRESETS.get(quality)
    if preset is None:
        available = ", ".join(_QUALITY_PRESETS.keys())
        raise ValueError(f"Unknown quality '{quality}'. Available: {available}")

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-c:v", "libx264",
        "-preset", preset["preset"],
        "-crf", preset["crf"],
        "-maxrate", preset["maxrate"],
        "-bufsize", preset["bufsize"],
        "-profile:v", "high",
        "-level", "4.2",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", preset["audio_bitrate"],
        "-ar", "48000",
        "-movflags", "+faststart",
        output_path,
    ]

    _run_command(cmd, description=f"export_final ({quality})")
    logger.info("Final export (%s quality) saved to %s", quality, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 13. Single-Pass Export (all operations in one FFmpeg command)
# ---------------------------------------------------------------------------

def _remap_timestamp(original_ts: float, keep_segments: list[tuple[float, float]]) -> float | None:
    """Map a timestamp from the original video to its position in the cut timeline.

    Returns the new timestamp, or None if the original timestamp falls inside
    a removed region.
    """
    elapsed = 0.0
    for seg_start, seg_end in keep_segments:
        if seg_start <= original_ts <= seg_end:
            return elapsed + (original_ts - seg_start)
        elapsed += seg_end - seg_start
    return None


def _build_filter_complex(
    keep_segments: list[tuple[float, float]],
    color_grade: str | None,
    broll_clips: list[dict],
    ass_path: str | None,
    sfx_clips: list[dict],
    video_width: int,
    video_height: int,
) -> tuple[str, int]:
    """Build a single FFmpeg filter_complex string.

    Returns (filter_string, num_extra_inputs) where num_extra_inputs is
    the count of B-roll + SFX input files (added after the main video input).
    """
    vparts: list[str] = []
    aparts: list[str] = []
    input_idx = 1  # 0 = main video

    # --- Video trim + concat (with audio crossfade at cut points) ---
    _FADE_DUR = 0.05  # 50ms fade to eliminate pops/clicks
    _MIN_SEG_FOR_FADE = 0.15  # segments shorter than this skip fading

    if keep_segments and len(keep_segments) > 1:
        trim_parts = []
        for i, (s, e) in enumerate(keep_segments):
            seg_dur = e - s
            label = f"vs{i}"
            alabel = f"as{i}"
            vparts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[{label}]")
            # Add audio fade-in/out to smooth cut boundaries
            if seg_dur >= _MIN_SEG_FOR_FADE:
                fade_out_start = max(seg_dur - _FADE_DUR, 0)
                aparts.append(
                    f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS,"
                    f"afade=t=in:d={_FADE_DUR},afade=t=out:st={fade_out_start}:d={_FADE_DUR}[{alabel}]"
                )
            else:
                aparts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[{alabel}]")
            trim_parts.append((label, alabel))
        n = len(trim_parts)
        concat_in = "".join(f"[{v}][{a}]" for v, a in trim_parts)
        vparts.append(f"{concat_in}concat=n={n}:v=1:a=1[vcut][acut]")
        current_v = "vcut"
        current_a = "acut"
    elif keep_segments and len(keep_segments) == 1:
        s, e = keep_segments[0]
        seg_dur = e - s
        vparts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[vcut]")
        if seg_dur >= _MIN_SEG_FOR_FADE:
            fade_out_start = max(seg_dur - _FADE_DUR, 0)
            aparts.append(
                f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS,"
                f"afade=t=in:d={_FADE_DUR},afade=t=out:st={fade_out_start}:d={_FADE_DUR}[acut]"
            )
        else:
            aparts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[acut]")
        current_v = "vcut"
        current_a = "acut"
    else:
        current_v = "0:v"
        current_a = "0:a"

    # --- Color grading ---
    if color_grade and color_grade in _COLOR_STYLES:
        color_filter = _COLOR_STYLES[color_grade]
        new_label = "vcolor"
        vparts.append(f"[{current_v}]{color_filter}[{new_label}]")
        current_v = new_label

    # Compute cut timeline duration for SFX timestamp remapping
    if keep_segments:
        cut_duration = sum(e - s for s, e in keep_segments)
    else:
        cut_duration = 0.0

    # --- B-roll overlays ---
    valid_brolls = []
    for broll in broll_clips:
        bp = broll.get("path")
        if not bp or not Path(bp).is_file():
            continue
        bstart = broll.get("start", 0)
        new_ts = _remap_timestamp(bstart, keep_segments) if keep_segments else bstart
        if new_ts is None:
            continue
        bdur = broll.get("end", bstart + 3) - bstart
        valid_brolls.append({"path": bp, "start": new_ts, "duration": bdur, "input_idx": input_idx})
        input_idx += 1

    fade_dur = 0.3
    for br in valid_brolls:
        idx = br["input_idx"]
        bstart = br["start"]
        bdur = br["duration"]
        bend = bstart + bdur
        br_label = f"br{idx}"
        out_label = f"vbr{idx}"
        vparts.append(
            f"[{idx}:v]scale={video_width}:{video_height},setpts=PTS-STARTPTS,"
            f"fade=t=in:st=0:d={fade_dur},"
            f"fade=t=out:st={max(bdur - fade_dur, 0)}:d={fade_dur}[{br_label}]"
        )
        vparts.append(
            f"[{current_v}][{br_label}]overlay=0:0:"
            f"enable='between(t,{bstart},{bend})'[{out_label}]"
        )
        current_v = out_label

    # --- Subtitles ---
    if ass_path and Path(ass_path).is_file():
        ass_escaped = str(Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:")
        sub_label = "vsub"
        from .plantillas_ass import fuentes_dir
        fonts_escaped = fuentes_dir().replace("\\", "/").replace(":", "\\:")
        vparts.append(f"[{current_v}]ass='{ass_escaped}':fontsdir='{fonts_escaped}'[{sub_label}]")
        current_v = sub_label

    # --- SFX audio mixing ---
    sfx_inputs = []
    for sfx in sfx_clips:
        sp = sfx.get("path")
        if not sp or not Path(sp).is_file():
            continue
        ts = sfx.get("timestamp")
        if ts is None:
            continue
        new_ts = _remap_timestamp(ts, keep_segments) if keep_segments else ts
        if new_ts is None:
            continue
        sfx_label = f"sfx{input_idx}"
        delay_ms = int(new_ts * 1000)
        aparts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}[{sfx_label}]")
        sfx_inputs.append(sfx_label)
        input_idx += 1

    if sfx_inputs:
        mix_in = f"[{current_a}]" + "".join(f"[{s}]" for s in sfx_inputs)
        mix_count = 1 + len(sfx_inputs)
        aparts.append(f"{mix_in}amix=inputs={mix_count}:duration=first:dropout_transition=0[amixed]")
        current_a = "amixed"

    # --- LUFS normalization (broadcast standard -14 LUFS for YouTube/podcast) ---
    aparts.append(f"[{current_a}]loudnorm=I=-14:TP=-1.5:LRA=11[anorm]")
    current_a = "anorm"

    # --- Assemble full filter ---
    all_parts = vparts + aparts
    filter_str = ";\n".join(all_parts)

    num_extra = input_idx - 1
    return filter_str, num_extra, current_v, current_a


def export_single_pass(
    video_path: str,
    keep_segments: list[tuple[float, float]],
    color_grade: str | None = "dopamine",
    broll_clips: list[dict] | None = None,
    ass_path: str | None = None,
    sfx_clips: list[dict] | None = None,
    quality: str = "high",
    output_path: str = "",
) -> str:
    """Export the final video in a single FFmpeg pass.

    Combines cuts, color grading, B-roll overlays, subtitle burn, and SFX
    mixing into one filter_complex command instead of multiple sequential
    re-encodes.
    """
    video_path = _normalize_path(video_path)
    output_path = _normalize_path(output_path)
    broll_clips = broll_clips or []
    sfx_clips = sfx_clips or []

    info = get_video_info(video_path)
    w, h = info["width"], info["height"]
    fps = info.get("fps", 30)

    preset = _QUALITY_PRESETS.get(quality, _QUALITY_PRESETS["high"])

    filter_str, num_extra, v_out, a_out = _build_filter_complex(
        keep_segments=keep_segments,
        color_grade=color_grade,
        broll_clips=broll_clips,
        ass_path=ass_path,
        sfx_clips=sfx_clips,
        video_width=w,
        video_height=h,
    )

    # Build command with all inputs
    cmd = [FFMPEG, "-y", "-i", video_path]

    # Add B-roll inputs
    for broll in broll_clips:
        bp = broll.get("path")
        if bp and Path(bp).is_file():
            cmd.extend(["-i", _normalize_path(bp)])

    # Add SFX inputs
    for sfx in sfx_clips:
        sp = sfx.get("path")
        if sp and Path(sp).is_file():
            cmd.extend(["-i", _normalize_path(sp)])

    cmd.extend([
        "-filter_complex", filter_str,
        "-map", f"[{v_out}]",
        "-map", f"[{a_out}]",
        "-c:v", "libx264",
        "-preset", preset["preset"],
        "-crf", preset["crf"],
        "-maxrate", preset["maxrate"],
        "-bufsize", preset["bufsize"],
        "-profile:v", "high",
        "-level", "4.2",
        "-pix_fmt", "yuv420p",
        "-s", f"{w}x{h}",           # Preserve source resolution
        "-r", str(fps),              # Preserve source FPS
        "-c:a", "aac",
        "-b:a", preset["audio_bitrate"],
        "-ar", "48000",
        "-max_muxing_queue_size", "1024",
        "-movflags", "+faststart",
        output_path,
    ])

    _run_command(cmd, description="export_single_pass")
    logger.info("Single-pass export (%s) saved to %s", quality, output_path)
    return output_path
