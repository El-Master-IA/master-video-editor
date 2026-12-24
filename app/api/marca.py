"""
Marca para motion graphics (HyperFrames y Remotion), solo con librería estándar.

Sale del brief (perfil/brief.json → marca) o de marca/<slug>/brand.json; si no hay ninguna, de la marca de
ejemplo (marca/ejemplo/brand.json). Forma común:
  {"nombre", "handle", "colores": {"fondo", "primario", "secundario", "texto"}, "tipografias": {"titulos", "texto"},
   "logo": ruta o null}
"""

from __future__ import annotations

import base64
import json
import mimetypes
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parents[2]
FUENTES = RAIZ / "app" / "fuentes"
EJEMPLO = RAIZ / "marca" / "ejemplo" / "brand.json"


def _leer(ruta: Path) -> dict:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return {k: v for k, v in datos.items() if not k.startswith("_")}


def cargar_marca(brief: Optional[dict] = None, slug: Optional[str] = None) -> dict:
    base = _leer(EJEMPLO)
    if slug:
        ruta = RAIZ / "marca" / slug / "brand.json"
        if not ruta.is_file():
            raise FileNotFoundError(f"No existe {ruta}")
        return {**base, **_leer(ruta)}
    if not brief or not brief.get("marca"):
        return base
    m = brief["marca"]
    c = m.get("colores") or {}
    t = m.get("tipografias") or {}
    return {
        "nombre": m.get("nombre") or base["nombre"],
        "handle": m.get("handle") or "",
        "colores": {
            "fondo": c.get("fondo") or base["colores"]["fondo"],
            "primario": c.get("acento") or c.get("primario") or base["colores"]["primario"],
            "secundario": c.get("primario") or c.get("secundario") or base["colores"]["secundario"],
            "texto": c.get("texto") or base["colores"]["texto"],
        },
        "tipografias": {"titulos": t.get("titulos") or base["tipografias"]["titulos"],
                        "texto": t.get("texto") or base["tipografias"]["texto"]},
        "logo": m.get("logo"),
    }


def archivo_de_fuente(familia: str) -> Optional[Path]:
    """Busca en app/fuentes el .ttf de una familia ("Poppins", "Bebas Neue", "Poppins Black")."""
    compacto = familia.replace(" ", "")
    partes = familia.split()
    candidatos = [f"{compacto}-Regular.ttf", f"{compacto}.ttf", f"{compacto}[wght].ttf"]
    if len(partes) > 1:
        candidatos.append(f"{''.join(partes[:-1])}-{partes[-1]}.ttf")
    for nombre in candidatos:
        ruta = FUENTES / nombre
        if ruta.is_file():
            return ruta
    coincidencias = sorted(FUENTES.glob(f"{compacto}*.ttf"))
    return coincidencias[0] if coincidencias else None


def logo_data_uri(marca: dict) -> Optional[str]:
    ruta = marca.get("logo")
    if not ruta:
        return None
    p = Path(ruta)
    p = p if p.is_absolute() else RAIZ / p
    if not p.is_file():
        return None
    mime = mimetypes.guess_type(str(p))[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode('ascii')}"
