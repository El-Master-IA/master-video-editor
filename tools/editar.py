"""Edita un video de punta a punta usando el editor local (sin abrir la interfaz).

Uso (toma la línea de edición, plantilla de subtítulos, color, velocidad, música y muletillas del brief
perfil/brief.json; si no hay brief, de perfil/perfil.json):
  python -I tools/editar.py videos/mi-video.mp4
  python -I tools/editar.py videos/mi-video.mp4 --linea anuncio --guion guiones/anuncio.txt
  python -I tools/editar.py videos/mi-video.mp4 --estilo caja --color cinematic --velocidad 1.2 --musica recursos/musica.mp3
  python -I tools/editar.py videos/mi-video.mp4 --sin-llm     # sin Gemini: reglas en vez de IA (gratis, sin llave)

Pasos: sube el video → prepara (transcripción, silencios, muletillas, subtítulos, b-roll, SFX)
→ exporta → descarga a videos/editados/<nombre>-editado.mp4. Opcional: música de fondo que
baja sola cuando hablas (ducking).

Necesita el servidor corriendo: python -I tools/servidor.py (o la skill editor-instalar).
Solo usa la librería estándar de Python.
"""
import argparse
import json
import mimetypes
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from api.brief_parametros import BriefError, cargar_brief, cargar_lineas, parametros  # noqa: E402  (solo stdlib)

_CAT = json.loads((ROOT / "app" / "api" / "subtitulos" / "catalogo.json").read_text(encoding="utf-8"))
PLANTILLAS = [k for k, v in _CAT.items() if not k.startswith("_") and v.get("ass", {}).get("disponible")]
ESTILOS = PLANTILLAS + ["hormozi", "beast", "minimal", "karaoke", "bouncy"]
ESTILOS = list(dict.fromkeys(ESTILOS))
COLORES = ["dopamine", "cinematic", "warm", "cool", "bw", "none"]


def pedir(url: str, datos=None, metodo=None, cabeceras=None, timeout=60):
    req = urllib.request.Request(url, data=datos, method=metodo, headers=cabeceras or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def json_post(api: str, ruta: str, cuerpo: dict) -> dict:
    return json.loads(pedir(api + ruta, json.dumps(cuerpo).encode(), "POST",
                            {"Content-Type": "application/json"}))


def subir(api: str, video: Path) -> dict:
    limite = uuid.uuid4().hex
    tipo = mimetypes.guess_type(video.name)[0] or "video/mp4"
    cuerpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; "
              f"filename=\"{video.name}\"\r\nContent-Type: {tipo}\r\n\r\n").encode()
    cuerpo += video.read_bytes() + f"\r\n--{limite}--\r\n".encode()
    return json.loads(pedir(api + "/upload", cuerpo, "POST",
                            {"Content-Type": f"multipart/form-data; boundary={limite}"}, timeout=600))


def esperar(api: str, job_id: str, listo: str, max_min: float) -> dict:
    fin = time.monotonic() + max_min * 60
    ultimo = ""
    while time.monotonic() < fin:
        st = json.loads(pedir(f"{api}/status/{job_id}"))
        msg = f"{st.get('progress', 0):>3}% {st.get('message', '')}"
        if msg != ultimo:
            print("  " + msg, flush=True)
            ultimo = msg
        if st["state"] == listo:
            return st
        if st["state"] == "error":
            sys.exit(f"El editor falló: {st.get('error')}")
        time.sleep(3)
    sys.exit(f"Se pasó de {max_min} minutos esperando el trabajo {job_id}.")


