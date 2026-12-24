"""
Corte fino y QA de voz: muletillas, repeticiones, tropiezos (reinicios), palabras estiradas, pausas largas,
lo que se dijo fuera del guion y subtítulos alineados al guion exacto.

Trabaja sobre la transcripción palabra por palabra ([{word, start, end}], tiempos del video original), así
cada hallazgo se puede cortar exacto. No llama a ningún servicio: es la misma lógica con la que se revisan
las tomas reales antes de montar, pasada a funciones puras para que el editor y tools/qa_audio.py la usen.
"""

from __future__ import annotations

import difflib
import re
from typing import Iterable, List, Optional, Sequence

# Sonidos de relleno: se cortan siempre. Las muletillas propias de cada persona llegan del brief.
MULETILLAS = {"eh", "ehh", "eeh", "em", "emm", "mm", "mmm", "hmm", "ah", "um", "uh", "erm"}
# Palabras que a veces son muletilla y a veces no ("este video", "bueno es bueno"): solo se reportan,
# salvo que la persona las ponga como muletillas propias en su brief.
MULETILLAS_DUDOSAS = {"este", "osea", "pues", "bueno", "digamos", "tipo", "vale", "aja", "ajá"}
MULETILLAS_FRASE: set = set()
MULETILLAS_FRASE_DUDOSAS = {"o sea", "como que", "es que", "you know", "i mean"}
NUM = {"1": "uno", "2": "dos", "3": "tres", "4": "cuatro", "5": "cinco", "6": "seis", "7": "siete",
       "8": "ocho", "9": "nueve", "10": "diez", "12": "doce", "20": "veinte", "100": "cien"}


def norm(texto: str) -> str:
    return re.sub(r"[^\wáéíóúñü]", "", (texto or "").lower())


def clave(texto: str) -> str:
    n = norm(texto)
    return NUM.get(n, n)


def _p(w: dict) -> tuple:
    return w.get("word", w.get("w", "")), float(w.get("start", w.get("s", 0))), float(w.get("end", w.get("e", 0)))


def _hallazgo(tipo: str, texto: str, desde: float, hasta: float, **extra) -> dict:
    return {"tipo": tipo, "texto": texto, "desde": round(desde, 3), "hasta": round(hasta, 3), **extra}


# ---------------------------------------------------------------------------
# Detecciones sobre la transcripción
# ---------------------------------------------------------------------------

def detectar_muletillas(palabras: Sequence[dict], extra: Iterable[str] = (), guion: str = "") -> List[dict]:
    """Muletillas sueltas y de varias palabras. Si una palabra está en el guion, no es muletilla."""
    extra = [e.strip().lower() for e in extra if e and e.strip()]
    sueltas = MULETILLAS | {norm(e) for e in extra if " " not in e}
    frases = MULETILLAS_FRASE | {e for e in extra if " " in e}
    en_guion = {norm(x) for x in guion.split()} if guion else set()
    out = []
    for w in palabras:
        t, a, b = _p(w)
        n = norm(t)
        if n in en_guion:
            continue
        if n in sueltas:
            out.append(_hallazgo("muletilla", t, a, b))
        elif n in MULETILLAS_DUDOSAS:
            out.append(_hallazgo("posible_muletilla", t, a, b))
    for frase in frases | (MULETILLAS_FRASE_DUDOSAS - frases):
        partes = [norm(x) for x in frase.split()]
        k = len(partes)
        for i in range(len(palabras) - k + 1):
            if [norm(_p(palabras[i + j])[0]) for j in range(k)] == partes:
                if guion and " ".join(partes) in " ".join(norm(x) for x in guion.split()):
                    continue
                tipo = "muletilla" if frase in frases else "posible_muletilla"
                out.append(_hallazgo(tipo, frase, _p(palabras[i])[1], _p(palabras[i + k - 1])[2]))
    return sorted(out, key=lambda h: h["desde"])


