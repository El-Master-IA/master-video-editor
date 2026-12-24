"""
Línea de tiempo después de los cortes.

Los subtítulos se generan sobre el video original, pero se queman sobre el video ya cortado (sin silencios ni
muletillas). Sin remapear, se desfasan un poco más en cada corte. `mapear` pasa un tiempo del original al
video cortado y `remapear_ass` reescribe un .ass completo con esos tiempos.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence, Tuple

Segmentos = Sequence[Tuple[float, float]]

_TIEMPO = re.compile(r"^(\d+):(\d{2}):(\d{2})\.(\d{2})$")


def mapear(t: float, segmentos: Segmentos) -> float:
    """Tiempo del original -> tiempo del video cortado.

    Es una función continua y no decreciente: dentro de un tramo conservado avanza igual que el original;
    dentro de un tramo quitado se queda quieta en el punto del corte.
    """
    total = 0.0
    for ini, fin in segmentos:
        if t <= ini:
            break
        total += min(t, fin) - ini
    return total


def duracion(segmentos: Segmentos) -> float:
    return sum(fin - ini for ini, fin in segmentos)


def _a_seg(txt: str) -> float:
    m = _TIEMPO.match(txt.strip())
    if not m:
        raise ValueError(f"Tiempo ASS inválido: {txt}")
    h, mi, s, cs = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + cs / 100


def _a_ass(seg: float) -> str:
    cs_total = int(round(max(0.0, seg) * 100))
    h, resto = divmod(cs_total, 360000)
    m, resto = divmod(resto, 6000)
    s, cs = divmod(resto, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def remapear_lineas(lineas: Iterable[str], segmentos: Segmentos) -> list:
    """Reescribe las líneas Dialogue con tiempos del video cortado; quita las que quedan en cero."""
    out = []
    for linea in lineas:
        if not linea.startswith("Dialogue:"):
            out.append(linea)
            continue
        cabeza, resto = linea.split(":", 1)
        partes = resto.split(",", 9)
        if len(partes) < 10:
            out.append(linea)
            continue
        ini, fin = mapear(_a_seg(partes[1]), segmentos), mapear(_a_seg(partes[2]), segmentos)
        if fin - ini < 0.02:
            continue  # el evento caía entero en un tramo cortado
        partes[1], partes[2] = _a_ass(ini), _a_ass(fin)
        out.append(cabeza + ":" + ",".join(partes))
    return out


def remapear_ass(ass_entrada: str, segmentos: Segmentos, ass_salida: Optional[str] = None) -> str:
    """Copia el .ass con los tiempos del video cortado. Devuelve la ruta de salida."""
    salida = ass_salida or re.sub(r"\.ass$", "", ass_entrada) + ".cortado.ass"
    with open(ass_entrada, encoding="utf-8-sig") as f:
        lineas = f.read().splitlines()
    with open(salida, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(remapear_lineas(lineas, segmentos)) + "\n")
    return salida