def musica_de_fondo(video: Path, musica: Path, volumen: float, salida: Path) -> None:
    """Mezcla música en loop por debajo de la voz; baja sola cuando hay voz (sidechain)."""
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    dur = float(subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries",
                                "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True).stdout.strip() or 0)
    filtro = (f"[1:a]volume={volumen}[m];"
              "[0:a]asplit[voz][guia];"
              "[m][guia]sidechaincompress=threshold=0.04:ratio=8:attack=20:release=400[duck];"
              "[voz][duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
              f"afade=t=out:st={max(dur - 1.5, 0):.2f}:d=1.5[a]")
    subprocess.run([ffmpeg, "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(musica),
                    "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(salida)],
                   check=True, capture_output=True)


def acelerar(video: Path, factor: float, salida: Path) -> None:
    """Acelera imagen y voz (sin voz de ardilla: atempo conserva el tono)."""
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-i", str(video), "-filter_complex",
                    f"[0:v]setpts=PTS/{factor}[v];[0:a]atempo={factor}[a]", "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(salida)], check=True, capture_output=True)


def leer_brief(ruta: Path, linea) -> dict:
    """Valores por defecto desde el brief y la línea elegida (los flags de la línea de comandos mandan)."""
    brief = cargar_brief(ruta)
    if brief is None:
        return {}
    p = parametros(brief, linea)
    return {"estilo": p["estilo"], "color": p["color"], "velocidad": p["velocidad"],
            "volumen_musica": p["volumen_musica"], "_param": p}


def leer_perfil(ruta: Path) -> dict:
    """Perfil antiguo (perfil/perfil.json), solo si no hay brief."""
    if not ruta.is_file():
        return {}
    ed = json.loads(ruta.read_text(encoding="utf-8")).get("edicion", {})
    return {k: v for k, v in {"estilo": ed.get("estilo_subtitulos"), "color": ed.get("color"),
                              "velocidad": ed.get("velocidad"), "volumen_musica": ed.get("volumen_musica")}.items()
            if v is not None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--perfil", type=Path, default=ROOT / "perfil" / "perfil.json",
                    help="perfil antiguo (si no hay brief)")
    ap.add_argument("--brief", type=Path, default=ROOT / "perfil" / "brief.json",
                    help="brief inicial (lo arma la skill editor-brief)")
    ap.add_argument("--linea", choices=list(cargar_lineas()), help="línea de edición (por defecto la del brief)")
    ap.add_argument("--guion", type=Path, help="texto del guion: subtítulos exactos y QA de lo dicho fuera de guion")
    ap.add_argument("--cortar-fuera-de-guion", action="store_true", help="corta lo que se dijo y no está en el guion")
    ap.add_argument("--sin-llm", action="store_true", help="no usa Gemini (reglas simples; gratis y sin llave)")
    ap.add_argument("--estilo", choices=ESTILOS, default="impacto", help="plantilla de subtítulos")
    ap.add_argument("--color", choices=COLORES, default="dopamine", help="corrección de color")
    ap.add_argument("--velocidad", type=float, default=1.0, help="acelerar el video, p. ej. 1.2 (máx. 1.5)")
    ap.add_argument("--calidad", choices=["high", "medium", "low"], default="high")
    ap.add_argument("--sin-broll", action="store_true")
    ap.add_argument("--sin-sfx", action="store_true")
    ap.add_argument("--sin-subtitulos", action="store_true")
    ap.add_argument("--musica", type=Path, help="mp3/wav de fondo (de recursos gratis o tuyo)")
    ap.add_argument("--volumen-musica", type=float, default=0.18)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--max-min", type=float, default=20, help="minutos máximos por paso")
    previos = ap.parse_known_args()[0]
    try:
        desde_brief = leer_brief(previos.brief, previos.linea)
    except BriefError as exc:
        sys.exit(f"Brief con problemas: {exc}")
    param = desde_brief.pop("_param", None)
    ap.set_defaults(**(desde_brief or leer_perfil(previos.perfil)))
    a = ap.parse_args()

    if not 0.5 <= a.velocidad <= 1.5:
        sys.exit("--velocidad debe estar entre 0.5 y 1.5 (recomendado 1.1-1.2)")
    if not a.video.is_file():
        sys.exit(f"No encuentro el video: {a.video}")
    try:
        pedir(a.api + "/jobs", timeout=5)
    except (urllib.error.URLError, OSError):
        sys.exit("El editor no está corriendo. Arráncalo con: python -I tools/servidor.py")

    t0 = time.monotonic()
    if param:
        print(f"Línea: {param['linea_nombre']} ({param['linea']}) · guía {param['guia']}")
    print(f"Subtítulos {a.estilo} · color {a.color} · velocidad {a.velocidad}x" + (" · modo sin LLM" if a.sin_llm else ""))
    print(f"1/4 Subiendo {a.video.name}…")
    up = subir(a.api, a.video)
    info = up.get("video_info", {})
    print(f"  {info.get('width')}x{info.get('height')} · {info.get('duration', 0):.1f} s")

    print("2/4 Preparando (transcripción, cortes, subtítulos, b-roll, SFX)…")
    opciones_prep = {"subtitle_style": a.estilo, "sin_llm": a.sin_llm,
                     "cortar_fuera_de_guion": a.cortar_fuera_de_guion}
    if param:
        opciones_prep.update({"fuente": param["fuente"], "colores": param["colores"],
                              "palabras_por_pagina": param["palabras_por_pagina"],
                              "muletillas": param["muletillas"], "silencio_min_ms": param["silencio_min_ms"]})
        if not param["sfx"]:
            a.sin_sfx = True
        if not param["broll_por_minuto"]:
            a.sin_broll = True
    if a.guion:
        if not a.guion.is_file():
            sys.exit(f"No encuentro el guion: {a.guion}")
        opciones_prep["guion"] = a.guion.read_text(encoding="utf-8")
    prep = json_post(a.api, "/prepare", {"file_id": up["file_id"], "options": opciones_prep})
    esperar(a.api, prep["job_id"], "ready", a.max_min)
    try:
        qa = json.loads(pedir(f"{a.api}/qa-corte/{prep['job_id']}"))
        inf = qa.get("informe") or {}
        print(f"  Corte: {qa['duracion_original']} s → {qa['duracion_cortada']} s · {qa['silencios']} silencios · "
              f"{len(inf.get('muletillas', []))} muletillas · {len(inf.get('reinicios', []))} tropiezos · "
              f"{len(inf.get('repeticiones', []))} repeticiones · b-roll {qa['broll']} · modo {qa.get('modo')}")
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        qa = None

    print("3/4 Exportando…")
    opciones = {"color_grade": None if a.color == "none" else a.color, "quality": a.calidad,
                "skip_broll": a.sin_broll, "skip_sfx": a.sin_sfx, "skip_subtitles": a.sin_subtitulos}
    exp = json_post(a.api, "/export", {"job_id": prep["job_id"], "options": opciones})
    esperar(a.api, exp["job_id"], "done", a.max_min)

    salida_dir = ROOT / "videos" / "editados"
    salida_dir.mkdir(parents=True, exist_ok=True)
    salida = salida_dir / f"{a.video.stem}-editado.mp4"
    salida.write_bytes(pedir(f"{a.api}/download/{exp['job_id']}", timeout=600))

    if a.velocidad != 1.0:
        print(f"  Acelerando a {a.velocidad}x…")
        rapido = salida.with_name(f"{a.video.stem}-editado-{a.velocidad}x.mp4")
        acelerar(salida, a.velocidad, rapido)
        salida = rapido

    if a.musica:
        print("4/4 Música de fondo con ducking…")
        if not a.musica.is_file():
            sys.exit(f"No encuentro la música: {a.musica}")
        con_musica = salida.with_name(f"{salida.stem}-musica.mp4")
        musica_de_fondo(salida, a.musica, a.volumen_musica, con_musica)
        salida = con_musica
    else:
        print("4/4 Sin música de fondo (usa --musica para agregarla).")

    if qa and qa.get("markdown"):
        informe = salida.with_name(f"{a.video.stem}-editado.qa-corte.md")
        informe.write_text(qa["markdown"], encoding="utf-8")
        print(f"  Informe de corte fino: {informe.relative_to(ROOT)}")

    print(f"\nListo en {time.monotonic() - t0:.0f} s → {salida.relative_to(ROOT)}")
    print(f"Revísalo con: python -I tools/qa_video.py \"{salida.relative_to(ROOT)}\"")


if __name__ == "__main__":
    main()