def detectar_repeticiones(palabras: Sequence[dict]) -> List[dict]:
    """La misma palabra dos veces seguidas ("los los"): se corta la primera."""
    out = []
    for i in range(1, len(palabras)):
        t0, a0, _ = _p(palabras[i - 1])
        t1, _, b1 = _p(palabras[i])
        n = norm(t1)
        if n and len(n) > 1 and n == norm(t0):
            out.append(_hallazgo("repeticion", f"{t0} {t1}", a0, _p(palabras[i])[1]))
    return out


def detectar_estiradas(palabras: Sequence[dict], max_seg: float = 0.75, max_letras: int = 9) -> List[dict]:
    """Palabra corta que dura demasiado: suele esconder un "eeeh" o un tropiezo."""
    out = []
    for w in palabras:
        t, a, b = _p(w)
        if b - a > max_seg and len(norm(t)) <= max_letras:
            out.append(_hallazgo("estirada", t, a, b, motivo=f"{b - a:.2f} s para '{t}'"))
    return out


def pausas_largas(palabras: Sequence[dict], umbral: float = 0.6, aire: float = 0.09) -> List[dict]:
    """Pausas dentro del habla; el corte sugerido deja `aire` a cada lado."""
    out = []
    for w0, w1 in zip(palabras, palabras[1:]):
        fin0, ini1 = _p(w0)[2], _p(w1)[1]
        if ini1 - fin0 > umbral:
            out.append(_hallazgo("pausa_larga", "", fin0, ini1, corte_sugerido=[round(fin0 + aire, 3), round(ini1 - aire, 3)]))
    return out


def bloques_de_voz(palabras: Sequence[dict], silencio: float = 0.12) -> List[dict]:
    """Agrupa palabras en bloques de voz continua (separados por silencios de al menos `silencio` s)."""
    bloques: List[dict] = []
    for w in palabras:
        t, a, b = _p(w)
        if bloques and a - bloques[-1]["b"] <= silencio:
            bloques[-1]["b"] = b
            bloques[-1]["palabras"].append((norm(t), a))
        else:
            bloques.append({"a": a, "b": b, "palabras": [(norm(t), a)]})
    for bl in bloques:
        bl["texto"] = "".join(p for p, _ in bl["palabras"])
    return bloques


def detectar_reinicios(bloques: Sequence[dict], guion: str = "", max_hueco: float = 1.2) -> List[dict]:
    """Tropiezos: el final de un bloque se repite al inicio del siguiente ("respondes con he… respondes con hechos").

    Compara por letras (tolera que la transcripción corte distinto). Si el guion repite esa frase a propósito,
    no cuenta. El corte va desde la palabra donde arranca el intento fallido hasta justo antes del bloque siguiente.
    """
    guion_n = norm(guion.replace(" ", "")) if guion else ""
    out = []
    for i in range(len(bloques) - 1):
        ta, pa, a = bloques[i]["texto"], bloques[i]["palabras"], bloques[i]["a"]
        siguiente = bloques[i + 1]
        tb, c = siguiente["texto"], siguiente["a"]
        if len(ta) < 4 or c - bloques[i]["b"] > max_hueco:
            continue
        mejor, mejor_r = 0, 0.0
        for k in range(8, len(ta) + 1):
            r = max((difflib.SequenceMatcher(None, ta[-k:], tb[:k + d]).ratio()
                     for d in range(-3, 4) if 0 < k + d <= len(tb)), default=0)
            if r >= 0.75 and r > mejor_r + 0.02:
                mejor, mejor_r = k, r
        if not mejor:
            continue
        repetido = ta[-mejor:]
        if guion_n and guion_n.count(repetido[-6:]) >= 2:
            continue
        corte_char, acum, ini = len(ta) - mejor, 0, a
        for p, t0 in pa:
            if acum + len(p) > corte_char:
                ini = t0
                break
            acum += len(p)
        desde, hasta = round(max(a, ini) - 0.04, 3), round(c - 0.03, 3)
        if hasta > desde:
            out.append(_hallazgo("reinicio", repetido, desde, hasta, repite_en=tb[:mejor + 6],
                                 corte_sugerido=[desde, hasta]))
    return out


