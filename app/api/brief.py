"""
Esquema del brief inicial (perfil/brief.json), validado con pydantic.

El brief lo llena la skill `editor-brief` conversando con la persona (una pregunta a la vez). El pipeline lo
lee con api/brief_parametros.py. `python -I tools/brief.py esquema` regenera perfil/brief.schema.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .brief_parametros import cargar_lineas
from .plantillas_ass import plantillas_disponibles

HEX = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
ESTILOS_CLASICOS = ["hormozi", "beast", "minimal", "karaoke", "bouncy"]
LOOKS = ["dopamine", "cinematic", "warm", "cool", "bw", "none"]
REDES = ["instagram", "tiktok", "youtube", "youtube-shorts", "facebook", "linkedin", "x"]
FORMATOS = ["9:16", "16:9", "1:1", "4:5"]
PROVEEDORES = ["gemini-pago", "openai", "elevenlabs", "fal", "replicate", "apimart", "openrouter", "magnific"]


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _hex(v: Optional[str]) -> Optional[str]:
    if v is None or v == "":
        return None
    if not HEX.match(v):
        raise ValueError(f"'{v}' no es un color hex (#RRGGBB)")
    return v.upper()


class Colores(Base):
    primario: Optional[str] = Field(None, description="Color principal de la marca (#RRGGBB)")
    secundario: Optional[str] = None
    acento: Optional[str] = Field(None, description="Color de resaltado (palabra activa, CTA)")
    fondo: Optional[str] = None
    texto: Optional[str] = None

    @field_validator("primario", "secundario", "acento", "fondo", "texto")
    @classmethod
    def _color(cls, v):
        return _hex(v)


class Tipografias(Base):
    titulos: str = Field("Anton", description="Familia de Google Fonts para títulos y motion")
    texto: str = Field("Poppins", description="Familia de Google Fonts para textos y subtítulos")


class Marca(Base):
    nombre: str = Field(..., min_length=1)
    handle: Optional[str] = Field(None, description="@usuario en redes")
    logo: Optional[str] = Field(None, description="Ruta del logo (PNG con transparencia), p. ej. perfil/marca/logo.png")
    web: Optional[str] = None
    colores: Colores = Colores()
    tipografias: Tipografias = Tipografias()

    @field_validator("handle")
    @classmethod
    def _handle(cls, v):
        if v and not v.startswith("@"):
            v = "@" + v
        return v


class AjustesLinea(Base):
    velocidad: Optional[float] = Field(None, ge=0.5, le=1.5)
    subtitulos: Optional[str] = None
    palabras_por_pagina: Optional[int] = Field(None, ge=1, le=10)
    color: Optional[Literal["dopamine", "cinematic", "warm", "cool", "bw", "none"]] = None
    musica: Optional[bool] = None
    volumen_musica: Optional[float] = Field(None, ge=0, le=1)
    sfx: Optional[bool] = None
    broll_por_minuto: Optional[int] = Field(None, ge=0, le=30)
    silencio_max_s: Optional[float] = Field(None, ge=0.1, le=2)


class LineaElegida(Base):
    id: str = Field(..., description="Una de lineas/lineas.json")
    redes: List[Literal["instagram", "tiktok", "youtube", "youtube-shorts", "facebook", "linkedin", "x"]] = []
    formato: Optional[Literal["9:16", "16:9", "1:1", "4:5"]] = None
    referencias: List[str] = Field([], max_length=2, description="1-2 videos o links de referencia de esta línea")
    notas: Optional[str] = None
    ajustes: AjustesLinea = AjustesLinea()

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if v not in cargar_lineas():
            raise ValueError(f"línea desconocida '{v}'. Hay: {', '.join(cargar_lineas())}")
        return v


class Subtitulos(Base):
    plantilla: str = Field("impacto", description="Plantilla del catálogo o estilo clásico")
    fuente: Optional[str] = Field(None, description="Familia de Google Fonts; vacío = la de la plantilla")
    colores: Dict[str, str] = Field({}, description="texto, activo, borde (#RRGGBB)")
    usar_colores_de_marca: bool = True
    palabras_por_pagina: Optional[int] = Field(None, ge=1, le=10)

    @field_validator("colores")
    @classmethod
    def _colores(cls, v):
        for k, c in v.items():
            if k not in ("texto", "activo", "borde"):
                raise ValueError(f"color de subtítulo desconocido '{k}' (usa texto, activo, borde)")
            _hex(c)
        return {k: c.upper() for k, c in v.items()}


class Musica(Base):
    usar: bool = True
    estilo: Optional[str] = Field(None, description="Ej.: lofi, upbeat, piano, corporativo")
    fuente: Literal["gratis", "ia"] = "gratis"
    volumen: float = Field(0.12, ge=0, le=1)


class Motion(Base):
    intro: bool = False
    lower_third: bool = False
    cta: bool = True
    texto_en_pantalla: bool = True
    cta_texto: Optional[str] = Field(None, description="Ej.: Sígueme para más")


class Edicion(Base):
    velocidad: float = Field(1.0, ge=0.5, le=1.5)
    tono: Literal["energetico", "educativo", "elegante", "divertido", "cercano", "serio"] = "energetico"
    subtitulos: Subtitulos = Subtitulos()
    look_color: Literal["dopamine", "cinematic", "warm", "cool", "bw", "none"] = "none"
    musica: Musica = Musica()
    sfx: bool = False
    motion: Motion = Motion()
    broll_por_minuto: Optional[int] = Field(None, ge=0, le=30)


class Proveedores(Base):
    permitidos: List[Literal["gemini-pago", "openai", "elevenlabs", "fal", "replicate", "apimart", "openrouter", "magnific"]] = []
    tope_gasto_usd_mes: float = Field(0, ge=0, description="0 = todo gratis; nada de pago sin subir este tope")


class Brief(Base):
    version: Literal[1] = 1
    marca: Marca
    lineas: List[LineaElegida] = Field(..., min_length=1)
    linea_por_defecto: Optional[str] = None
    edicion: Edicion = Edicion()
    idioma: str = Field("es", min_length=2, max_length=5)
    muletillas_propias: List[str] = Field([], description="Ej.: 'o sea', 'bueno', 'tipo'")
    proveedores: Proveedores = Proveedores()
    motor_motion: Literal["hyperframes", "remotion"] = "hyperframes"

    @model_validator(mode="after")
    def _coherencia(self):
        ids = [x.id for x in self.lineas]
        if self.linea_por_defecto and self.linea_por_defecto not in ids:
            raise ValueError(f"linea_por_defecto '{self.linea_por_defecto}' no está en lineas ({', '.join(ids)})")
        validas = set(plantillas_disponibles()) | set(ESTILOS_CLASICOS)
        plantillas = [self.edicion.subtitulos.plantilla] + [x.ajustes.subtitulos for x in self.lineas if x.ajustes.subtitulos]
        for p in plantillas:
            if p not in validas:
                raise ValueError(f"plantilla de subtítulos '{p}' no disponible. Hay: {', '.join(sorted(validas))}")
        if self.proveedores.permitidos and self.proveedores.tope_gasto_usd_mes == 0:
            raise ValueError("hay proveedores de pago permitidos pero tope_gasto_usd_mes es 0: sube el tope o quítalos")
        return self


def validar(datos: dict) -> Brief:
    return Brief.model_validate(datos)


def validar_archivo(ruta: Path) -> Brief:
    return validar(json.loads(Path(ruta).read_text(encoding="utf-8")))


def esquema_json() -> dict:
    s = Brief.model_json_schema()
    s["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    s["title"] = "Brief del Master Video Editor"
    return s
