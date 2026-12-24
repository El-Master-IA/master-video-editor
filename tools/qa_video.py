"""Revisa un video editado y arma una hoja de contacto para mirarlo de un vistazo.

Uso: python -I tools/qa_video.py videos/editados/mi-video-editado.mp4 [--original videos/mi-video.mp4]

Revisa: que abra, resolución y orientación, fps, que tenga audio, volumen (LUFS, pico),
duración vs. el original y saltos negros. Deja <video>.qa.jpg (12 cuadros, con la zona segura
de Instagram + TikTok dibujada encima) y <video>.qa.json.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def probe(video: Path) -> dict:
    out = subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"El video no abre: {out.stderr.strip()[:300]}")
    return json.loads(out.stdout)


def volumen(video: Path) -> dict:
    err = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(video), "-vn",
                          "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    pico = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    return {"lufs": float(lufs[-1]) if lufs else None, "pico_dbfs": float(pico[-1]) if pico else None}


def negros(video: Path) -> list:
    err = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(video), "-an",
                          "-vf", "blackdetect=d=0.4:pix_th=0.08", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return [{"inicio": float(a), "fin": float(b)}
            for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]


# Zona segura común Instagram + TikTok (tools/zonas_seguras.json): verde = segura,
# naranja = banda de comentarios (sin texto), rojo = tapado por la interfaz.
GUIAS = ("drawbox=x=iw*0.85:y=0:w=iw*0.15:h=ih:color=red@0.30:t=fill,"
         "drawbox=x=0:y=0:w=iw:h=ih*0.12:color=red@0.30:t=fill,"
         "drawbox=x=0:y=ih*0.76:w=iw:h=ih*0.24:color=red@0.30:t=fill,"
         "drawbox=x=0:y=ih*0.60:w=iw*0.85:h=ih*0.16:color=orange@0.25:t=fill,"
         "drawbox=x=iw*0.055:y=ih*0.12:w=iw*0.795:h=ih*0.48:color=lime@0.9:t=8,")


def hoja(video: Path, dur: float, salida: Path, guias: bool) -> None:
    cada = max(dur / 12, 0.1)
    subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video),
                    "-vf", f"fps=1/{cada:.3f},{GUIAS if guias else ''}scale=270:-2,tile=6x2:padding=6:color=white",
                    "-frames:v", "1", str(salida)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--original", type=Path)
    a = ap.parse_args()

    p = probe(a.video)
    v = next((s for s in p["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in p["streams"] if s["codec_type"] == "audio"), None)
    dur = float(p["format"].get("duration", 0))
    num, den = (v or {}).get("avg_frame_rate", "0/1").split("/")
    fps = round(float(num) / float(den or 1), 2) if v else 0

    r = {"video": str(a.video), "duracion_s": round(dur, 2),
         "resolucion": f"{v['width']}x{v['height']}" if v else None,
         "orientacion": ("vertical" if v["height"] > v["width"] else "horizontal") if v else None,
         "fps": fps, "audio": bool(au), **(volumen(a.video) if au else {}), "negros": negros(a.video),
         "problemas": []}
    if not v:
        r["problemas"].append("no tiene pista de video")
    if not au:
        r["problemas"].append("no tiene audio")
    if r.get("lufs") is not None and not -18 <= r["lufs"] <= -10:
        r["problemas"].append(f"volumen {r['lufs']} LUFS (para redes: entre -16 y -12)")
    if r.get("pico_dbfs") is not None and r["pico_dbfs"] > -0.5:
        r["problemas"].append(f"el audio satura (pico {r['pico_dbfs']} dBFS)")
    if r["negros"]:
        r["problemas"].append(f"{len(r['negros'])} tramo(s) en negro")
    if a.original:
        d0 = float(probe(a.original)["format"].get("duration", 0))
        r["duracion_original_s"] = round(d0, 2)
        r["recorte_pct"] = round(100 * (1 - dur / d0), 1) if d0 else None
        if dur > d0 + 0.5:
            r["problemas"].append("el editado dura más que el original")

    base = a.video.with_suffix("")
    if v and dur:
        vertical = v["height"] > v["width"]
        hoja(a.video, dur, Path(f"{base}.qa.jpg"), vertical)
        r["hoja_contacto"] = f"{base}.qa.jpg"
        if vertical:
            r["zona_segura"] = ("en la hoja: verde = zona segura IG+TikTok; naranja = banda de comentarios "
                                "(sin texto); rojo = lo tapa la interfaz. Subtítulos, títulos y caras van en verde.")
        else:
            r["problemas"].append("video horizontal: para Reels/TikTok expórtalo vertical 9:16")
    Path(f"{base}.qa.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(r, ensure_ascii=False, indent=2))
    print("\nOK" if not r["problemas"] else "\nREVISAR: " + "; ".join(r["problemas"]))


if __name__ == "__main__":
    main()
