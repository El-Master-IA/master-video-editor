"""
Prompt Interpreter -- converts natural language editing instructions into
a structured edit plan using Gemini Flash.

This module bridges the gap between the user's creative intent and the
technical parameters the pipeline needs. It uses a fast, cheap Gemini model
(Flash) since no video upload is needed -- just text reasoning.
"""

import json
import logging
from typing import Any, Dict

import google.generativeai as genai

from . import config
from .presets import PRESETS, list_presets

logger = logging.getLogger(__name__)

_MODEL_NAME = "models/gemini-2.5-flash"


def _configure() -> None:
    api_key = config.get_api_key("GOOGLE_API_KEY")
    genai.configure(api_key=api_key)


_SYSTEM_PROMPT = """Eres un editor de video profesional con IA. Tu trabajo es interpretar instrucciones
de edicion en lenguaje natural y convertirlas en un plan de edicion estructurado (JSON).

## Presets disponibles:
{presets_info}

## Estilos de subtitulos disponibles:
- hormozi: Amarillo brillante, grande, estilo Alex Hormozi
- beast: Blanco con borde, estilo MrBeast
- minimal: Sutil, discreto
- karaoke: Cada palabra se ilumina al hablar
- bouncy: Con animacion de rebote

## Color grades disponibles:
- dopamine: Alto contraste, colores vibrantes
- cinematic: Tonos oscuros cinematicos
- warm: Tonos calidos
- cool: Tonos frios
- bw: Blanco y negro

## Informacion del video analizado:
- Duracion: {duration}s
- Resolucion: {width}x{height}
- Escenas detectadas: {scene_count}
- Palabras transcritas: {word_count}
- Silencios detectados: {silence_count}
- Muletillas detectadas: {filler_count}
- Idioma: {language}

## Instrucciones:
Analiza las instrucciones del usuario y genera un JSON con esta estructura exacta:
{{
  "preset": "nombre_preset o null",
  "color_grade": "estilo o null",
  "enable_subtitles": true/false,
  "subtitle_style": "estilo",
  "enable_broll": true/false,
  "enable_sfx": true/false,
  "enable_music": false,
  "vertical": true/false,
  "remove_silences": true/false,
  "remove_fillers": true/false,
  "cut_interval": 3,
  "zoom_on_emphasis": true/false,
  "quality": "high/medium/low",
  "broll_queries": [
    {{"query": "descripcion del b-roll", "start": 5.0, "end": 8.0}},
  ],
  "sfx_descriptions": [
    {{"description": "tipo de efecto sonoro", "duration": 1.0}},
  ],
  "explanation": "Explicacion breve de las decisiones tomadas"
}}

Reglas:
- Si el usuario pide un preset especifico, usa sus valores como base pero ajusta segun instrucciones adicionales
- Si no se menciona un aspecto, usa valores sensatos por defecto
- broll_queries debe tener queries relevantes al contenido del video
- Los timestamps de broll deben estar dentro de la duracion del video
- Responde SOLO con el JSON, sin texto adicional
"""


def interpret_editing_prompt(
    analysis_data: dict,
    user_prompt: str,
) -> Dict[str, Any]:
    """Interpret user editing instructions and return a structured edit plan.

    Uses Gemini Flash for fast, cheap text-only inference.
    """
    _configure()

    # Build context from analysis
    gemini_data = analysis_data.get("gemini") or {}
    video_info = analysis_data.get("video_info", {})
    presets_info = "\n".join(
        f"- {pid}: {p['description']}" for pid, p in PRESETS.items()
    )

    system = _SYSTEM_PROMPT.format(
        presets_info=presets_info,
        duration=round(analysis_data.get("duration", 0), 1),
        width=video_info.get("width", 0),
        height=video_info.get("height", 0),
        scene_count=len(gemini_data.get("scenes", [])),
        word_count=len(analysis_data.get("transcription", [])),
        silence_count=len(analysis_data.get("silences", [])),
        filler_count=len(analysis_data.get("fillers", [])),
        language=analysis_data.get("language", "auto"),
    )

    model = genai.GenerativeModel(
        _MODEL_NAME,
        system_instruction=system,
    )

    response = model.generate_content(
        f"Instrucciones del usuario:\n\n{user_prompt}",
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            temperature=0.3,
        ),
    )

    try:
        edit_plan = json.loads(response.text)
    except json.JSONDecodeError:
        # Try to extract JSON from response
        text = response.text.strip()
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            edit_plan = json.loads(text[start:end])
        else:
            raise ValueError(f"Gemini did not return valid JSON: {text[:200]}")

    # Validate and set defaults
    defaults = {
        "preset": None,
        "color_grade": "dopamine",
        "enable_subtitles": True,
        "subtitle_style": "hormozi",
        "enable_broll": True,
        "enable_sfx": True,
        "enable_music": False,
        "vertical": True,
        "remove_silences": True,
        "remove_fillers": True,
        "cut_interval": 3,
        "zoom_on_emphasis": True,
        "quality": "high",
        "broll_queries": [],
        "sfx_descriptions": [],
        "explanation": "",
    }
    for key, default in defaults.items():
        if key not in edit_plan:
            edit_plan[key] = default

    logger.info("Edit plan interpreted: preset=%s, broll=%d queries, sfx=%d",
                edit_plan.get("preset"), len(edit_plan.get("broll_queries", [])),
                len(edit_plan.get("sfx_descriptions", [])))

    return edit_plan
