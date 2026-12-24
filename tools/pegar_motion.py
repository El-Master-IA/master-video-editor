"""Pega intro, cierre y gráficos animados (HyperFrames) al video editado.

Uso:
  python -I tools/pegar_motion.py videos/editados/mi-video-editado.mp4 \
      --intro motion/mi-video/intro.mp4 --cierre motion/mi-video/cierre.mp4 \
      --overlay motion/mi-video/titulo.webm@1.5 --overlay motion/mi-video/nombre.webm@4

- intro/cierre: clips MP4 a pantalla completa (se ajustan a la resolución y fps del video).
- overlay: WebM con transparencia (npx hyperframes render --format webm) + segundo de inicio.
Sale <video>-motion.mp4 al lado del video. El audio del video se respeta; intro/cierre aportan
su propio audio si lo tienen (si no, silencio).
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def info(p: Path) -> dict:
    d = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-of", "json", str(p)],
                                  capture_output=True, text=True, check=True).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    n, den = v["avg_frame_rate"].split("/")
    return {"w": v["width"], "h": v["height"], "fps": round(float(n) / float(den or 1), 3),
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--intro", type=Path)
    ap.add_argument("--cierre", type=Path)
    ap.add_argument("--overlay", action="append", default=[], help="archivo.webm@segundo")
    a = ap.parse_args()

    base = info(a.video)
    W, H, FPS = base["w"], base["h"], base["fps"]
    filtros = []

    def norm(idx: int, etiqueta: str, clip: Path) -> None:
        filtros.append(f"[{idx}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                       f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,fps={FPS},setsar=1,format=yuv420p[{etiqueta}v]")
        if info(clip)["audio"]:
            filtros.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo[{etiqueta}a]")
        else:
            filtros.append(f"aevalsrc=0:c=stereo:s=48000:d={dur(clip)}[{etiqueta}a]")

    segmentos = []
    entradas_overlay = []
    for o in a.overlay:
        archivo, _, t = o.partition("@")
        entradas_overlay.append((Path(archivo), float(t or 0)))

    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(a.video)]
    i = 1
    if a.intro:
        cmd += ["-i", str(a.intro)]
        norm(i, "intro", a.intro)
        segmentos.append("intro")
        i += 1

    # video principal + overlays
    filtros.append(f"[0:v]fps={FPS},setsar=1,format=yuv420p[m0]")
    actual = "m0"
    for n, (archivo, t) in enumerate(entradas_overlay, 1):
        cmd += ["-c:v", "libvpx-vp9", "-itsoffset", str(t), "-i", str(archivo)]
        filtros.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p[ov{n}]")
        filtros.append(f"[{actual}][ov{n}]overlay=(W-w)/2:(H-h)/2:eof_action=pass:format=auto[m{n}]")
        actual = f"m{n}"
        i += 1
    filtros.append(f"[{actual}]format=yuv420p[mainv]")
    if base["audio"]:
        filtros.append("[0:a]aresample=48000,aformat=channel_layouts=stereo[maina]")
    else:
        filtros.append(f"aevalsrc=0:c=stereo:s=48000:d={dur(a.video)}[maina]")
    segmentos.append("main")

    if a.cierre:
        cmd += ["-i", str(a.cierre)]
        norm(i, "cierre", a.cierre)
        segmentos.append("cierre")
        i += 1

    concat = "".join(f"[{s}v][{s}a]" for s in segmentos)
    filtros.append(f"{concat}concat=n={len(segmentos)}:v=1:a=1[v][a]")
    salida = a.video.with_name(a.video.stem + "-motion.mp4")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(salida)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FFmpeg falló:\n{r.stderr[-1500:]}")
    print(f"Listo → {salida}")


def dur(p: Path) -> float:
    return float(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(p)], capture_output=True, text=True).stdout.strip() or 0)


if __name__ == "__main__":
    main()
