"""Mide el ritmo de un video de referencia para copiar su línea de edición.

Uso: python -I tools/analizar_referencia.py perfil/referencias/ref1.mp4 [--umbral 0.3]

Saca: duración, formato, cortes por minuto, duración promedio de plano, el gancho (cortes en los
primeros 3 s), volumen (LUFS) y una hoja de contacto con 12 cuadros repartidos por el video
(<video>.ref.jpg). Deja todo en <video>.ref.json. Mira la hoja para describir subtítulos, b-roll,
color y motion: los números solos no cuentan el estilo.
"""
import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--umbral", type=float, default=0.3, help="sensibilidad de detección de cortes (0.2-0.5)")
    a = ap.parse_args()
    if not a.video.is_file():
        sys.exit(f"No encuentro el video: {a.video}")

    p = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json",
                                   str(a.video)], capture_output=True, text=True, check=True).stdout)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    dur = float(p["format"]["duration"])

    err = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(a.video), "-an",
                          "-vf", f"scale=320:-2,select='gt(scene,{a.umbral})',showinfo", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    cortes = [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", err)]
    limites = [0.0] + cortes + [dur]
    planos = [b - a_ for a_, b in zip(limites, limites[1:]) if b - a_ > 0.05]

    lufs = None
    if any(s["codec_type"] == "audio" for s in p["streams"]):
        e2 = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(a.video), "-vn", "-af", "ebur128",
                             "-f", "null", "-"], capture_output=True, text=True).stderr
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", e2)
        lufs = float(m[-1]) if m else None

    base = a.video.with_suffix("")
    hoja = Path(f"{base}.ref.jpg")
    subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(a.video),
                    "-vf", f"fps=1/{max(dur / 12, 0.1):.3f},scale=270:-2,tile=6x2:padding=6:color=white",
                    "-frames:v", "1", str(hoja)], check=True)

    r = {
        "video": str(a.video),
        "duracion_s": round(dur, 1),
        "resolucion": f"{v['width']}x{v['height']}",
        "formato": "vertical 9:16" if v["height"] > v["width"] else "horizontal 16:9",
        "cortes": len(cortes),
        "cortes_por_minuto": round(len(cortes) / dur * 60, 1) if dur else 0,
        "plano_promedio_s": round(statistics.mean(planos), 2) if planos else round(dur, 2),
        "plano_mas_largo_s": round(max(planos), 2) if planos else round(dur, 2),
        "cortes_en_gancho_3s": sum(1 for c in cortes if c <= 3),
        "lufs": lufs,
        "tiempos_de_corte": cortes,
        "hoja_contacto": str(hoja),
    }
    ritmo = r["cortes_por_minuto"]
    r["ritmo"] = ("muy rápido (estilo TikTok)" if ritmo >= 30 else "rápido" if ritmo >= 15
                  else "medio" if ritmo >= 6 else "pausado (plano largo, tipo podcast)")
    Path(f"{base}.ref.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v_ for k, v_ in r.items() if k != "tiempos_de_corte"}, ensure_ascii=False, indent=2))
    print(f"\nAhora mira la hoja de contacto: {hoja}")


if __name__ == "__main__":
    main()
