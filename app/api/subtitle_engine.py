"""
Advanced Dynamic Subtitle Engine - "Hormozi-style" / TikTok Viral Animated Subtitles

Generates ASS (Advanced SubStation Alpha) subtitle files with word-by-word
animations, highlight effects, and multiple viral-ready style presets.

ASS format is used because it supports rich override tags for animation,
positioning, scaling, color transitions, and karaoke effects that SRT cannot.
"""

import os
import subprocess

from . import config
from .safe_zone import is_vertical, subtitle_anchor, subtitle_margins
from .plantillas_ass import fuentes_dir, generar_ass_plantilla, plantillas_disponibles
import math
from typing import Optional


# ---------------------------------------------------------------------------
# ASS Color Helpers  (ASS uses &HAABBGGRR — note BGR order, not RGB)
# ---------------------------------------------------------------------------

def _rgb_to_ass(r: int, g: int, b: int, a: int = 0) -> str:
    """Convert RGBA (0-255 each) to ASS color string &HAABBGGRR."""
    return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"


def _ass_time(seconds: float) -> str:
    """Convert float seconds to ASS timestamp H:MM:SS.cc (centiseconds)."""
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


# ---------------------------------------------------------------------------
# Style Configurations
# ---------------------------------------------------------------------------

STYLE_CONFIGS = {
    "hormozi": {
        "font_name": "Poppins Black",
        "font_size": 68,
        "primary_color": _rgb_to_ass(255, 255, 255),       # white
        "secondary_color": _rgb_to_ass(255, 255, 0),       # yellow (unused fill)
        "outline_color": _rgb_to_ass(0, 0, 0),             # black outline
        "back_color": _rgb_to_ass(0, 0, 0, 128),           # semi-transparent black shadow
        "highlight_color": _rgb_to_ass(0, 255, 255),       # bright yellow (in BGR: cyan value gives yellow display)
        "highlight_scale": 130,                             # percent
        "bold": -1,                                         # -1 = true in ASS
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 1,
        "angle": 0,
        "border_style": 1,                                  # 1=outline+shadow, 3=opaque box
        "outline_width": 4,
        "shadow_depth": 2,
        "alignment": 2,                                     # bottom-center (numpad style)
        "margin_l": 40,
        "margin_r": 40,
        "margin_v": 220,                                    # distance from bottom
        "encoding": 1,
        "animation_type": "pop",
        "fade_in": 50,
        "fade_out": 50,
        "max_words_per_line": 3,
        "max_line_duration": 2.0,
        "word_colors": None,                                # None = single color
        "box_enabled": True,
        "box_color": _rgb_to_ass(0, 0, 0, 60),
        "box_padding": 18,
        "position_y_ratio": 0.62,                           # 62% down the screen (slightly below center)
    },
    "beast": {
        "font_name": "Anton",
        "font_size": 82,
        "primary_color": _rgb_to_ass(255, 255, 255),
        "secondary_color": _rgb_to_ass(255, 0, 0),
        "outline_color": _rgb_to_ass(0, 0, 0),
        "back_color": _rgb_to_ass(0, 0, 0, 180),
        "highlight_color": _rgb_to_ass(255, 50, 50),        # red highlight
        "highlight_scale": 145,
        "bold": -1,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 2,
        "angle": 0,
        "border_style": 1,
        "outline_width": 5,
        "shadow_depth": 3,
        "alignment": 2,
        "margin_l": 30,
        "margin_r": 30,
        "margin_v": 200,
        "encoding": 1,
        "animation_type": "slam",
        "fade_in": 0,
        "fade_out": 30,
        "max_words_per_line": 3,
        "max_line_duration": 1.5,
        "word_colors": [
            _rgb_to_ass(255, 255, 0),    # yellow
            _rgb_to_ass(0, 255, 255),    # cyan
            _rgb_to_ass(255, 100, 255),  # pink
            _rgb_to_ass(0, 255, 100),    # green
            _rgb_to_ass(255, 150, 0),    # orange
        ],
        "box_enabled": True,
        "box_color": _rgb_to_ass(0, 0, 0, 40),
        "box_padding": 22,
        "position_y_ratio": 0.62,
    },
    "minimal": {
        "font_name": "Poppins",
        "font_size": 48,
        "primary_color": _rgb_to_ass(240, 240, 240),
        "secondary_color": _rgb_to_ass(200, 200, 200),
        "outline_color": _rgb_to_ass(30, 30, 30),
        "back_color": _rgb_to_ass(0, 0, 0, 100),
        "highlight_color": _rgb_to_ass(255, 255, 255),
        "highlight_scale": 112,
        "bold": 0,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 0,
        "angle": 0,
        "border_style": 1,
        "outline_width": 2,
        "shadow_depth": 0,
        "alignment": 2,
        "margin_l": 60,
        "margin_r": 60,
        "margin_v": 250,
        "encoding": 1,
        "animation_type": "fade",
        "fade_in": 80,
        "fade_out": 80,
        "max_words_per_line": 3,
        "max_line_duration": 2.0,
        "word_colors": None,
        "box_enabled": False,
        "box_color": _rgb_to_ass(0, 0, 0, 80),
        "box_padding": 12,
        "position_y_ratio": 0.62,
    },
    "karaoke": {
        "font_name": "Poppins ExtraBold",
        "font_size": 62,
        "primary_color": _rgb_to_ass(180, 180, 180),       # dim before fill
        "secondary_color": _rgb_to_ass(255, 255, 0),       # fill color
        "outline_color": _rgb_to_ass(0, 0, 0),
        "back_color": _rgb_to_ass(0, 0, 0, 140),
        "highlight_color": _rgb_to_ass(0, 255, 255),       # bright yellow fill
        "highlight_scale": 115,
        "bold": -1,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 1,
        "angle": 0,
        "border_style": 1,
        "outline_width": 3,
        "shadow_depth": 1,
        "alignment": 2,
        "margin_l": 40,
        "margin_r": 40,
        "margin_v": 230,
        "encoding": 1,
        "animation_type": "karaoke",
        "fade_in": 0,
        "fade_out": 60,
        "max_words_per_line": 3,
        "max_line_duration": 2.0,
        "word_colors": None,
        "box_enabled": True,
        "box_color": _rgb_to_ass(0, 0, 0, 50),
        "box_padding": 16,
        "position_y_ratio": 0.62,
    },
    "bouncy": {
        "font_name": "Poppins ExtraBold",
        "font_size": 64,
        "primary_color": _rgb_to_ass(255, 255, 255),
        "secondary_color": _rgb_to_ass(255, 200, 0),
        "outline_color": _rgb_to_ass(20, 20, 60),
        "back_color": _rgb_to_ass(20, 20, 60, 160),
        "highlight_color": _rgb_to_ass(255, 80, 200),      # hot pink
        "highlight_scale": 135,
        "bold": -1,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 1,
        "angle": 0,
        "border_style": 1,
        "outline_width": 4,
        "shadow_depth": 2,
        "alignment": 2,
        "margin_l": 40,
        "margin_r": 40,
        "margin_v": 210,
        "encoding": 1,
        "animation_type": "bounce",
        "fade_in": 0,
        "fade_out": 40,
        "max_words_per_line": 3,
        "max_line_duration": 2.0,
        "word_colors": None,
        "box_enabled": True,
        "box_color": _rgb_to_ass(20, 20, 60, 40),
        "box_padding": 18,
        "position_y_ratio": 0.62,
    },
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_style_config(style_name: str) -> dict:
    """Return style configuration dict.

    Keys include: font_name, font_size, primary_color, highlight_color,
    outline_color, outline_width, shadow_depth, animation_type, bold,
    position_y_ratio, and many more.

    Raises ValueError for unknown style names.
    """
    style_name = style_name.lower().strip()
    if style_name not in STYLE_CONFIGS:
        available = ", ".join(sorted(STYLE_CONFIGS.keys()))
        raise ValueError(
            f"Unknown style '{style_name}'. Available styles: {available}"
        )
    return dict(STYLE_CONFIGS[style_name])  # return a copy


def preview_subtitle_style(style: str) -> dict:
    """Return a human-readable preview/description of what the style looks like."""
    descriptions = {
        "hormozi": {
            "name": "Hormozi",
            "description": (
                "The signature Alex Hormozi / viral short-form look. "
                "Big bold Poppins Black text centered near the bottom of a vertical "
                "video. Words appear 2-3 at a time. The current spoken word pops "
                "to 130% scale in bright yellow while the rest stays white. "
                "Thick black outline + subtle shadow for max readability over "
                "any background. Semi-transparent dark box behind the text group."
            ),
            "font": "Poppins Black, 68pt",
            "colors": "White text, yellow highlight, black outline",
            "animation": "Pop/scale (word scales up then settles)",
            "words_per_line": 3,
            "best_for": "Talking-head clips, motivational content, podcasts",
        },
        "beast": {
            "name": "MrBeast / Beast",
            "description": (
                "Extra-large Anton font with maximum energy. Each word can be "
                "a different color (yellow, cyan, pink, green, orange cycle). "
                "The active word slams in at 145% scale with a red flash. "
                "Heavy outline and shadow. Only 2 words shown at a time for "
                "maximum punch."
            ),
            "font": "Anton, 82pt",
            "colors": "Multi-color words, red highlight, black outline",
            "animation": "Slam (scale from 200% to 100% quickly)",
            "words_per_line": 3,
            "best_for": "High-energy challenge videos, reactions, clickbait",
        },
        "minimal": {
            "name": "Minimal / Clean",
            "description": (
                "Understated and modern. Lighter font weight, smaller size, "
                "subtle white highlight on the current word. Thin outline, no "
                "shadow. Smooth fade transitions. Good for professional or "
                "educational content."
            ),
            "font": "Poppins, 48pt, Regular",
            "colors": "Light gray text, white highlight, thin dark outline",
            "animation": "Smooth fade in/out",
            "words_per_line": 3,
            "best_for": "Educational content, tutorials, professional branding",
        },
        "karaoke": {
            "name": "Karaoke",
            "description": (
                "All words in the line are visible but dimmed. As each word is "
                "spoken it fills with bright yellow color and scales up slightly, "
                "like a karaoke machine. Uses ASS \\kf (smooth fill) tags."
            ),
            "font": "Poppins ExtraBold, 62pt",
            "colors": "Gray (unfilled) -> bright yellow (filled)",
            "animation": "Color fill sweep per word (karaoke \\kf)",
            "words_per_line": 3,
            "best_for": "Music videos, lyric videos, sing-along content",
        },
        "bouncy": {
            "name": "Bouncy / Spring",
            "description": (
                "Words bounce in from above with a spring/overshoot animation. "
                "Active word highlighted in hot pink at 135% scale. Rounded, "
                "friendly feel with a dark indigo outline."
            ),
            "font": "Poppins ExtraBold, 64pt",
            "colors": "White text, hot pink highlight, dark indigo outline",
            "animation": "Bounce (drop from above, overshoot, settle)",
            "words_per_line": 3,
            "best_for": "Fun/casual content, kids content, comedic clips",
        },
    }
    style = style.lower().strip()
    if style not in descriptions:
        available = ", ".join(sorted(descriptions.keys()))
        raise ValueError(f"Unknown style '{style}'. Available: {available}")
    return descriptions[style]


# ---------------------------------------------------------------------------
# Word Grouping
# ---------------------------------------------------------------------------

def group_words_by_line(
    words: list,
    max_words_per_line: int = 3,
    max_duration: float = 2.0,
) -> list:
    """Group words into display lines (show N words at a time).

    Each input word dict must have: word, start, end, and optionally highlight.
    Returns a list of groups, where each group is a list of word dicts that
    share the same on-screen time window.  The group's overall start is the
    first word's start and its end is the last word's end (clamped so the gap
    does not exceed *max_duration*).
    """
    if not words:
        return []

    groups: list[list[dict]] = []
    current_group: list[dict] = []

    for w in words:
        # Start a new group when the current one is full or the duration would
        # exceed the limit.
        if current_group:
            group_start = current_group[0]["start"]
            would_be_duration = w["end"] - group_start
            if (
                len(current_group) >= max_words_per_line
                or would_be_duration > max_duration
            ):
                groups.append(current_group)
                current_group = []

        current_group.append(w)

    if current_group:
        groups.append(current_group)

    return groups


# ---------------------------------------------------------------------------
# ASS Header
# ---------------------------------------------------------------------------

def create_ass_header(
    video_width: int,
    video_height: int,
    style_config: dict,
) -> str:
    """Create the ASS file header including [Script Info], [V4+ Styles], and
    the beginning of [Events]."""

    sc = style_config

    script_info = (
        "[Script Info]\n"
        "; Generated by subtitle_engine.py — Viral Subtitle Engine\n"
        "Title: Dynamic Subtitles\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {video_width}\n"
        f"PlayResY: {video_height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "YCbCr Matrix: TV.709\n"
        "\n"
    )

    # Build the default style line  (22 fields after the name)
    style_line = (
        f"Style: Default,"
        f"{sc['font_name']},"
        f"{sc['font_size']},"
        f"{sc['primary_color']},"
        f"{sc['secondary_color']},"
        f"{sc['outline_color']},"
        f"{sc['back_color']},"
        f"{sc['bold']},"
        f"{sc['italic']},"
        f"{sc['underline']},"
        f"{sc['strikeout']},"
        f"{sc['scale_x']},"
        f"{sc['scale_y']},"
        f"{sc['spacing']},"
        f"{sc['angle']},"
        f"{sc['border_style']},"
        f"{sc['outline_width']},"
        f"{sc['shadow_depth']},"
        f"{sc['alignment']},"
        f"{sc['margin_l']},"
        f"{sc['margin_r']},"
        f"{sc['margin_v']},"
        f"{sc['encoding']}"
    )

    # A secondary "Highlight" style with the highlight color as primary
    highlight_style_line = (
        f"Style: Highlight,"
        f"{sc['font_name']},"
        f"{sc['font_size']},"
        f"{sc['highlight_color']},"
        f"{sc['secondary_color']},"
        f"{sc['outline_color']},"
        f"{sc['back_color']},"
        f"{sc['bold']},"
        f"{sc['italic']},"
        f"{sc['underline']},"
        f"{sc['strikeout']},"
        f"{sc['scale_x']},"
        f"{sc['scale_y']},"
        f"{sc['spacing']},"
        f"{sc['angle']},"
        f"{sc['border_style']},"
        f"{sc['outline_width']},"
        f"{sc['shadow_depth']},"
        f"{sc['alignment']},"
        f"{sc['margin_l']},"
        f"{sc['margin_r']},"
        f"{sc['margin_v']},"
        f"{sc['encoding']}"
    )

    # Box style: opaque box background (border_style=3)
    box_style_line = (
        f"Style: Box,"
        f"{sc['font_name']},"
        f"{sc['font_size']},"
        f"{_rgb_to_ass(0, 0, 0, 255)},"  # invisible text
        f"{sc['secondary_color']},"
        f"{sc['box_color']},"
        f"{sc['box_color']},"
        f"{sc['bold']},"
        f"{sc['italic']},"
        f"{sc['underline']},"
        f"{sc['strikeout']},"
        f"{sc['scale_x']},"
        f"{sc['scale_y']},"
        f"{sc['spacing']},"
        f"{sc['angle']},"
        f"3,"  # border_style=3 => opaque box
        f"{sc['box_padding']},"
        f"0,"  # no shadow for the box
        f"{sc['alignment']},"
        f"{sc['margin_l']},"
        f"{sc['margin_r']},"
        f"{sc['margin_v']},"
        f"{sc['encoding']}"
    )

    styles_section = (
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"{style_line}\n"
        f"{highlight_style_line}\n"
        f"{box_style_line}\n"
        "\n"
    )

    events_header = (
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )

    return script_info + styles_section + events_header


# ---------------------------------------------------------------------------
# Animation Builders (override tag strings)
# ---------------------------------------------------------------------------

def _build_pop_tags(
    is_highlighted: bool,
    start: float,
    end: float,
    sc: dict,
    word_color: Optional[str] = None,
) -> str:
    """Pop/scale animation: word starts at ~160% and quickly shrinks to final size."""
    duration_ms = max(int((end - start) * 1000), 50)
    accel_ms = min(120, duration_ms // 2)

    tags = ""
    if is_highlighted:
        hs = sc["highlight_scale"]
        start_scale = hs + 40  # overshoot
        tags += (
            f"\\fscx{start_scale}\\fscy{start_scale}"
            f"\\t(0,{accel_ms},2,\\fscx{hs}\\fscy{hs})"
            f"\\c{sc['highlight_color']}"
        )
    else:
        start_scale = 130
        tags += (
            f"\\fscx{start_scale}\\fscy{start_scale}"
            f"\\t(0,{accel_ms},2,\\fscx100\\fscy100)"
        )
        if word_color:
            tags += f"\\c{word_color}"

    tags += f"\\fad({sc['fade_in']},{sc['fade_out']})"
    return tags


def _build_slam_tags(
    is_highlighted: bool,
    start: float,
    end: float,
    sc: dict,
    word_color: Optional[str] = None,
) -> str:
    """Slam animation: word starts at 220% and slams down to 100% (or highlight size)."""
    duration_ms = max(int((end - start) * 1000), 50)
    accel_ms = min(100, duration_ms // 3)

    tags = ""
    if is_highlighted:
        hs = sc["highlight_scale"]
        tags += (
            f"\\fscx220\\fscy220"
            f"\\t(0,{accel_ms},0.4,\\fscx{hs}\\fscy{hs})"
            f"\\c{sc['highlight_color']}"
        )
    else:
        tags += (
            f"\\fscx200\\fscy200"
            f"\\t(0,{accel_ms},0.4,\\fscx100\\fscy100)"
        )
        if word_color:
            tags += f"\\c{word_color}"

    tags += f"\\fad({sc['fade_in']},{sc['fade_out']})"
    return tags


def _build_fade_tags(
    is_highlighted: bool,
    start: float,
    end: float,
    sc: dict,
    word_color: Optional[str] = None,
) -> str:
    """Smooth fade animation with subtle scale for highlighted word."""
    tags = f"\\fad({sc['fade_in']},{sc['fade_out']})"
    if is_highlighted:
        hs = sc["highlight_scale"]
        tags += f"\\fscx{hs}\\fscy{hs}\\c{sc['highlight_color']}"
    elif word_color:
        tags += f"\\c{word_color}"
    return tags


def _build_karaoke_tags(
    is_highlighted: bool,
    start: float,
    end: float,
    sc: dict,
    word_color: Optional[str] = None,
) -> str:
    """Karaoke fill animation using \\kf (smooth sweep fill).

    The word is displayed in the dim primary color and the secondary/highlight
    color sweeps across it over the word's duration.
    """
    duration_cs = max(int((end - start) * 100), 1)  # centiseconds for \\kf

    tags = ""
    if is_highlighted:
        hs = sc["highlight_scale"]
        tags += (
            f"\\fscx{hs}\\fscy{hs}"
            f"\\kf{duration_cs}"
            f"\\1c{sc['primary_color']}"       # starting color (dim)
            f"\\2c{sc['highlight_color']}"      # fill-to color
        )
    else:
        # Already spoken words: show in highlight color (filled)
        tags += f"\\c{sc['highlight_color']}"

    tags += f"\\fad(0,{sc['fade_out']})"
    return tags


def _build_bounce_tags(
    is_highlighted: bool,
    start: float,
    end: float,
    sc: dict,
    pos_y: int = 0,
    video_height: int = 1920,
    word_color: Optional[str] = None,
) -> str:
    """Bounce animation: words drop from above with overshoot (spring feel).

    Because ASS \\move only does linear interpolation we simulate the bounce
    with chained \\t transforms on \\fscy to create a squash/stretch feel,
    and use \\fad for the entrance.
    """
    duration_ms = max(int((end - start) * 1000), 50)
    phase1 = min(80, duration_ms // 4)
    phase2 = min(60, duration_ms // 5)

    tags = ""
    if is_highlighted:
        hs = sc["highlight_scale"]
        # Start tall (stretched Y), slam to squashed, then settle
        tags += (
            f"\\fscx{hs - 15}\\fscy{hs + 30}"
            f"\\t(0,{phase1},1,\\fscx{hs + 10}\\fscy{hs - 10})"
            f"\\t({phase1},{phase1 + phase2},1,\\fscx{hs}\\fscy{hs})"
            f"\\c{sc['highlight_color']}"
        )
    else:
        tags += (
            f"\\fscx90\\fscy125"
            f"\\t(0,{phase1},1,\\fscx105\\fscy92)"
            f"\\t({phase1},{phase1 + phase2},1,\\fscx100\\fscy100)"
        )
        if word_color:
            tags += f"\\c{word_color}"

    tags += f"\\fad({sc['fade_in']},{sc['fade_out']})"
    return tags


_ANIMATION_BUILDERS = {
    "pop": _build_pop_tags,
    "slam": _build_slam_tags,
    "fade": _build_fade_tags,
    "karaoke": _build_karaoke_tags,
    "bounce": _build_bounce_tags,
}


# ---------------------------------------------------------------------------
# Single Word Event
# ---------------------------------------------------------------------------

def create_word_event(
    word_text: str,
    start: float,
    end: float,
    style_config: dict,
    is_highlighted: bool,
    position: Optional[tuple] = None,
    video_width: int = 1080,
    video_height: int = 1920,
    word_index: int = 0,
    layer: int = 1,
) -> str:
    """Create a single ASS Dialogue event for one word with animation override tags.

    Parameters
    ----------
    word_text : str
        The word to display.
    start, end : float
        Timing in seconds.
    style_config : dict
        The full style configuration dictionary.
    is_highlighted : bool
        Whether this word is the currently-spoken highlighted word.
    position : tuple(x, y) or None
        Explicit pixel position; if None, default margin-based positioning is used.
    video_width, video_height : int
        Video dimensions (used for position calculations).
    word_index : int
        Index of the word within its group (used for color cycling).
    layer : int
        ASS layer number (higher = drawn on top).

    Returns
    -------
    str
        A complete ASS Dialogue line.
    """
    sc = style_config
    anim_type = sc.get("animation_type", "pop")
    builder = _ANIMATION_BUILDERS.get(anim_type, _build_pop_tags)

    # Pick per-word color if the style uses color cycling
    word_color = None
    if sc.get("word_colors") and not is_highlighted:
        colors = sc["word_colors"]
        word_color = colors[word_index % len(colors)]

    # Build animation tags
    extra_kwargs = {}
    if anim_type == "bounce":
        extra_kwargs["video_height"] = video_height
    anim_tags = builder(is_highlighted, start, end, sc, word_color=word_color, **extra_kwargs)

    # Position tag
    pos_tag = ""
    if position:
        pos_tag = f"\\pos({position[0]},{position[1]})"

    # Compose the override block
    override = "{" + pos_tag + anim_tags + "}"

    # Choose base style name
    style_name = "Default"

    start_ts = _ass_time(start)
    end_ts = _ass_time(end)

    line = (
        f"Dialogue: {layer},{start_ts},{end_ts},{style_name},,0,0,0,,"
        f"{override}{word_text}"
    )
    return line


# ---------------------------------------------------------------------------
# Box Background Event
# ---------------------------------------------------------------------------

def _create_box_event(
    group_text: str,
    start: float,
    end: float,
    style_config: dict,
    position: Optional[tuple] = None,
) -> str:
    """Create a background box behind the word group for readability."""
    sc = style_config
    start_ts = _ass_time(start)
    end_ts = _ass_time(end)

    pos_tag = ""
    if position:
        pos_tag = f"\\pos({position[0]},{position[1]})"

    # The box style uses border_style=3 (opaque box) with invisible text,
    # so we just need the text content to size the box correctly.
    override = "{" + pos_tag + f"\\fad({sc['fade_in']},{sc['fade_out']})" + "}"

    line = (
        f"Dialogue: 0,{start_ts},{end_ts},Box,,0,0,0,,"
        f"{override}{group_text}"
    )
    return line


# ---------------------------------------------------------------------------
# Karaoke Line Builder (special case — all words on one line)
# ---------------------------------------------------------------------------

def _build_karaoke_line_events(
    group: list,
    style_config: dict,
    video_width: int,
    video_height: int,
) -> list:
    """For karaoke style, all words in the group appear together on one line
    with \\kf tags so each word fills in sequence."""
    sc = style_config
    events = []

    group_start = group[0]["start"]
    group_end = group[-1]["end"]
    pos_y = int(video_height * sc["position_y_ratio"])
    pos_x = video_width // 2

    # Build a single dialogue line with all words and per-word \\kf tags
    text_parts = []
    for i, w in enumerate(group):
        word_duration_cs = max(int((w["end"] - w["start"]) * 100), 1)
        is_hl = w.get("highlight", False)
        if is_hl:
            hs = sc["highlight_scale"]
            text_parts.append(
                f"{{\\kf{word_duration_cs}\\fscx{hs}\\fscy{hs}}}{w['word']}"
            )
        else:
            text_parts.append(f"{{\\kf{word_duration_cs}}}{w['word']}")

    full_text = " ".join(text_parts)
    pos_override = f"{{\\pos({pos_x},{pos_y})\\an5\\fad(0,{sc['fade_out']})}}"

    line = (
        f"Dialogue: 1,{_ass_time(group_start)},{_ass_time(group_end)},"
        f"Default,,0,0,0,,{pos_override}{full_text}"
    )
    events.append(line)

    # Box behind
    if sc.get("box_enabled"):
        group_text = " ".join(w["word"] for w in group)
        events.insert(
            0,
            _create_box_event(
                group_text, group_start, group_end, sc, position=(pos_x, pos_y)
            ),
        )

    return events


# ---------------------------------------------------------------------------
# Main Generator
# ---------------------------------------------------------------------------

def generate_ass_subtitles(
    words: list,
    style: str = "hormozi",
    video_width: int = 1080,
    video_height: int = 1920,
    output_path: Optional[str] = None,
    fuente: Optional[str] = None,
    colores: Optional[dict] = None,
    palabras_por_pagina: Optional[int] = None,
) -> str:
    """Generate an ASS subtitle file with dynamic word-by-word animation.

    ``style`` can also be any template of the catalog (app/api/subtitulos/catalogo.json: impacto, clasico,
    karaoke, neon, caja, marcador, rebote, maquina, mrbeast, minimal, cine, sombra3d, glitch, burbuja);
    those are drawn by api/plantillas_ass.py with the brand font (``fuente``) and colors (``colores``).

    Parameters
    ----------
    words : list of dict
        Each dict must have ``word`` (str), ``start`` (float seconds),
        ``end`` (float seconds).  Optionally ``highlight`` (bool, default
        False) — if not provided the engine automatically highlights each
        word during its spoken time.
    style : str
        One of ``"hormozi"``, ``"beast"``, ``"minimal"``, ``"karaoke"``,
        ``"bouncy"``.
    video_width, video_height : int
        Target video resolution (default 1080x1920 for vertical/short-form).
    output_path : str or None
        If provided, the ASS content is written to this file path and the
        path is returned.  Otherwise the raw ASS string is returned.

    Returns
    -------
    str
        The file path (if *output_path* given) or the full ASS file content.
    """
    if (style or "").lower().strip() in plantillas_disponibles():
        return generar_ass_plantilla(words, style, video_width, video_height, output_path,
                                     fuente=fuente, colores=colores, palabras_por_pagina=palabras_por_pagina)
    sc = get_style_config(style)
    if fuente:
        sc["font_name"] = fuente
    vertical = is_vertical(video_width, video_height)
    if vertical:
        sc["margin_l"], sc["margin_r"] = subtitle_margins(video_width)
    header = create_ass_header(video_width, video_height, sc)

    # Ensure every word has a highlight field
    processed_words = []
    for w in words:
        pw = dict(w)
        if "highlight" not in pw:
            pw["highlight"] = False
        processed_words.append(pw)

    # Group words into display lines
    groups = group_words_by_line(
        processed_words,
        max_words_per_line=sc["max_words_per_line"],
        max_duration=sc["max_line_duration"],
    )

    events: list[str] = []
    pos_y = int(video_height * sc["position_y_ratio"])
    pos_x = video_width // 2
    if vertical:
        # Instagram + TikTok safe zone (see api/safe_zone.py)
        pos_x, pos_y = subtitle_anchor(video_width, video_height)

    for group in groups:
        group_start = group[0]["start"]
        group_end = group[-1]["end"]

        # --- Karaoke uses its own special builder ---
        if sc["animation_type"] == "karaoke":
            events.extend(
                _build_karaoke_line_events(group, sc, video_width, video_height)
            )
            continue

        # --- Box background for the whole group ---
        if sc.get("box_enabled"):
            group_text = " ".join(w["word"] for w in group)
            events.append(
                _create_box_event(
                    group_text, group_start, group_end, sc,
                    position=(pos_x, pos_y),
                )
            )

        # --- Individual word events ---
        num_words = len(group)
        # Calculate horizontal positions so words are centered as a line.
        # We approximate character width as font_size * 0.55 and space as
        # font_size * 0.25.
        char_w = sc["font_size"] * 0.55
        space_w = sc["font_size"] * 0.3

        word_widths = [len(w["word"]) * char_w for w in group]
        total_width = sum(word_widths) + space_w * (num_words - 1)

        # Starting x so the whole line is centered
        current_x = pos_x - total_width / 2

        for i, w in enumerate(group):
            # Each word is visible for the entire group duration so the line
            # doesn't flicker, but the highlight/animation fires at the word's
            # own start time.
            word_center_x = int(current_x + word_widths[i] / 2)

            # The word is highlighted during its own timing window.
            # We emit two events for highlighted words:
            # 1) The word in normal style for the full group duration
            # 2) The highlighted version layered on top only during the word's time

            is_hl = w.get("highlight", False)

            # Always emit the "normal" version spanning the full group
            normal_event = create_word_event(
                word_text=w["word"],
                start=group_start,
                end=group_end,
                style_config=sc,
                is_highlighted=False,
                position=(word_center_x, pos_y),
                video_width=video_width,
                video_height=video_height,
                word_index=i,
                layer=1,
            )
            events.append(normal_event)

            # Auto-highlight: every word gets a highlight flash during its
            # spoken time regardless of the highlight field (this is the
            # viral subtitle look — the current word always pops).
            hl_event = create_word_event(
                word_text=w["word"],
                start=w["start"],
                end=w["end"],
                style_config=sc,
                is_highlighted=True,
                position=(word_center_x, pos_y),
                video_width=video_width,
                video_height=video_height,
                word_index=i,
                layer=2,
            )
            events.append(hl_event)

            current_x += word_widths[i] + space_w

    # Assemble the full ASS content
    ass_content = header + "\n".join(events) + "\n"

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "w", encoding="utf-8-sig") as f:
            f.write(ass_content)
        return output_path

    return ass_content


# ---------------------------------------------------------------------------
# FFmpeg Burn-in
# ---------------------------------------------------------------------------

def burn_subtitles(
    video_path: str,
    ass_path: str,
    output_path: str,
) -> str:
    """Burn ASS subtitles into a video using ffmpeg.

    Runs:
        ffmpeg -i <video> -vf "ass=<subtitles>" -c:a copy <output>

    Parameters
    ----------
    video_path : str
        Path to the source video file.
    ass_path : str
        Path to the .ass subtitle file.
    output_path : str
        Path for the output video with burned-in subtitles.

    Returns
    -------
    str
        The *output_path* on success.

    Raises
    ------
    RuntimeError
        If ffmpeg exits with a non-zero return code.
    FileNotFoundError
        If the video or subtitle file does not exist.
    """
    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not os.path.isfile(ass_path):
        raise FileNotFoundError(f"ASS subtitle file not found: {ass_path}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    # Escape colons and backslashes in the ASS path for the ffmpeg filter
    # (on Windows paths contain backslashes and colons).
    escaped_ass = ass_path.replace("\\", "/").replace(":", "\\:")
    escaped_fonts = fuentes_dir().replace("\\", "/").replace(":", "\\:")

    cmd = [
        config.FFMPEG,
        "-y",
        "-i", video_path,
        "-vf", f"ass='{escaped_ass}':fontsdir='{escaped_fonts}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed (exit {result.returncode}):\n{result.stderr}"
        )

    return output_path


# ---------------------------------------------------------------------------
# Quick Demo / Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Example: generate subtitles for a short phrase
    sample_words = [
        {"word": "YOU", "start": 0.0, "end": 0.3},
        {"word": "NEED", "start": 0.3, "end": 0.55},
        {"word": "TO", "start": 0.55, "end": 0.7},
        {"word": "STOP", "start": 0.7, "end": 1.1},
        {"word": "MAKING", "start": 1.1, "end": 1.4},
        {"word": "EXCUSES", "start": 1.4, "end": 2.0},
        {"word": "AND", "start": 2.1, "end": 2.3},
        {"word": "START", "start": 2.3, "end": 2.6},
        {"word": "DOING", "start": 2.6, "end": 2.9},
        {"word": "THE", "start": 2.9, "end": 3.05},
        {"word": "WORK", "start": 3.05, "end": 3.5},
    ]

    for style_name in ("hormozi", "beast", "minimal", "karaoke", "bouncy"):
        out = f"demo_{style_name}.ass"
        generate_ass_subtitles(
            words=sample_words,
            style=style_name,
            output_path=out,
        )
        print(f"Generated {out}")
        info = preview_subtitle_style(style_name)
        print(f"  {info['name']}: {info['description'][:80]}...")
        print()
