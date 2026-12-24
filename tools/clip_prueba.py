"""Genera un clip de prueba sintético (sin caras ni voces de nadie) para probar el editor de punta a punta.

Uso: python -I tools/clip_prueba.py [videos/clip-prueba.mp4]
Voz sintética con el filtro flite de FFmpeg (inglés: es la única voz que trae) y pausas entre frases, sobre
barras de color verticales 1080x1920. Si tu FFmpeg no trae flite, usa tonos en lugar de voz.
Solo usa la librería estándar de Python.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
FRASES = ["Today I will show you how to edit your videos faster.",
          "Um, uh, this is the best part of the whole process.",
          "Follow for more tips every week."]
PAUSAS = [0.6, 1.4, 1.1]


def main() -> int:
    salida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "videos" / "clip-prueba.mp4"
    salida.parent.mkdir(parents=True, exist_ok=True)
    ff = shutil.which("ffmpeg") or "ffmpeg"
    tiene_flite = "flite" in subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        partes = []
        for i, frase in enumerate(FRASES):
            p = Path(tmp) / f"p{i}.wav"
            texto = frase.replace(",", "\\,")
            fuente = f"flite=text='{texto}':voice=slt" if tiene_flite else "sine=frequency=300:duration=2.5"
            subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", fuente, "-ar", "16000", "-ac", "1", str(p)], check=True)
            partes.append(p)
        entradas, filtro, etiquetas = [], [], []
        for i, p in enumerate(partes):
            entradas += ["-i", str(p)]
            filtro.append(f"anullsrc=r=16000:cl=mono,atrim=duration={PAUSAS[i]}[s{i}]")
            etiquetas.append(f"[s{i}][{i}:a]")
        voz = Path(tmp) / "voz.wav"
        subprocess.run([ff, "-v", "error", "-y", *entradas, "-filter_complex",
                        ";".join(filtro) + ";" + "".join(etiquetas) + f"concat=n={2 * len(partes)}:v=0:a=1[a]",
                        "-map", "[a]", str(voz)], check=True)
        dur = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(voz)], capture_output=True, text=True).stdout.strip()
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate=30:duration={dur}",
                        "-i", str(voz), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(salida)], check=True)
    print(f"ok · {salida} · {float(dur):.1f} s · voz {'sintética (flite)' if tiene_flite else 'de tonos'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
