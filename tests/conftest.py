"""Clips sintéticos con FFmpeg y rutas del kit. Nada de llaves de API ni de red: Gemini se mockea."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(RAIZ / "tools"))

# Sin llaves reales en los tests, pase lo que pase en app/.env.
for _k in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "PEXELS_API_KEY", "PIXABAY_API_KEY",
           "FREESOUND_API_KEY", "FAL_KEY", "REPLICATE_API_TOKEN"):
    os.environ[_k] = ""

FFMPEG = shutil.which("ffmpeg")
requiere_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="sin ffmpeg")

# Voz (tono) y silencios: 1 s tono · 1.2 s silencio · 1 s tono · 0.8 s silencio · 1 s tono = 5 s
TRAMOS = [("tono", 1.0), ("silencio", 1.2), ("tono", 1.0), ("silencio", 0.8), ("tono", 1.0)]


def _audio_filtro() -> str:
    partes, etiquetas = [], []
    for i, (tipo, dur) in enumerate(TRAMOS):
        src = f"sine=frequency=440:sample_rate=16000:duration={dur}" if tipo == "tono" else \
              f"anullsrc=r=16000:cl=mono,atrim=duration={dur}"
        partes.append(f"{src}[a{i}]")
        etiquetas.append(f"[a{i}]")
    return ";".join(partes) + ";" + "".join(etiquetas) + f"concat=n={len(TRAMOS)}:v=0:a=1[a]"


@pytest.fixture(scope="session")
def audio_silencios(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("clips") / "voz_silencios.wav"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-filter_complex", _audio_filtro(), "-map", "[a]", str(out)], check=True)
    return out


@pytest.fixture(scope="session")
def video_silencios(tmp_path_factory) -> Path:
    """Video vertical pequeño (360x640, 25 fps) con el audio de tonos y silencios."""
    out = tmp_path_factory.mktemp("clips") / "clip.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=25:duration=5",
                    "-filter_complex", _audio_filtro(), "-map", "0:v", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(out)], check=True)
    return out


def duracion(ruta: Path) -> float:
    r = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(ruta)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


@pytest.fixture
def palabras_falsas():
    """Transcripción simulada alineada con los tres tonos del clip."""
    return [
        {"word": "Hola", "start": 0.05, "end": 0.45}, {"word": "eh", "start": 0.5, "end": 0.9},
        {"word": "hoy", "start": 2.25, "end": 2.6}, {"word": "editamos", "start": 2.6, "end": 3.15},
        {"word": "videos", "start": 4.05, "end": 4.9},
    ]