def comparar_con_guion(palabras: Sequence[dict], guion: str) -> List[dict]:
    """Lo que se dijo fuera del guion, lo que faltó y lo que se dijo distinto."""
    esperado = guion.split()
    if not esperado:
        return []
    oido = [_p(w) for w in palabras]
    sm = difflib.SequenceMatcher(None, [clave(t) for t, _, _ in oido], [clave(x) for x in esperado], autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "delete":
            out.append(_hallazgo("fuera_de_guion", " ".join(t for t, _, _ in oido[i1:i2]), oido[i1][1], oido[i2 - 1][2]))
        elif tag == "insert":
            cerca = oido[min(i1, len(oido) - 1)][1] if oido else 0.0
            out.append(_hallazgo("falta_en_audio", " ".join(esperado[j1:j2]), cerca, cerca))
        elif tag == "replace" and (i2 - i1) != (j2 - j1):
            out.append(_hallazgo("distinto_al_guion", " ".join(t for t, _, _ in oido[i1:i2]), oido[i1][1],
                                 oido[i2 - 1][2], guion=" ".join(esperado[j1:j2])))
    return out


def alinear_a_guion(palabras: Sequence[dict], guion: str) -> List[dict]:
    """Subtítulos con el texto EXACTO del guion y los tiempos de lo que se oyó.

    Las palabras del guion que no se oyeron se reparten entre la última oída y la siguiente.
    """
    esperado = guion.split()
    if not esperado or not palabras:
        return [dict(w) for w in palabras]
    oido = [_p(w) for w in palabras]
    sm = difflib.SequenceMatcher(None, [clave(t) for t, _, _ in oido], [clave(x) for x in esperado], autojunk=False)
    t: List[Optional[tuple]] = [None] * len(esperado)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for k in range(j2 - j1):
                t[j1 + k] = (oido[i1 + k][1], oido[i1 + k][2])
        elif tag == "replace" and i2 > i1:
            a, b, n = oido[i1][1], oido[i2 - 1][2], j2 - j1
            for k in range(n):
                t[j1 + k] = (a + (b - a) * k / n, a + (b - a) * (k + 1) / n)
    inicio, fin = oido[0][1], oido[-1][2]
    i = 0
    while i < len(t):
        if t[i] is not None:
            i += 1
            continue
        j = i
        while j < len(t) and t[j] is None:
            j += 1
        a = t[i - 1][1] if i > 0 else inicio
        b = t[j][0] if j < len(t) else fin
        b = max(b, a + 0.05 * (j - i))
        n = j - i
        for k in range(n):
            t[i + k] = (a + (b - a) * k / n, a + (b - a) * (k + 1) / n)
        i = j
    out = [{"word": w, "start": round(s, 3), "end": round(e, 3)} for w, (s, e) in zip(esperado, t)]
    for k in range(1, len(out)):  # orden estricto
        out[k]["start"] = max(out[k]["start"], out[k - 1]["start"] + 0.01)
        out[k]["end"] = max(out[k]["end"], out[k]["start"] + 0.02)
    return out


# ---------------------------------------------------------------------------
# Tramos
# ---------------------------------------------------------------------------

def restar(tramos: Sequence[Sequence[float]], quitar: Sequence[Sequence[float]], minimo: float = 0.06) -> List[list]:
    """Quita los intervalos `quitar` de los `tramos` conservados."""
    out = []
    for a, b in tramos:
        partes = [[a, b]]
        for qa, qb, *_ in quitar:
            nuevas = []
            for x, y in partes:
                if qb <= x or qa >= y:
                    nuevas.append([x, y])
                    continue
                if qa - x > minimo:
                    nuevas.append([x, qa])
                if y - qb > minimo:
                    nuevas.append([qb, y])
            partes = nuevas
        out += partes
    return out


def recortar_colas(tramos: Sequence[Sequence[float]], muestras, sr: int, fin_db: float = -33.0, aire: float = 0.03) -> List[list]:
    """Quita respiraciones y ruido pegados al FINAL de cada tramo (ventanas de 10 ms) y deja `aire`.

    El inicio no se toca: las consonantes iniciales suaves (d, t, s) se perderían.
    """
    import numpy as np

    x = np.asarray(muestras, dtype="float32")
    w = max(1, int(0.01 * sr))

    def db(t):
        seg = x[int(t * sr):int(t * sr) + w]
        return 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-9) if len(seg) else -120.0

    out = []
    for a, b in tramos:
        b2 = b
        while b2 - a > 0.15 and db(b2 - 0.01) < fin_db:
            b2 -= 0.01
        out.append([a, round(min(b, b2 + aire), 3)])
    return out


