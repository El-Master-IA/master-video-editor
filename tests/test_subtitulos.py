"""Plantillas de subtítulos (ASS), remapeo a la línea de tiempo cortada y quemado con las fuentes OFL incluidas."""
import subprocess

import pytest
from conftest import FFMPEG, requiere_ffmpeg

from api.linea_tiempo import mapear, remapear_lineas
from api.plantillas_ass import cargar_catalogo, fuentes_dir, generar_ass_plantilla, plantillas_disponibles
from api.subtitle_engine import generate_ass_subtitles

PALABRAS = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate("hoy te enseño a editar mejor".split())]


def test_catalogo_tiene_las_16_y_14_dibujables():
    assert len(cargar_catalogo()) == 16
    disp = plantillas_disponibles()
    assert len(disp) == 14 and "degradado" not in disp and "emoji" not in disp


@pytest.mark.parametrize("plantilla", plantillas_disponibles())
def test_cada_plantilla_genera_ass_valido(plantilla):
    ass = generar_ass_plantilla(PALABRAS, plantilla, 1080, 1920)
    assert "[Events]" in ass and ass.count("Dialogue:") >= 1
    estilos = [l for l in ass.splitlines() if l.startswith("Style:")]
    assert estilos and not any(",Arial" in l or ",Impact," in l for l in estilos)


def test_plantilla_no_dibujable_avisa():
    with pytest.raises(ValueError):
        generar_ass_plantilla(PALABRAS, "degradado")


def test_colores_y_fuente_de_marca():
    ass = generar_ass_plantilla(PALABRAS, "impacto", fuente="Anton", colores={"activo": "#FF0000"})
    assert "Style: Base,Anton," in ass and "\\1c&H0000FF&" in ass


def test_motor_viejo_usa_fuentes_incluidas():
    ass = generate_ass_subtitles(PALABRAS, "hormozi")
    assert "Poppins Black" in ass


def test_mapear_tiempos_tras_cortes():
    keep = [(0.0, 1.0), (2.0, 3.0)]
    assert mapear(0.5, keep) == 0.5
    assert mapear(1.5, keep) == 1.0   # dentro de un corte: se queda en el punto de corte
    assert mapear(2.5, keep) == 1.5
    lineas = ["Dialogue: 1,0:00:02.50,0:00:02.90,Base,,0,0,0,,{\\pos(1,2)}hola, mundo",
              "Dialogue: 1,0:00:01.20,0:00:01.80,Base,,0,0,0,,cortado"]
    out = remapear_lineas(lineas, keep)
    assert out == ["Dialogue: 1,0:00:01.50,0:00:01.90,Base,,0,0,0,,{\\pos(1,2)}hola, mundo"]


@requiere_ffmpeg
def test_quemado_con_fuentes_incluidas(tmp_path):
    ass = generar_ass_plantilla(PALABRAS, "caja", 360, 640, str(tmp_path / "s.ass"))
    png = tmp_path / "f.png"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=360x640:d=1",
                    "-vf", f"ass={ass}:fontsdir={fuentes_dir()}", "-ss", "0.5", "-frames:v", "1", str(png)], check=True)
    datos = png.read_bytes()
    assert len(datos) > 1500  # cuadro negro puro pesa mucho menos: hay texto y caja dibujados
