"""Lectura del brief, esquema validado y resolución de parámetros por línea."""
import copy
import json

import pytest
from conftest import RAIZ
from pydantic import ValidationError

from api.brief import esquema_json, validar
from api.brief_parametros import BriefError, linea_elegida, parametros

EJEMPLO = json.loads((RAIZ / "perfil" / "brief.ejemplo.json").read_text(encoding="utf-8"))


def test_ejemplo_valida():
    b = validar(EJEMPLO)
    assert b.marca.handle == "@marcadeejemplo" and b.motor_motion == "hyperframes"


def test_esquema_json_en_repo_esta_al_dia():
    guardado = json.loads((RAIZ / "perfil" / "brief.schema.json").read_text(encoding="utf-8"))
    assert guardado == json.loads(json.dumps(esquema_json()))


@pytest.mark.parametrize("cambio", [
    lambda d: d["marca"]["colores"].update(acento="amarillo"),
    lambda d: d["lineas"].append({"id": "videoclip"}),
    lambda d: d["edicion"]["subtitulos"].update(plantilla="degradado"),
    lambda d: d.update(linea_por_defecto="noticia"),
    lambda d: d["proveedores"].update(permitidos=["elevenlabs"], tope_gasto_usd_mes=0),
    lambda d: d.update(motor_motion="after-effects"),
    lambda d: d["edicion"].update(velocidad=3),
    lambda d: d.update(campo_raro=1),
])
def test_brief_invalido_se_rechaza(cambio):
    d = copy.deepcopy(EJEMPLO)
    cambio(d)
    with pytest.raises(ValidationError):
        validar(d)


def test_parametros_prioridad_ajuste_de_linea():
    p = parametros(EJEMPLO, "reel-hablado")
    assert p["velocidad"] == 1.15                 # ajuste de la línea gana a la edición general (1.1)
    assert p["estilo"] == "impacto" and p["colores"] == {"activo": "#FACC15"}
    assert p["muletillas"] == ["o sea", "tipo"] and p["guia"] == "lineas/reel-hablado.md"
    t = parametros(EJEMPLO, "tutorial-pantalla")
    assert t["estilo"] == "minimal" and t["musica"] is False and t["formato"] == "16:9"


def test_linea_por_defecto_y_desconocida():
    assert linea_elegida(EJEMPLO, None) == "reel-hablado"
    assert linea_elegida(None, None) == "reel-hablado"
    with pytest.raises(BriefError):
        linea_elegida(EJEMPLO, "videoclip")


def test_editar_lee_el_brief(tmp_path):
    import editar
    ruta = tmp_path / "brief.json"
    ruta.write_text(json.dumps(EJEMPLO), encoding="utf-8")
    vals = editar.leer_brief(ruta, "anuncio")
    assert vals["estilo"] == "impacto" and vals["_param"]["linea"] == "anuncio"
    assert editar.leer_brief(tmp_path / "no-existe.json", None) == {}
