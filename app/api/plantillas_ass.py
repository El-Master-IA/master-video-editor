"""
Plantillas de subtítulos del catálogo (app/api/subtitulos/catalogo.json) dibujadas con ASS (libass + FFmpeg).

Cada plantilla se arma como eventos ASS de página completa: el texto entero de la página va en un solo evento
y la palabra que suena cambia de estilo con etiquetas en línea. Así libass maqueta y parte las líneas, y las
palabras no se montan unas sobre otras. Las palabras que todavía no deben verse van con alfa total, de modo que
la línea no se mueve cuando aparecen.

Modos:
  activa   todas las palabras visibles, la que suena cambia (color, caja, neón, sombra, glitch, pop)
  aparece  las palabras aparecen cuando suenan (rebote)
  frase    la página completa sin palabra activa (clásico, minimal, cine, burbuja)
  karaoke  relleno progresivo con \\kf
  letras   máquina de escribir, letra por letra

Las fuentes viven en app/fuentes/ (Google Fonts, OFL); FFmpeg las carga con fontsdir (ver fuentes_dir()).
"""

from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .safe_zone import SUBTITLE_BOTTOM, is_vertical, subtitle_anchor, subtitle_margins

CATALOGO_PATH = Path(__file__).resolve().parent / "subtitulos" / "catalogo.json"
FUENTES_DIR = Path(__file__).resolve().parents[1] / "fuentes"

MAX_PAUSA_EN_PAGINA = 0.6   # una pausa más larga abre página nueva
MAX_DURACION_PAGINA = 3.0
COLA_PAGINA = 0.25          # la última palabra queda un poco en pantalla
SEP = " \\h"                # espacio normal + uno duro: las fuentes gruesas con contorno quedan pegadas


def fuentes_dir() -> str:
    """Carpeta de fuentes que FFmpeg le pasa a libass (fontsdir)."""
    return str(FUENTES_DIR)


@lru_cache(maxsize=1)
def cargar_catalogo() -> dict:
    datos = json.loads(CATALOGO_PATH.read_text(encoding="utf-8"))
    return {k: v for k, v in datos.items() if not k.startswith("_")}


def plantillas_disponibles() -> list:
    """Claves de las plantillas que el motor ASS dibuja de verdad."""
    return [k for k, v in cargar_catalogo().items() if v.get("ass", {}).get("disponible")]


