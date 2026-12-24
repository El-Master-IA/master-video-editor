"""
Modo sin LLM: lo que Gemini haría, resuelto con reglas simples sobre la transcripción.

Se usa cuando no hay GOOGLE_API_KEY o cuando EDITOR_SIN_LLM=1. El video sale igual (cortes, subtítulos, color,
música); el b-roll sale de palabras clave de lo que se dice en vez de lo que Gemini ve en la imagen.
"""

from __future__ import annotations

import re
from typing import List, Sequence

VACIAS = set("""
a al algo algunos ante antes aqui aquí asi así aun aún cada casi como cómo con contra cual cuál cuando cuándo
de del desde donde dónde dos el él ella ellas ellos en entre era eres es esa ese eso esta está estas este esto
estos fue fueron ha hace hacer hay he la las le les lo los mas más me mi mis mucho muy nada ni no nos nosotros o
otra otro para pero poco por porque que qué quien se sea ser si sí sin sobre solo son su sus también tan tanto
te tener tengo tiene tienen todo todos tu tú tus un una uno unos va vamos voy y ya yo the and you that this with
for are was have your what just like
""".split())


def _limpia(w: str) -> str:
    return re.sub(r"[^\wáéíóúñü]", "", (w or "").lower())


def sugerencias_broll(palabras: Sequence[dict], cada: float = 8.0, maximo: int = 6, dur: float = 3.0,
                      respetar_gancho: float = 3.0) -> List[dict]:
    """Una sugerencia de b-roll por ventana de `cada` segundos, con la palabra más significativa que se dice ahí.

    Nunca sobre el gancho (primeros `respetar_gancho` s).
    """
    if not palabras:
        return []
    fin = float(palabras[-1]["end"])
    out: List[dict] = []
    t = respetar_gancho
    usadas: set = set()
    while t < fin - dur and len(out) < maximo:
        ventana = [w for w in palabras if t <= float(w["start"]) < t + cada]
        candidatas = [(len(_limpia(w["word"])), w) for w in ventana
                      if len(_limpia(w["word"])) >= 5 and _limpia(w["word"]) not in VACIAS
                      and _limpia(w["word"]) not in usadas]
        if candidatas:
            _, w = max(candidatas, key=lambda x: x[0])
            q = _limpia(w["word"])
            usadas.add(q)
            ini = float(w["start"])
            out.append({"start": round(ini, 2), "end": round(ini + dur, 2), "query": q, "keywords": [q],
                        "origen": "heuristica"})
        t += cada
    return out


def analisis_sin_llm(palabras: Sequence[dict]) -> dict:
    """Mismo formato que gemini_vision.analyze_video, sin escenas."""
    return {"scenes": [], "key_moments": [], "broll_suggestions": sugerencias_broll(palabras), "modo": "sin_llm"}
