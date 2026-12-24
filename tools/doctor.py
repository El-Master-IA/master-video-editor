"""Revisa que el computador tenga todo para correr el editor y dice qué falta.

Uso: python -I tools/doctor.py
No instala nada: solo revisa y explica. Sale con código 1 si falta algo obligatorio.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "app" / ".env"

# (variable, obligatoria, para qué, dónde se saca)
CLAVES = [
    ("GOOGLE_API_KEY", False, "que Gemini vea el video y proponga b-roll y muletillas con contexto (sin ella: modo sin LLM)",
     "aistudio.google.com/apikey (tiene nivel gratis)"),
    ("PEXELS_API_KEY", False, "b-roll gratis de Pexels", "pexels.com/api (gratis)"),
    ("PIXABAY_API_KEY", False, "b-roll gratis de Pixabay (respaldo de Pexels)", "pixabay.com/api/docs (gratis)"),
    ("FREESOUND_API_KEY", False, "efectos de sonido gratis de Freesound", "freesound.org/apiv2/apply (gratis)"),
    ("ELEVENLABS_API_KEY", False, "efectos de sonido generados con IA", "elevenlabs.io (paga)"),
    ("REPLICATE_API_TOKEN", False, "modelos de IA de Replicate (opcional)", "replicate.com (paga)"),
    ("FAL_KEY", False, "b-roll generado con IA en vez de stock", "fal.ai (paga)"),
    ("OPENAI_API_KEY", False, "transcribir en la nube (más rápido) o respaldo si falla la local",
     "platform.openai.com/api-keys (paga, ~0,006 USD por minuto); úsala con TRANSCRIPTION=openai"),
]


def leer_env() -> dict:
    datos = {}
    if ENV.is_file():
        for linea in ENV.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                datos[k.strip()] = v.strip().strip('"').strip("'")
    return datos


def version(cmd: list) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception:
        return ""


def main() -> int:
    faltan = 0
    print("== Programas ==")
    py = sys.version_info
    ok_py = py >= (3, 10)
    print(f"[{'OK' if ok_py else 'FALTA'}] Python {py.major}.{py.minor} (se necesita 3.10 o más)")
    faltan += not ok_py

    for prog, oblig, nota in [
        ("ffmpeg", True, "edita el video. Windows: winget install Gyan.FFmpeg · Mac: brew install ffmpeg"),
        ("ffprobe", True, "viene con ffmpeg"),
        ("node", False, "solo para motion graphics con HyperFrames (Node 22 o más)"),
        ("npx", False, "viene con Node; corre HyperFrames (y Remotion si lo eliges)"),
        ("git", False, "para clonar y actualizar el kit"),
    ]:
        ruta = os.environ.get(f"{prog.upper()}_PATH") or shutil.which(prog)
        v = version([ruta, "-version" if prog.startswith("ff") else "--version"]) if ruta else ""
        estado = "OK" if ruta else ("FALTA" if oblig else "opcional")
        print(f"[{estado}] {prog}: {v or nota}")
        faltan += bool(oblig and not ruta)
        if prog == "node" and ruta and v:
            try:
                mayor = int(v.lstrip("v").split(".")[0])
            except ValueError:
                mayor = 0
            if mayor and mayor < 22:
                print(f"  Aviso: Node {v} es viejo para HyperFrames (necesita 22 o más). El editor funciona igual.")

    fuentes = sorted((ROOT / "app" / "fuentes").glob("*.ttf"))
    print(f"[{'OK' if fuentes else 'FALTA'}] fuentes de subtítulos (Google Fonts OFL en app/fuentes): {len(fuentes)}"
          + ("" if fuentes else " → vuelve a clonar el kit o corre tools/fuentes.py Poppins Anton"))
    faltan += not fuentes

    venv = ROOT / "app" / ".venv"
    print(f"[{'OK' if venv.is_dir() else 'FALTA'}] entorno de Python en app/.venv"
          + ("" if venv.is_dir() else " → python -m venv app/.venv y pip install -r app/requirements.txt"))
    faltan += not venv.is_dir()

    print("\n== Claves (app/.env) ==")
    if not ENV.is_file():
        print("[AVISO] app/.env no existe → copia app/.env.example a app/.env (todas las claves son opcionales)")
    env = {**leer_env(), **{k: v for k, v in os.environ.items() if k in dict((c[0], 1) for c in CLAVES) or k == "EDITOR_SIN_LLM"}}
    for nombre, oblig, para, donde in CLAVES:
        tiene = bool(env.get(nombre)) and not env.get(nombre, "").startswith("tu_")
        estado = "OK" if tiene else ("FALTA" if oblig else "opcional")
        print(f"[{estado}] {nombre}: {para}" + ("" if tiene else f" · {donde}"))
        faltan += bool(oblig and not tiene)

    motor = env.get("TRANSCRIPTION") or os.environ.get("TRANSCRIPTION") or "local"
    if motor == "openai" and not env.get("OPENAI_API_KEY"):
        print("[FALTA] TRANSCRIPTION=openai pero no hay OPENAI_API_KEY (o quita TRANSCRIPTION para usar la local)")
        faltan += 1
    else:
        print(f"[OK] transcripción: {'en tu computador (gratis, Whisper local)' if motor != 'openai' else 'API de OpenAI'}")

    if not env.get("GOOGLE_API_KEY") or env.get("GOOGLE_API_KEY", "").startswith("tu_") or env.get("EDITOR_SIN_LLM") == "1":
        print("  Modo sin LLM: cortes, subtítulos, color y música funcionan; el b-roll sale de palabras clave y las"
              " muletillas de una lista (sin contexto). Con GOOGLE_API_KEY (gratis) Gemini lo hace mejor.")
    if not (env.get("PEXELS_API_KEY") or env.get("PIXABAY_API_KEY")):
        print("  Aviso: sin Pexels ni Pixabay el video sale sin b-roll (todo lo demás funciona).")

    print("\n== Brief ==")
    brief = ROOT / "perfil" / "brief.json"
    perfil = ROOT / "perfil" / "perfil.json"
    if brief.is_file():
        try:
            datos = json.loads(brief.read_text(encoding="utf-8"))
            lineas = ", ".join(x.get("id", "?") for x in datos.get("lineas", []))
            print(f"[OK] perfil/brief.json · {datos.get('marca', {}).get('nombre', '?')} · líneas: {lineas}"
                  f" · motion: {datos.get('motor_motion', 'hyperframes')}")
            print("  Validación completa: app/.venv/bin/python -I tools/brief.py validar")
            if datos.get("motor_motion") == "remotion" and not (ROOT / "remotion" / "node_modules").is_dir():
                print("[FALTA] motor Remotion elegido pero no instalado → cd remotion && npm install (revisa su licencia)")
                faltan += 1
        except json.JSONDecodeError as exc:
            print(f"[FALTA] perfil/brief.json no es JSON válido: {exc}")
            faltan += 1
    elif perfil.is_file():
        print("[OK] perfil/perfil.json (perfil antiguo) · recomendado: arma el brief con la skill editor-brief")
    else:
        print("[FALTA] perfil/brief.json → corre la skill editor-brief (marca, líneas, referencias, música, motion)")
        faltan += 1

    print("\nTodo listo." if not faltan else f"\nFaltan {faltan} cosas obligatorias.")
    return 1 if faltan else 0


if __name__ == "__main__":
    sys.exit(main())