def es_plantilla(nombre: str) -> bool:
    return (nombre or "").lower().strip() in cargar_catalogo()


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def color_ass(hex_color: str, alfa: int = 0) -> str:
    """'#RRGGBB' (o '#RRGGBBAA') -> '&HAABBGGRR' (formato de estilo ASS)."""
    h = (hex_color or "#FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    if len(h) == 8:
        alfa = 255 - int(h[6:8], 16)
    return f"&H{alfa:02X}{b:02X}{g:02X}{r:02X}"


def _c(hex_color: str) -> str:
    """Color para etiquetas en línea (\\1c, \\3c, \\4c): '&HBBGGRR&'."""
    return "&H" + color_ass(hex_color)[4:] + "&"


def tiempo_ass(seg: float) -> str:
    seg = max(0.0, seg)
    cs_total = int(round(seg * 100))
    h, resto = divmod(cs_total, 360000)
    m, resto = divmod(resto, 6000)
    s, cs = divmod(resto, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def limpiar(texto: str) -> str:
    """ASS usa llaves y barra invertida como control: se reemplazan."""
    return (texto or "").replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def paginar(palabras: list, por_pagina: int) -> list:
    """Agrupa palabras en páginas: N palabras, sin pausas largas adentro ni páginas eternas."""
    paginas, actual = [], []
    for w in palabras:
        if actual and (
            len(actual) >= por_pagina
            or w["start"] - actual[-1]["end"] > MAX_PAUSA_EN_PAGINA
            or w["end"] - actual[0]["start"] > MAX_DURACION_PAGINA
        ):
            paginas.append(actual)
            actual = []
        actual.append(w)
    if actual:
        paginas.append(actual)
    return paginas


def _normalizar(palabras: list) -> list:
    out = []
    for w in palabras:
        texto = limpiar(str(w.get("word", w.get("palabra", ""))))
        if not texto:
            continue
        ini = float(w.get("start", w.get("inicio", 0.0)))
        fin = float(w.get("end", w.get("fin", ini + 0.2)))
        out.append({"word": texto, "start": ini, "end": max(fin, ini + 0.04)})
    out.sort(key=lambda x: x["start"])
    return out


# ---------------------------------------------------------------------------
# Generador
# ---------------------------------------------------------------------------

def generar_ass_plantilla(
    palabras: list,
    plantilla: str,
    ancho: int = 1080,
    alto: int = 1920,
    salida: Optional[str] = None,
    fuente: Optional[str] = None,
    colores: Optional[dict] = None,
    palabras_por_pagina: Optional[int] = None,
) -> str:
    """Genera el ASS de una plantilla del catálogo. Devuelve la ruta (si hay `salida`) o el contenido."""
    clave = (plantilla or "").lower().strip()
    cat = cargar_catalogo()
    if clave not in cat:
        raise ValueError(f"Plantilla desconocida: {plantilla}. Hay: {', '.join(sorted(cat))}")
    meta = cat[clave]
    ass = meta.get("ass", {})
    if not ass.get("disponible"):
        raise ValueError(f"La plantilla '{clave}' no se puede dibujar con ASS: {ass.get('diferencias', '')}")

    defectos = meta.get("defectos", {})
    col = {**defectos.get("colores", {}), **(colores or {})}
    por_pagina = int(palabras_por_pagina or defectos.get("palabrasPorPagina", 3))
    escala = min(ancho, alto) / 1080
    tam = max(12, int(ass.get("tamano", 70) * escala))
    borde = round(ass.get("borde", 4) * escala, 1)
    sombra = round(ass.get("sombra", 0) * escala, 1)
    nombre_fuente = fuente or ass.get("fuente", "Poppins Bold")
    modo, efecto = ass.get("modo", "activa"), ass.get("efecto", "ninguno")

    vertical = is_vertical(ancho, alto)
    if vertical:
        x, y = subtitle_anchor(ancho, alto)
        ml, mr = subtitle_margins(ancho)
        if ass.get("abajo"):
            y = int(alto * SUBTITLE_BOTTOM)
    else:
        x, y = ancho // 2, int(alto * (0.93 if ass.get("abajo") else 0.88))
        ml = mr = int(ancho * 0.08)

    def texto(w):
        t = w["word"]
        if defectos.get("mayusculas"):
            return t.upper()
        if ass.get("minusculas"):
            return t.lower()
        return t

    blanco, activo, negro = col.get("texto", "#FFFFFF"), col.get("activo", "#FFE500"), col.get("borde", "#000000")

    estilos = [
        f"Style: Base,{nombre_fuente},{tam},{color_ass(blanco)},{color_ass(activo)},{color_ass(negro)},"
        f"{color_ass('#000000', 96)},0,0,0,0,100,100,0,0,1,{borde},{sombra},2,{ml},{mr},0,1",
        # caja / marcador: BorderStyle 3 (caja opaca por tramo de texto; el color sale de \3c)
        f"Style: Caja,{nombre_fuente},{tam},{color_ass(blanco)},{color_ass(activo)},{color_ass(activo)},"
        f"{color_ass('#000000', 255)},0,0,0,0,100,100,0,0,3,{max(6, round(12 * escala))},0,2,{ml},{mr},0,1",
        f"Style: Globo,{nombre_fuente},{tam},{color_ass(col.get('texto', '#111111'))},{color_ass(activo)},"
        f"{color_ass(col.get('borde', '#FFFFFF'))},{color_ass('#000000', 255)},0,0,0,0,100,100,0,0,3,{borde},0,2,{ml},{mr},0,1",
        # karaoke: \kf rellena de Secondary (sin cantar) a Primary (cantada)
        f"Style: Karaoke,{nombre_fuente},{tam},{color_ass(activo)},{color_ass(blanco)},{color_ass(negro)},"
        f"{color_ass('#000000', 96)},0,0,0,0,100,100,0,0,1,{borde},{sombra},2,{ml},{mr},0,1",
    ]
    cabecera = (
        "[Script Info]\n"
        f"; Plantilla de subtítulos: {meta.get('nombre', clave)}\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {ancho}\nPlayResY: {alto}\n"
        "WrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n" + "\n".join(estilos) + "\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    eventos: list = []

    def evento(capa, ini, fin, estilo, cuerpo, pos=(x, y)):
        if fin - ini < 0.01:
            return
        eventos.append(f"Dialogue: {capa},{tiempo_ass(ini)},{tiempo_ass(fin)},{estilo},,0,0,0,,"
                       f"{{\\an2\\pos({pos[0]},{pos[1]})}}{cuerpo}")

    ws = _normalizar(palabras)
    paginas = paginar(ws, por_pagina)
    alternos = ass.get("alternos") or []
    invisible = "\\1a&HFF&\\3a&HFF&\\4a&HFF&"

    for p_idx, pag in enumerate(paginas):
        ini_pag = pag[0]["start"]
        sig = paginas[p_idx + 1][0]["start"] if p_idx + 1 < len(paginas) else None
        fin_pag = pag[-1]["end"] + COLA_PAGINA
        if sig is not None:
            fin_pag = max(pag[-1]["end"], min(fin_pag, sig))

        if modo == "frase":
            frase = " ".join(texto(w) for w in pag)
            if efecto == "globo":
                evento(1, ini_pag, fin_pag, "Globo", f"{{\\fad(80,60)}}{frase}")
            else:
                fad = "\\fad(200,200)" if efecto == "fundido" else "\\fad(60,60)"
                evento(1, ini_pag, fin_pag, "Base", f"{{{fad}}}{frase}")
            continue

        if modo == "karaoke":
            partes = []
            for i, w in enumerate(pag):
                fin_w = pag[i + 1]["start"] if i + 1 < len(pag) else w["end"]
                cs = max(1, int(round((fin_w - w["start"]) * 100)))
                partes.append(f"{{\\kf{cs}}}{texto(w)}")
            evento(1, ini_pag, fin_pag, "Karaoke", "{\\fad(0,80)}" + " ".join(partes))
            continue

        if modo == "letras":
            frase = " ".join(texto(w) for w in pag)
            dur = max(0.2, (fin_pag - ini_pag) * 0.85)
            n = len(frase)
            por_letra = dur / max(n, 1)
            k = max(1, math.ceil(0.04 / por_letra))  # nunca menos de 40 ms por evento
            t, mostradas = ini_pag, 0
            while mostradas < n:
                mostradas = min(n, mostradas + k)
                t_fin = fin_pag if mostradas >= n else min(fin_pag, t + k * por_letra)
                visible, oculto = frase[:mostradas], frase[mostradas:]
                cursor = f"{{\\1c{_c(activo)}}}|" if mostradas < n else ""
                cuerpo = visible + cursor + (f"{{{invisible}}}{oculto}" if oculto else "")
                evento(1, t, t_fin, "Base", cuerpo)
                t = t_fin
            continue

        # modos "activa" y "aparece": un evento por estado (qué palabra suena)
        for i, w in enumerate(pag):
            t0 = ini_pag if i == 0 else w["start"]
            t1 = pag[i + 1]["start"] if i + 1 < len(pag) else fin_pag
            if t1 - t0 < 0.01:
                continue
            base, encima, glitch_r, glitch_c = [], [], [], []
            for j, wj in enumerate(pag):
                tx = texto(wj)
                color_j = alternos[j % len(alternos)] if alternos else blanco
                if modo == "aparece" and j > i:
                    base.append(f"{{{invisible}}}{tx}")
                    continue
                if j != i:
                    if efecto == "neon":
                        base.append(f"{{\\1c{_c('#FFFFFF')}\\3c{_c(activo)}\\3a&H90&\\blur4}}{tx}")
                    else:
                        base.append(f"{{\\1c{_c(color_j)}\\3c{_c(negro)}\\shad0\\fscx100\\fscy100}}{tx}")
                    encima.append(f"{{{invisible}}}{tx}")
                    glitch_r.append(f"{{{invisible}}}{tx}")
                    glitch_c.append(f"{{{invisible}}}{tx}")
                    continue
                # palabra activa
                if efecto == "pop":
                    c_act = color_j if alternos else activo
                    base.append(f"{{\\1c{_c(c_act)}\\3c{_c(negro)}\\fscx118\\fscy118\\t(0,120,\\fscx108\\fscy108)}}{tx}")
                elif efecto == "neon":
                    base.append(f"{{\\1c{_c('#FFFFFF')}\\3c{_c(activo)}\\3a&H00&\\bord{borde + 3}\\blur10}}{tx}")
                elif efecto == "sombra3d":
                    base.append(f"{{\\1c{_c(activo)}\\3c{_c(negro)}\\4c{_c(negro)}\\4a&H00&\\shad{round(8 * escala, 1)}}}{tx}")
                elif efecto in ("caja", "marcador"):
                    base.append(f"{{\\1c{_c(blanco)}\\3c{_c(negro)}}}{tx}")
                    alfa_caja = "&H00&" if efecto == "caja" else "&H30&"
                    encima.append(f"{{\\1c{_c('#111111')}\\1a&H00&\\3c{_c(activo)}\\3a{alfa_caja}}}{tx}")
                elif efecto == "glitch":
                    base.append(f"{{\\1c{_c(blanco)}\\3c{_c(negro)}}}{tx}")
                    glitch_r.append(f"{{\\1c{_c('#FF2A6D')}\\1a&H50&\\3a&HFF&\\4a&HFF&}}{tx}")
                    glitch_c.append(f"{{\\1c{_c('#05FFF0')}\\1a&H50&\\3a&HFF&\\4a&HFF&}}{tx}")
                else:
                    base.append(f"{{\\1c{_c(activo)}\\3c{_c(negro)}}}{tx}")
            evento(1, t0, t1, "Base", SEP.join(base))
            if efecto in ("caja", "marcador"):
                evento(2, t0, t1, "Caja", SEP.join(encima))
            if efecto == "glitch":
                d = max(3, round(6 * escala))
                evento(2, t0, t1, "Base", "{\\bord0\\shad0}" + SEP.join(glitch_r), pos=(x + d, y))
                evento(2, t0, t1, "Base", "{\\bord0\\shad0}" + SEP.join(glitch_c), pos=(x - d, y))

    contenido = cabecera + "\n".join(eventos) + "\n"
    if salida:
        os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
        with open(salida, "w", encoding="utf-8-sig") as f:
            f.write(contenido)
        return salida
    return contenido