# ---------------------------------------------------------------------------
# Informe completo
# ---------------------------------------------------------------------------

def analizar(palabras: Sequence[dict], guion: str = "", muletillas_extra: Iterable[str] = ()) -> dict:
    """Todos los hallazgos y la lista de cortes que el editor aplica.

    Se cortan siempre: muletillas, repeticiones y reinicios. Lo que se dijo fuera del guion se reporta y solo
    se corta si quien edita lo pide (puede ser una improvisación buena).
    """
    palabras = [w for w in palabras if _p(w)[0].strip()]
    muletillas = detectar_muletillas(palabras, muletillas_extra, guion)
    repeticiones = detectar_repeticiones(palabras)
    reinicios = detectar_reinicios(bloques_de_voz(palabras), guion)
    estiradas = detectar_estiradas(palabras)
    pausas = pausas_largas(palabras)
    guion_h = comparar_con_guion(palabras, guion) if guion else []
    return {
        "muletillas": muletillas,
        "repeticiones": repeticiones,
        "reinicios": reinicios,
        "estiradas": estiradas,
        "pausas_largas": pausas,
        "guion": guion_h,
        "cortes": sorted(
            [{"start": h["desde"], "end": h["hasta"], "type": h["tipo"], "word": h["texto"]}
             for h in muletillas + repeticiones + reinicios
             if h["hasta"] > h["desde"] and h["tipo"] != "posible_muletilla"],
            key=lambda c: c["start"]),
        "cortes_fuera_de_guion": [{"start": h["desde"], "end": h["hasta"], "type": h["tipo"], "word": h["texto"]}
                                  for h in guion_h if h["tipo"] == "fuera_de_guion"],
    }


def informe_markdown(informe: dict, titulo: str = "QA de voz") -> str:
    lineas = [f"# {titulo}", ""]
    for clave_, nombre in [("muletillas", "Muletillas"), ("repeticiones", "Repeticiones"), ("reinicios", "Tropiezos (reinicios)"),
                           ("estiradas", "Palabras estiradas"), ("pausas_largas", "Pausas largas"), ("guion", "Contra el guion")]:
        items = informe.get(clave_) or []
        lineas += [f"## {nombre} ({len(items)})", ""]
        for h in items:
            extra = f" · guion: {h['guion']}" if h.get("guion") else (f" · {h['motivo']}" if h.get("motivo") else "")
            texto = f": **{h['texto']}**" if h.get("texto") else f" de {h['hasta'] - h['desde']:.2f} s"
            lineas.append(f"- `{h['desde']:.2f}-{h['hasta']:.2f}` {h['tipo']}{texto}{extra}")
        lineas.append("")
    lineas.append("Antes de cortar a mano, mira la energía del borde: el corte va en el valle entre palabras, nunca dentro.")
    return "\n".join(lineas)
