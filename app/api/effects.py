"""
Advanced Video Effects
=====================
High-level video effects built on FFmpeg filter chains.
Each function processes a video file and writes the result to output_path.
Internally delegates to the helpers in ffmpeg_engine for subprocess execution.
"""

import json
import logging
import math
import os
import tempfile
from pathlib import Path
from typing import Optional

from .ffmpeg_engine import (
    FFMPEG,
    FFPROBE,
    _normalize_path,
    _run_command,
    get_video_info,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Dopamine Color Grade
# ---------------------------------------------------------------------------

def apply_dopamine_grade(input_path: str, output_path: str) -> str:
    """High contrast, boosted saturation, slight vignette - the 'dopamine' look.

    FFmpeg filters: eq (contrast/brightness/saturation), unsharp, vignette.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    vf = (
        "eq=contrast=1.2:brightness=0.05:saturation=1.4,"
        "unsharp=5:5:1.0:5:5:0.0,"
        "vignette=PI/5"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="apply_dopamine_grade")
    logger.info("Dopamine grade applied to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 2. Zoom Pulse (punch-in and back out)
# ---------------------------------------------------------------------------

def zoom_pulse(
    input_path: str,
    output_path: str,
    timestamp: float,
    duration: float = 0.3,
    zoom: float = 1.15,
) -> str:
    """Quick zoom in and back out at a specific timestamp - creates emphasis.

    Uses the zoompan filter with keyframe expressions that ramp from 1x to
    *zoom* over the first half of *duration*, then back to 1x.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    w, h, fps = info["width"], info["height"], info["fps"]

    start_frame = int(timestamp * fps)
    half_frames = int((duration / 2) * fps)
    end_frame = start_frame + 2 * half_frames

    # Ramp up from 1 to zoom over first half, then back down to 1.
    zoom_expr = (
        f"if(lt(on,{start_frame}),1,"
        f"if(lt(on,{start_frame + half_frames}),"
        f"1+({zoom}-1)*(on-{start_frame})/{half_frames},"
        f"if(lt(on,{end_frame}),"
        f"{zoom}-({zoom}-1)*(on-{start_frame + half_frames})/{half_frames},"
        f"1)))"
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
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="zoom_pulse")
    logger.info("Zoom pulse (%.2fx) at %.2fs applied to %s", zoom, timestamp, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 3. Ken Burns (slow zoom over entire clip)
# ---------------------------------------------------------------------------

def ken_burns(
    input_path: str,
    output_path: str,
    direction: str = "in",
) -> str:
    """Slow zoom in or out over entire clip for a cinematic feel.

    direction: 'in'  - zoom from 1x to 1.15x
               'out' - zoom from 1.15x to 1x
               'left'  - slow pan from right to left
               'right' - slow pan from left to right
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    w, h, fps = info["width"], info["height"], info["fps"]
    total_frames = int(info["duration"] * fps)

    if total_frames <= 0:
        total_frames = 1

    max_zoom = 1.15

    if direction == "in":
        zoom_expr = f"1+({max_zoom}-1)*on/{total_frames}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "out":
        zoom_expr = f"{max_zoom}-({max_zoom}-1)*on/{total_frames}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "left":
        # Pan from right to left at a slight zoom to allow movement.
        zoom_expr = str(max_zoom)
        x_expr = f"(iw-iw/zoom)*(1-on/{total_frames})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "right":
        zoom_expr = str(max_zoom)
        x_expr = f"(iw-iw/zoom)*on/{total_frames}"
        y_expr = "ih/2-(ih/zoom/2)"
    else:
        raise ValueError(
            f"Unknown ken_burns direction '{direction}'. "
            "Choose from: in, out, left, right"
        )

    filter_complex = (
        f"zoompan=z='{zoom_expr}'"
        f":x='{x_expr}'"
        f":y='{y_expr}'"
        f":d=1:s={w}x{h}:fps={fps}"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", filter_complex,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description=f"ken_burns ({direction})")
    logger.info("Ken Burns (%s) applied to %s", direction, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 4. Shake Effect at Timestamp
# ---------------------------------------------------------------------------

def shake_effect(
    input_path: str,
    output_path: str,
    timestamp: float,
    duration: float = 0.5,
    intensity: int = 10,
) -> str:
    """Camera shake at a specific moment. Uses random displacement via crop.

    The shake is active only between *timestamp* and *timestamp + duration*.
    Outside that window the video is untouched.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    w, h = info["width"], info["height"]

    end_time = timestamp + duration

    # Pad the video to create room for displacement, then crop with a random
    # offset during the shake window and a centred crop otherwise.
    pad_w = w + intensity * 2
    pad_h = h + intensity * 2

    crop_x = (
        f"if(between(t,{timestamp},{end_time}),"
        f"{intensity}+random(1)*{intensity},"
        f"{intensity})"
    )
    crop_y = (
        f"if(between(t,{timestamp},{end_time}),"
        f"{intensity}+random(2)*{intensity},"
        f"{intensity})"
    )

    vf = (
        f"pad={pad_w}:{pad_h}:{intensity}:{intensity}:black,"
        f"crop={w}:{h}:'{crop_x}':'{crop_y}'"
    )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="shake_effect")
    logger.info(
        "Shake effect (intensity=%d) at %.2fs for %.2fs applied to %s",
        intensity, timestamp, duration, output_path,
    )
    return output_path


# ---------------------------------------------------------------------------
# 5. Glitch Transition
# ---------------------------------------------------------------------------

def glitch_transition(
    clip1_path: str,
    clip2_path: str,
    output_path: str,
    duration: float = 0.3,
) -> str:
    """RGB split glitch effect between two clips.

    The last *duration* seconds of clip1 get an RGB-channel offset,
    then crossfade into clip2 which starts with a brief channel shift.
    Returns the resolved output path.
    """
    clip1_path = _normalize_path(clip1_path)
    clip2_path = _normalize_path(clip2_path)
    output_path = _normalize_path(output_path)

    info1 = get_video_info(clip1_path)
    info2 = get_video_info(clip2_path)
    w, h = info1["width"], info1["height"]
    dur1 = info1["duration"]

    offset_px = max(int(w * 0.02), 4)  # ~2 % of width for the RGB split

    # Build a filter graph:
    # 1. Trim clip1 into a clean part and a glitch-out tail.
    # 2. Apply RGB split on the tail (extract R,G,B planes, offset, merge).
    # 3. Trim clip2 into a glitch-in head and clean remainder.
    # 4. Crossfade the glitch parts, then concat clean + glitch + clean.
    glitch_start = max(dur1 - duration, 0)

    filter_complex = (
        # --- clip1: body + glitch tail ---
        f"[0:v]trim=0:{glitch_start},setpts=PTS-STARTPTS[c1body];"
        f"[0:v]trim={glitch_start}:{dur1},setpts=PTS-STARTPTS[c1tail];"
        # RGB split on tail: shift red channel right, blue left
        f"[c1tail]split=3[tailR][tailG][tailB];"
        f"[tailR]lutrgb=g=0:b=0,pad={w + offset_px}:{h}:{offset_px}:0:black,"
        f"crop={w}:{h}:0:0[rr];"
        f"[tailG]lutrgb=r=0:b=0[gg];"
        f"[tailB]lutrgb=r=0:g=0,pad={w + offset_px}:{h}:0:0:black,"
        f"crop={w}:{h}:{offset_px}:0[bb];"
        f"[rr][gg]blend=all_mode=addition[rg];"
        f"[rg][bb]blend=all_mode=addition[c1glitch];"
        # --- clip2: glitch head + body ---
        f"[1:v]trim=0:{duration},setpts=PTS-STARTPTS[c2head];"
        f"[1:v]trim={duration},setpts=PTS-STARTPTS[c2body];"
        f"[c2head]split=3[hR][hG][hB];"
        f"[hR]lutrgb=g=0:b=0,pad={w + offset_px}:{h}:{offset_px}:0:black,"
        f"crop={w}:{h}:0:0[hr];"
        f"[hG]lutrgb=r=0:b=0[hg];"
        f"[hB]lutrgb=r=0:g=0,pad={w + offset_px}:{h}:0:0:black,"
        f"crop={w}:{h}:{offset_px}:0[hb];"
        f"[hr][hg]blend=all_mode=addition[hrg];"
        f"[hrg][hb]blend=all_mode=addition[c2glitch];"
        # Crossfade glitch sections
        f"[c1glitch][c2glitch]xfade=transition=fade:duration={duration}:offset=0[mid];"
        # Concatenate: body1 + glitch-crossfade + body2
        f"[c1body][mid][c2body]concat=n=3:v=1:a=0[vout]"
    )

    # Audio: simple concat
    audio_filter = "[0:a][1:a]concat=n=2:v=0:a=1[aout]"

    cmd = [
        FFMPEG, "-y",
        "-i", clip1_path,
        "-i", clip2_path,
        "-filter_complex", f"{filter_complex};{audio_filter}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]

    _run_command(cmd, description="glitch_transition")
    logger.info("Glitch transition (%.2fs) written to %s", duration, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 6. Whip Transition
# ---------------------------------------------------------------------------

def whip_transition(
    clip1_path: str,
    clip2_path: str,
    output_path: str,
) -> str:
    """Fast blur / whip-pan transition between two clips.

    Applies directional motion blur to the tail of clip1 and the head of
    clip2, then crossfades the blurred segments.
    Returns the resolved output path.
    """
    clip1_path = _normalize_path(clip1_path)
    clip2_path = _normalize_path(clip2_path)
    output_path = _normalize_path(output_path)

    trans_dur = 0.4  # seconds for the transition window
    info1 = get_video_info(clip1_path)
    info2 = get_video_info(clip2_path)
    dur1 = info1["duration"]

    whip_start = max(dur1 - trans_dur, 0)

    # Horizontal motion blur via avgblur with a high x-radius.
    blur_strength = 40

    filter_complex = (
        # clip1 body + blurred tail
        f"[0:v]trim=0:{whip_start},setpts=PTS-STARTPTS[c1body];"
        f"[0:v]trim={whip_start}:{dur1},setpts=PTS-STARTPTS,"
        f"avgblur=sizeX={blur_strength}:sizeY=2[c1blur];"
        # clip2 blurred head + body
        f"[1:v]trim=0:{trans_dur},setpts=PTS-STARTPTS,"
        f"avgblur=sizeX={blur_strength}:sizeY=2[c2blur];"
        f"[1:v]trim={trans_dur},setpts=PTS-STARTPTS[c2body];"
        # crossfade the blurred pieces
        f"[c1blur][c2blur]xfade=transition=fade:duration={trans_dur}:offset=0[mid];"
        # concat
        f"[c1body][mid][c2body]concat=n=3:v=1:a=0[vout]"
    )

    audio_filter = "[0:a][1:a]concat=n=2:v=0:a=1[aout]"

    cmd = [
        FFMPEG, "-y",
        "-i", clip1_path,
        "-i", clip2_path,
        "-filter_complex", f"{filter_complex};{audio_filter}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]

    _run_command(cmd, description="whip_transition")
    logger.info("Whip transition written to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 7. Flash Transition
# ---------------------------------------------------------------------------

def flash_transition(
    clip1_path: str,
    clip2_path: str,
    output_path: str,
) -> str:
    """White flash between two clips - very dopamine.

    Fades clip1 tail to white, then fades from white into clip2 head,
    producing a bright camera-flash look.
    Returns the resolved output path.
    """
    clip1_path = _normalize_path(clip1_path)
    clip2_path = _normalize_path(clip2_path)
    output_path = _normalize_path(output_path)

    flash_dur = 0.15  # half-flash duration (fade-out + fade-in)
    info1 = get_video_info(clip1_path)
    dur1 = info1["duration"]
    w, h = info1["width"], info1["height"]

    fade_out_start = max(dur1 - flash_dur, 0)

    filter_complex = (
        # clip1: fade to white at the end
        f"[0:v]fade=t=out:st={fade_out_start}:d={flash_dur}:color=white[c1];"
        # clip2: fade in from white at the start
        f"[1:v]fade=t=in:st=0:d={flash_dur}:color=white[c2];"
        # concatenate
        f"[c1][c2]concat=n=2:v=1:a=0[vout]"
    )

    audio_filter = "[0:a][1:a]concat=n=2:v=0:a=1[aout]"

    cmd = [
        FFMPEG, "-y",
        "-i", clip1_path,
        "-i", clip2_path,
        "-filter_complex", f"{filter_complex};{audio_filter}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]

    _run_command(cmd, description="flash_transition")
    logger.info("Flash transition written to %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# 8. Speed Ramp
# ---------------------------------------------------------------------------

def speed_ramp(
    input_path: str,
    output_path: str,
    segments: list[dict],
) -> str:
    """Variable speed throughout clip using the setpts / atempo filters.

    *segments* is a list of dicts, each with:
        start (float) - segment start in seconds (original timeline)
        end   (float) - segment end in seconds (original timeline)
        speed (float) - playback speed (0.5 = slow-mo, 2.0 = fast-forward)

    Gaps between segments play at 1x.  Segments must be sorted by *start*
    and must not overlap.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    if not segments:
        raise ValueError("segments list must not be empty.")

    info = get_video_info(input_path)
    total_duration = info["duration"]

    # Strategy: split into sub-clips for each segment (and the gaps between
    # them), apply speed changes per sub-clip, then concatenate.

    tmp_dir = tempfile.mkdtemp(prefix="speed_ramp_")
    part_paths: list[str] = []

    # Build a unified timeline of (start, end, speed) including 1x gaps.
    timeline: list[dict] = []
    cursor = 0.0

    for seg in sorted(segments, key=lambda s: s["start"]):
        seg_start = seg["start"]
        seg_end = seg["end"]
        seg_speed = seg["speed"]

        if seg_start < cursor:
            raise ValueError(
                f"Overlapping segments: segment starting at {seg_start} "
                f"overlaps with previous segment ending at {cursor}."
            )

        # Gap before this segment
        if seg_start > cursor:
            timeline.append({"start": cursor, "end": seg_start, "speed": 1.0})

        timeline.append({"start": seg_start, "end": seg_end, "speed": seg_speed})
        cursor = seg_end

    # Trailing gap
    if cursor < total_duration:
        timeline.append({"start": cursor, "end": total_duration, "speed": 1.0})

    for idx, part in enumerate(timeline):
        p_start = part["start"]
        p_end = part["end"]
        p_speed = part["speed"]
        p_dur = p_end - p_start

        if p_dur <= 0:
            continue

        part_path = os.path.join(tmp_dir, f"part_{idx:04d}.mp4")
        part_paths.append(part_path)

        # Video: setpts=PTS/speed (invert because setpts slows when factor > 1)
        video_filter = f"setpts={1.0 / p_speed}*PTS"

        # Audio: atempo only supports 0.5-2.0; chain multiple for extremes.
        atempo_chain = _build_atempo_chain(p_speed)

        cmd = [
            FFMPEG, "-y",
            "-ss", str(p_start),
            "-i", input_path,
            "-t", str(p_dur),
            "-vf", video_filter,
            "-af", atempo_chain,
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            part_path,
        ]

        _run_command(cmd, description=f"speed_ramp part {idx} ({p_speed}x)")

    # Concatenate all parts
    if len(part_paths) == 1:
        # Only one segment - just copy it
        os.replace(part_paths[0], output_path)
    else:
        concat_file_path = os.path.join(tmp_dir, "concat.txt")
        with open(concat_file_path, "w", encoding="utf-8") as fh:
            for pp in part_paths:
                safe = pp.replace("'", "'\\''")
                fh.write(f"file '{safe}'\n")

        cmd = [
            FFMPEG, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_file_path,
            "-c", "copy",
            output_path,
        ]

        _run_command(cmd, description="speed_ramp concat")

    # Clean up temp files
    for pp in part_paths:
        if os.path.exists(pp):
            os.unlink(pp)
    concat_path = os.path.join(tmp_dir, "concat.txt")
    if os.path.exists(concat_path):
        os.unlink(concat_path)
    os.rmdir(tmp_dir)

    logger.info("Speed ramp (%d segments) written to %s", len(segments), output_path)
    return output_path


def _build_atempo_chain(speed: float) -> str:
    """Build an atempo filter chain for the given speed.

    FFmpeg's atempo filter only accepts values between 0.5 and 100.0 but
    values outside 0.5-2.0 lose quality fast, so we chain multiple atempo
    stages to stay within [0.5, 2.0] per stage.
    """
    if speed <= 0:
        raise ValueError("Speed must be positive.")

    filters: list[str] = []

    remaining = speed
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5

    filters.append(f"atempo={remaining:.4f}")
    return ",".join(filters)


# ---------------------------------------------------------------------------
# 9. Picture-in-Picture
# ---------------------------------------------------------------------------

_PIP_POSITIONS = {
    "top-right": ("W-w-{margin}", "{margin}"),
    "top-left": ("{margin}", "{margin}"),
    "bottom-right": ("W-w-{margin}", "H-h-{margin}"),
    "bottom-left": ("{margin}", "H-h-{margin}"),
    "center": ("(W-w)/2", "(H-h)/2"),
}


def picture_in_picture(
    main_path: str,
    pip_path: str,
    output_path: str,
    position: str = "top-right",
    size: float = 0.3,
    start_time: float = 0,
    duration: Optional[float] = None,
) -> str:
    """Overlay a smaller video on top of the main video.

    position: 'top-right', 'top-left', 'bottom-right', 'bottom-left', 'center'
    size: fraction of the main video width (0.3 = 30 %).
    If duration is None the PiP runs for the entire main video.
    Returns the resolved output path.
    """
    main_path = _normalize_path(main_path)
    pip_path = _normalize_path(pip_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(main_path)
    main_w, main_h = info["width"], info["height"]
    pip_w = int(main_w * size)
    pip_h = -2  # maintain aspect ratio
    margin = int(main_w * 0.02)

    pos_template = _PIP_POSITIONS.get(position)
    if pos_template is None:
        available = ", ".join(_PIP_POSITIONS.keys())
        raise ValueError(
            f"Unknown PiP position '{position}'. Available: {available}"
        )

    x_expr = pos_template[0].format(margin=margin)
    y_expr = pos_template[1].format(margin=margin)

    # Build enable expression
    if duration is not None:
        end_time = start_time + duration
        enable = f"enable='between(t,{start_time},{end_time})'"
    else:
        enable = ""

    # Scale PiP, add rounded corners via format, overlay
    pip_scale = f"[1:v]scale={pip_w}:{pip_h},format=yuva420p[pip]"
    overlay_opts = f"x={x_expr}:y={y_expr}"
    if enable:
        overlay_opts += f":{enable}"

    filter_complex = f"{pip_scale};[0:v][pip]overlay={overlay_opts}[vout]"

    cmd = [
        FFMPEG, "-y",
        "-i", main_path,
        "-i", pip_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        "-shortest",
        output_path,
    ]

    _run_command(cmd, description="picture_in_picture")
    logger.info("PiP (%s, %.0f%%) applied to %s", position, size * 100, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 10. Auto-Reframe to Vertical (9:16)
# ---------------------------------------------------------------------------

def auto_reframe_vertical(
    input_path: str,
    output_path: str,
    face_data: Optional[list[dict]] = None,
) -> str:
    """Smart crop horizontal video to vertical 9:16.

    If *face_data* is provided (list of dicts with 'x', 'y', 'w', 'h' in
    pixel coordinates and optional 'timestamp'), the crop tracks the face
    centre.  Otherwise, uses a centre crop.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    src_w, src_h = info["width"], info["height"]

    # Target dimensions for 9:16
    target_w = int(src_h * 9 / 16)
    target_h = src_h

    if target_w > src_w:
        target_w = src_w
        target_h = int(src_w * 16 / 9)

    # Ensure even dimensions
    target_w -= target_w % 2
    target_h -= target_h % 2

    if face_data:
        # Average face centre across all provided detections
        avg_x = sum(fd["x"] + fd.get("w", 0) / 2 for fd in face_data) / len(face_data)

        # Clamp so the crop window stays inside the frame
        half_crop = target_w / 2
        crop_x = max(0, min(int(avg_x - half_crop), src_w - target_w))
        crop_y = max(0, (src_h - target_h) // 2)

        vf = f"crop={target_w}:{target_h}:{crop_x}:{crop_y}"
    else:
        vf = f"crop={target_w}:{target_h}:(iw-{target_w})/2:(ih-{target_h})/2"

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="auto_reframe_vertical")
    logger.info("Auto-reframed to %dx%d: %s", target_w, target_h, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 11. Border Padding (blurred background)
# ---------------------------------------------------------------------------

def add_border_padding(
    input_path: str,
    output_path: str,
    color: str = "black",
    blur: bool = True,
) -> str:
    """Add blurred background padding for vertical format.

    Creates the popular effect of a blurred zoomed background with the
    original video centred on top (e.g. when showing horizontal content
    inside a vertical 9:16 frame).

    If *blur* is False, a solid *color* background is used instead.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    info = get_video_info(input_path)
    src_w, src_h = info["width"], info["height"]

    # Target: 9:16 based on a height that accommodates the source
    out_h = max(src_h, int(src_w * 16 / 9))
    out_w = int(out_h * 9 / 16)
    out_w -= out_w % 2
    out_h -= out_h % 2

    # Scale the foreground to fit within the output width, keep aspect ratio
    fg_w = out_w
    fg_h = int(src_h * (out_w / src_w))
    fg_h -= fg_h % 2

    if blur:
        filter_complex = (
            # Background: scale source to fill output, blur heavily
            f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},"
            f"boxblur=luma_radius=30:luma_power=2[bg];"
            # Foreground: scale to fit width
            f"[0:v]scale={fg_w}:{fg_h}[fg];"
            # Overlay centred
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[vout]"
        )
    else:
        filter_complex = (
            f"color=c={color}:s={out_w}x{out_h}:d={info['duration']}[bg];"
            f"[0:v]scale={fg_w}:{fg_h}[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[vout]"
        )

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="add_border_padding")
    logger.info(
        "Border padding (%s) applied, output %dx%d: %s",
        "blur" if blur else color, out_w, out_h, output_path,
    )
    return output_path


# ---------------------------------------------------------------------------
# 12. Letterbox / Pillarbox
# ---------------------------------------------------------------------------

def letterbox(
    input_path: str,
    output_path: str,
    aspect: str = "9:16",
) -> str:
    """Add letterbox or pillarbox bars to fit a target aspect ratio.

    *aspect* is a string like '9:16', '16:9', '1:1', '4:3'.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    parts = aspect.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid aspect ratio '{aspect}'. Use format 'W:H'.")
    ar_w, ar_h = int(parts[0]), int(parts[1])

    info = get_video_info(input_path)
    src_w, src_h = info["width"], info["height"]

    # Determine output dimensions that respect the target AR and encompass
    # (or equal) the source dimensions on at least one axis.
    target_ratio = ar_w / ar_h
    src_ratio = src_w / src_h

    if src_ratio > target_ratio:
        # Source is wider than target -> pillarbox (bars on top/bottom)
        out_w = src_w
        out_h = int(src_w / target_ratio)
    else:
        # Source is taller than target -> letterbox (bars on sides)
        out_h = src_h
        out_w = int(src_h * target_ratio)

    out_w -= out_w % 2
    out_h -= out_h % 2

    # pad filter: centres the video inside the new dimensions
    vf = f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black"

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description="letterbox")
    logger.info("Letterboxed to %s (%dx%d): %s", aspect, out_w, out_h, output_path)
    return output_path


# ---------------------------------------------------------------------------
# 13. Apply LUT (Color Look-Up Table)
# ---------------------------------------------------------------------------

# Built-in pseudo-LUTs generated with FFmpeg filters (no external .cube file
# required).  Each maps to a filter chain that approximates the look.
_BUILTIN_LUTS: dict[str, str] = {
    "cinematic": (
        "eq=contrast=1.15:brightness=-0.02:saturation=0.9,"
        "colortemperature=temperature=5600,"
        "curves=m='0/0 0.15/0.10 0.5/0.48 0.85/0.92 1/1'"
    ),
    "warm": (
        "eq=contrast=1.05:brightness=0.03:saturation=1.15,"
        "colortemperature=temperature=7000,"
        "curves=r='0/0 0.5/0.55 1/1':b='0/0 0.5/0.45 1/1'"
    ),
    "cool": (
        "eq=contrast=1.1:brightness=0.0:saturation=1.05,"
        "colortemperature=temperature=4000,"
        "curves=b='0/0 0.5/0.58 1/1':r='0/0 0.5/0.45 1/1'"
    ),
    "vintage": (
        "eq=contrast=1.1:brightness=0.04:saturation=0.7,"
        "curves=m='0/0.04 0.25/0.22 0.5/0.50 0.75/0.78 1/0.96',"
        "colortemperature=temperature=6200,"
        "unsharp=3:3:0.5:3:3:0.0"
    ),
    "neon": (
        "eq=contrast=1.3:brightness=0.02:saturation=1.8,"
        "curves=r='0/0 0.3/0.35 0.7/0.80 1/1'"
        ":g='0/0 0.3/0.20 0.7/0.75 1/1'"
        ":b='0/0 0.3/0.40 0.7/0.85 1/1',"
        "unsharp=5:5:1.2:5:5:0.0"
    ),
}


def apply_lut(
    input_path: str,
    output_path: str,
    lut_name: str = "cinematic",
) -> str:
    """Apply a colour LUT for professional colour grading.

    Built-in LUTs (generated with FFmpeg filters, no .cube file needed):
    cinematic, warm, cool, vintage, neon.
    Returns the resolved output path.
    """
    input_path = _normalize_path(input_path)
    output_path = _normalize_path(output_path)

    vf = _BUILTIN_LUTS.get(lut_name)
    if vf is None:
        available = ", ".join(_BUILTIN_LUTS.keys())
        raise ValueError(f"Unknown LUT '{lut_name}'. Available: {available}")

    cmd = [
        FFMPEG, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    _run_command(cmd, description=f"apply_lut ({lut_name})")
    logger.info("LUT '%s' applied to %s", lut_name, output_path)
    return output_path
