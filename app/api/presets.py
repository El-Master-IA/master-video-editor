"""
Editing Presets
===============
Pre-defined editing presets that combine multiple effects and settings.
Each preset is a dict that the orchestrator uses to configure the pipeline.
"""

import copy
import logging
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Preset definitions
# ---------------------------------------------------------------------------

PRESETS: dict[str, dict] = {
    "dopaminico": {
        "name": "Dopaminico",
        "description": "Cortes rapidos, zoom, SFX, subtitulos dinamicos - maxima retencion",
        "cut_interval": 3,
        "subtitle_style": "hormozi",
        "enable_subtitles": True,
        "enable_broll": True,
        "enable_sfx": True,
        "enable_music": False,
        "vertical": True,
        "effects": ["dopamine_grade", "zoom_pulse_on_emphasis", "flash_transitions"],
        "zoom_on_emphasis": True,
        "zoom_factor": 1.15,
        "transition_type": "flash",
        "sfx_on_transitions": True,
        "color_grade": "dopamine",
        "speed_ramp_silence": True,
    },
    "storytelling": {
        "name": "Storytelling",
        "description": "Edicion suave, B-roll contextual, musica de fondo, subtitulos limpios",
        "cut_interval": 5,
        "subtitle_style": "minimal",
        "enable_subtitles": True,
        "enable_broll": True,
        "enable_sfx": False,
        "enable_music": True,
        "vertical": False,
        "effects": ["ken_burns_on_broll", "soft_transitions"],
        "zoom_on_emphasis": False,
        "transition_type": "crossfade",
        "color_grade": "cinematic",
    },
    "podcast": {
        "name": "Podcast",
        "description": "Cortes en silencios, subtitulos grandes, zoom en enfasis",
        "cut_interval": 4,
        "subtitle_style": "hormozi",
        "enable_subtitles": True,
        "enable_broll": False,
        "enable_sfx": True,
        "enable_music": False,
        "vertical": True,
        "effects": ["zoom_pulse_on_emphasis"],
        "zoom_on_emphasis": True,
        "zoom_factor": 1.2,
        "transition_type": "cut",
        "speed_ramp_silence": True,
        "color_grade": "warm",
    },
    "tutorial": {
        "name": "Tutorial",
        "description": "PIP, zoom en detalles, subtitulos claros, sin efectos exagerados",
        "cut_interval": 8,
        "subtitle_style": "minimal",
        "enable_subtitles": True,
        "enable_broll": False,
        "enable_sfx": False,
        "enable_music": False,
        "vertical": False,
        "effects": ["zoom_on_emphasis"],
        "zoom_on_emphasis": True,
        "zoom_factor": 1.5,
        "transition_type": "cut",
        "color_grade": None,
    },
    "meme_edit": {
        "name": "Meme Edit",
        "description": "Maximo caos: glitch, shake, SFX locos, speed ramps",
        "cut_interval": 2,
        "subtitle_style": "beast",
        "enable_subtitles": True,
        "enable_broll": True,
        "enable_sfx": True,
        "enable_music": True,
        "vertical": True,
        "effects": [
            "glitch_transitions",
            "shake_on_emphasis",
            "speed_ramps",
            "dopamine_grade",
        ],
        "zoom_on_emphasis": True,
        "zoom_factor": 1.3,
        "transition_type": "glitch",
        "sfx_on_transitions": True,
        "color_grade": "neon",
        "speed_ramp_silence": True,
    },
    "resumen_60s": {
        "name": "Resumen 60s",
        "description": "Comprime el video a ~60 segundos con los mejores momentos",
        "target_duration": 60,
        "subtitle_style": "hormozi",
        "enable_subtitles": True,
        "enable_broll": False,
        "enable_sfx": True,
        "enable_music": False,
        "vertical": True,
        "effects": ["dopamine_grade", "flash_transitions"],
        "zoom_on_emphasis": True,
        "transition_type": "flash",
        "color_grade": "dopamine",
        "auto_select_moments": True,
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_preset(name: str) -> Optional[dict]:
    """Get a preset by name.

    Returns a deep copy so callers can mutate freely, or None if the
    preset does not exist.
    """
    preset = PRESETS.get(name)
    if preset is None:
        logger.warning("Preset '%s' not found.", name)
        return None
    return copy.deepcopy(preset)


def list_presets() -> list[dict]:
    """List all available presets with id, name, and description."""
    return [
        {
            "id": key,
            "name": value["name"],
            "description": value["description"],
        }
        for key, value in PRESETS.items()
    ]


def merge_preset_with_options(preset_name: str, custom_options: dict) -> dict:
    """Get a preset and override with custom options.

    Custom options take precedence over preset defaults.
    If *preset_name* is not found, falls back to the 'dopaminico' preset.
    Returns a new dict (the original preset is not mutated).
    """
    preset = get_preset(preset_name)
    if preset is None:
        logger.info(
            "Preset '%s' not found, falling back to 'dopaminico'.", preset_name
        )
        preset = get_preset("dopaminico")

    preset.update(custom_options)
    return preset
