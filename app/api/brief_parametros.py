"""
Del brief a los parámetros de edición (solo librería estándar: lo importa tools/editar.py sin el entorno).

    brief (perfil/brief.json)  +  línea elegida (lineas/lineas.json)  ->  parámetros para /prepare y /export

Orden de prioridad: lo que se pida en la línea de comandos > ajustes de la línea en el brief > edición general
del brief > valores por defecto de la línea.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parents[2]
LINEAS_JSON = RAIZ / "lineas" / "lineas.json"
BRIEF_POR_DEFECTO = RAIZ / "perfil" / "brief.json"


class BriefError(ValueError):
    pass


def cargar_lineas() -> dict:
    datos = json.loads(LINEAS_JSON.read_text(encoding="utf-8"))
    return {k: v for k, v in datos.items() if not k.startswith("_")}


def cargar_brief(ruta: Optional[Path] = None) -> Optional[dict]:
    ruta = Path(ruta) if ruta else BRIEF_POR_DEFECTO
    if not ruta.is_file():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BriefError(f"{ruta} no es JSON válido: {exc}") from exc


def linea_elegida(brief: Optional[dict], linea: Optional[str]) -> str:
    lineas = cargar_lineas()
    if linea:
        if linea not in lineas:
            raise BriefError(f"Línea desconocida: {linea}. Hay: {', '.join(lineas)}")
        return linea
    if brief:
        if brief.get("linea_por_defecto") in lineas:
            return brief["linea_por_defecto"]
        for item in brief.get("lineas") or []:
            if item.get("id") in lineas:
                return item["id"]
    return "reel-hablado"


def parametros(brief: Optional[dict], linea: Optional[str] = None) -> dict:
    """Parámetros de edición ya resueltos para una línea."""
    lid = linea_elegida(brief, linea)
    base = dict(cargar_lineas()[lid])
    brief = brief or {}
    ed = brief.get("edicion") or {}
    subs = ed.get("subtitulos") or {}
    musica = ed.get("musica") or {}
    motion = ed.get("motion") or {}
    marca = brief.get("marca") or {}
    item = next((x for x in brief.get("lineas") or [] if x.get("id") == lid), {})
    ajustes = item.get("ajustes") or {}

    def elegir(*vals):
        for v in vals:
            if v is not None:
                return v
        return None

    colores_marca = marca.get("colores") or {}
    colores_subs = subs.get("colores") or {}
    if not colores_subs and subs.get("usar_colores_de_marca") and colores_marca.get("acento"):
        colores_subs = {"activo": colores_marca["acento"]}

    motion_lista = list(base.get("motion", []))
    if motion:
        motion_lista = [k for k in ("intro", "lower_third", "cta", "texto_en_pantalla") if motion.get(k)]

    return {
        "linea": lid,
        "linea_nombre": base.get("nombre", lid),
        "guia": f"lineas/{lid}.md",
        "formato": elegir(item.get("formato"), base.get("formato")),
        "redes": item.get("redes") or base.get("redes", []),
        "duracion_s": base.get("duracion_s"),
        "velocidad": float(elegir(ajustes.get("velocidad"), ed.get("velocidad"), base.get("velocidad"), 1.0)),
        "estilo": elegir(ajustes.get("subtitulos"), subs.get("plantilla"), base.get("subtitulos"), "impacto"),
        "palabras_por_pagina": elegir(ajustes.get("palabras_por_pagina"), subs.get("palabras_por_pagina"),
                                      base.get("palabras_por_pagina")),
        "fuente": subs.get("fuente") or None,
        "colores": colores_subs or None,
        "color": elegir(ajustes.get("color"), ed.get("look_color"), base.get("color"), "none"),
        "musica": bool(elegir(ajustes.get("musica"), musica.get("usar"), base.get("musica"), False)),
        "musica_estilo": musica.get("estilo"),
        "volumen_musica": float(elegir(ajustes.get("volumen_musica"), musica.get("volumen"), base.get("volumen_musica"), 0.12)),
        "sfx": bool(elegir(ajustes.get("sfx"), ed.get("sfx"), base.get("sfx"), False)),
        "broll_por_minuto": elegir(ajustes.get("broll_por_minuto"), ed.get("broll_por_minuto"), base.get("broll_por_minuto"), 0),
        "motion": motion_lista,
        "motor_motion": brief.get("motor_motion") or "hyperframes",
        "muletillas": list(brief.get("muletillas_propias") or []),
        "idioma": brief.get("idioma") or "es",
        "silencio_min_ms": int(1000 * float(elegir(ajustes.get("silencio_max_s"), base.get("silencio_max_s"), 0.5))),
        "referencias": item.get("referencias") or [],
        "proveedores_permitidos": (brief.get("proveedores") or {}).get("permitidos") or [],
        "tope_gasto_usd": (brief.get("proveedores") or {}).get("tope_gasto_usd_mes", 0),
    }
