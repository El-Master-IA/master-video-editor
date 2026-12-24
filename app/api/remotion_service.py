"""
Remotion Service (OPCIONAL) -- renders parametrized brand motion-graphics (Intro,
LowerThird, StatCard, QuoteCard, Transition, OutroCTA) via ``npx remotion
render`` as a subprocess.

HyperFrames is the default motion engine of this kit. Remotion is used only when
the brief says ``"motor_motion": "remotion"``. Remotion's license is free for
individuals and companies of up to 3 people; bigger companies need a Remotion
company license (see README).

Design notes
------------
- The brand (colors, fonts, @handle, logo) comes from the brief or from
  marca/<slug>/brand.json (api/marca.py). The logo goes as a base64 data URI in
  --props and the brand fonts are copied to remotion/public/fuentes, so the
  headless Chromium never reads the local filesystem.
- Renders are cached on disk by a hash of (template, props, brand,
  which optional assets are present + their mtimes). A second identical
  request is a cache hit, no subprocess spawned.
- A single asyncio.Semaphore caps how many `npx remotion render`
  subprocesses run concurrently, because the box already runs
  Whisper/silero-vad/FFmpeg and each Remotion render spins up a
  Chromium instance. Default is 1 (configurable).
- Never raises for expected failure modes (missing Node, render
  failure, timeout): always returns a result dict so the pipeline can
  degrade gracefully instead of breaking.
"""

import asyncio
import hashlib
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from api import config
from api.marca import archivo_de_fuente, cargar_marca, logo_data_uri

logger = logging.getLogger(__name__)

StreamCallback = Optional[Callable[[str, dict], None]]

# ---------------------------------------------------------------------------
# Constants / paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
REMOTION_DIR = REPO_ROOT / "remotion"
REMOTION_ENTRY = "src/index.ts"

ALLOWED_TEMPLATES = {
    "intro",
    "lower_third",
    "stat_card",
    "quote_card",
    "transition",
    "outro_cta",
}

# Remotion composition ids only allow [a-zA-Z0-9-] (no underscore).
TEMPLATE_TO_COMPOSITION_ID = {
    "intro": "intro",
    "lower_third": "lower-third",
    "stat_card": "stat-card",
    "quote_card": "quote-card",
    "transition": "transition",
    "outro_cta": "outro-cta",
}

DEFAULT_RENDER_TIMEOUT = 300  # seconds

_semaphore: Optional[asyncio.Semaphore] = None


def _get_semaphore() -> asyncio.Semaphore:
    """Lazily create the module-level concurrency semaphore.

    Sized from config "remotion_concurrency" (default 1). Lazy so the
    configured value is read once actually needed, not at import time.
    """
    global _semaphore
    if _semaphore is None:
        n = int(config.get("remotion_concurrency", 1) or 1)
        _semaphore = asyncio.Semaphore(max(1, n))
    return _semaphore


def _emit(cb: StreamCallback, event: str, data: dict):
    if cb:
        try:
            cb(event, data)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Node / npx availability
# ---------------------------------------------------------------------------

def npx_available() -> bool:
    """Return True if `npx` is on PATH. Never installs Node silently."""
    return shutil.which("npx") is not None


# ---------------------------------------------------------------------------
# Brand fonts -> remotion/public/fuentes
# ---------------------------------------------------------------------------

def prepare_fonts(marca: dict) -> list:
    """Copy the brand fonts (app/fuentes) to remotion/public/fuentes and return [{familia, archivo}]."""
    out = []
    destino = REMOTION_DIR / "public" / "fuentes"
    destino.mkdir(parents=True, exist_ok=True)
    for familia in dict.fromkeys(marca.get("tipografias", {}).values()):
        ruta = archivo_de_fuente(familia)
        if not ruta:
            logger.warning("Fuente '%s' no está en app/fuentes (python -I tools/fuentes.py \"%s\")", familia, familia)
            continue
        if not (destino / ruta.name).is_file():
            shutil.copy2(ruta, destino / ruta.name)
        out.append({"familia": familia, "archivo": ruta.name})
    return out


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def _cache_dir() -> Path:
    d = Path(config.get("temp_dir", "tmp")) / "remotion_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cache_key(template: str, props: dict) -> str:
    payload = {"template": template, "props": props}
    blob = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:24]


# ---------------------------------------------------------------------------
# Subprocess invocation (sync, run via asyncio.to_thread -- matches the
# pattern used by every other subprocess call in this codebase, e.g.
# api/ffmpeg_engine.py's _run_command. Avoids relying on
# asyncio.create_subprocess_exec, which needs the Proactor event loop and
# is more fragile in this Windows + uvicorn setup.)
# ---------------------------------------------------------------------------

def _windows_wrap(cmd: list) -> list:
    """On Windows, `npx` resolves (via PATHEXT) to npx.cmd -- a shell shim
    that CreateProcess cannot exec directly with shell=False (WinError 2).
    Route it through cmd.exe /c, which resolves .cmd shims correctly and
    still quotes each argv element for us (handles spaces in paths)."""
    if sys.platform == "win32":
        return ["cmd", "/c"] + cmd
    return cmd


def _run_remotion_cli(cmd: list, cwd: str, timeout: float) -> dict:
    """Run the Remotion CLI synchronously. Never raises -- always returns a dict."""
    try:
        result = subprocess.run(_windows_wrap(cmd), cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "timed_out": False,
            "not_found": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "returncode": None,
            "stdout": exc.stdout or "",
            "stderr": exc.stderr or "",
            "timed_out": True,
            "not_found": False,
        }
    except FileNotFoundError as exc:
        return {
            "returncode": None, "stdout": "", "stderr": str(exc),
            "timed_out": False, "not_found": True,
        }
    except Exception as exc:  # noqa: BLE001 -- must never raise into the caller
        return {
            "returncode": None, "stdout": "", "stderr": str(exc),
            "timed_out": False, "not_found": False,
        }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def render_graphic(
    template: str,
    props: dict,
    brief: Optional[dict] = None,
    marca_slug: Optional[str] = None,
    out_path: Optional[str] = None,
    stream_cb: StreamCallback = None,
    timeout: float = DEFAULT_RENDER_TIMEOUT,
) -> Dict[str, Any]:
    """Render a brand motion-graphic and return its output path.

    Always returns a dict, never raises:
        {"ok": bool, "path": str | None, "cached": bool, "warnings": [str, ...], "error": str | None}

    On any failure (unknown template, Node missing, render error, timeout)
    this degrades to {"ok": False, ...} so callers can skip the graphic and
    keep the rest of the pipeline running.
    """
    warnings: list = []

    if template not in ALLOWED_TEMPLATES:
        return {
            "ok": False, "path": None, "cached": False, "warnings": warnings,
            "error": f"Template desconocido: '{template}'. Validos: {sorted(ALLOWED_TEMPLATES)}",
        }
    try:
        marca = cargar_marca(brief, marca_slug)
    except FileNotFoundError as exc:
        return {"ok": False, "path": None, "cached": False, "warnings": warnings, "error": str(exc)}

    merged_props = dict(props or {})
    merged_props["marca"] = {k: marca[k] for k in ("nombre", "handle", "colores", "tipografias")}
    merged_props["fuentes"] = prepare_fonts(marca)
    merged_props["logoDataUri"] = logo_data_uri(marca)
    if marca.get("logo") and not merged_props["logoDataUri"]:
        warnings.append(f"Logo no encontrado: {marca['logo']} (se usa la inicial de la marca)")

    key = _cache_key(template, merged_props)
    cached_path = _cache_dir() / f"{key}.mp4"
    final_path = Path(out_path) if out_path else cached_path

    if cached_path.is_file():
        if final_path != cached_path:
            final_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached_path, final_path)
        _emit(stream_cb, "graphic_broll_ready", {"template": template, "path": str(final_path), "cached": True})
        return {"ok": True, "path": str(final_path), "cached": True, "warnings": warnings, "error": None}

    if not npx_available():
        msg = ("Node/npx no encontrado en PATH. Remotion necesita Node 18+ (https://nodejs.org); no se instala "
               "solo. El motion se omite y el video editado sigue listo.")
        warnings.append(msg)
        return {"ok": False, "path": None, "cached": False, "warnings": warnings, "error": msg}
    if not (REMOTION_DIR / "node_modules").is_dir():
        msg = "Falta instalar Remotion: cd remotion && npm install (revisa antes su licencia en el README)."
        warnings.append(msg)
        return {"ok": False, "path": None, "cached": False, "warnings": warnings, "error": msg}

    # Props go to a temp JSON file rather than inline argv (the logo data URI can be long).
    props_path = _cache_dir() / f"{key}.props.json"
    props_path.write_text(json.dumps(merged_props), encoding="utf-8")

    cmd = [
        "npx", "remotion", "render",
        REMOTION_ENTRY,
        TEMPLATE_TO_COMPOSITION_ID[template],
        str(cached_path),
        f"--props={props_path}",
        "--log=error",
    ]
    _emit(stream_cb, "graphic_broll_progress", {"template": template, "message": "Renderizando..."})

    semaphore = _get_semaphore()
    async with semaphore:
        result = await asyncio.to_thread(_run_remotion_cli, cmd, str(REMOTION_DIR), timeout)

    if result["not_found"]:
        msg = f"No se pudo invocar npx: {result['stderr']}"
    elif result["timed_out"]:
        msg = f"Remotion render de '{template}' excedio timeout de {timeout}s"
    elif result["returncode"] != 0 or not cached_path.is_file():
        msg = f"Remotion render fallo (exit {result['returncode']}) para '{template}': {(result['stderr'] or '')[-800:]}"
    else:
        msg = None
    if msg:
        logger.error(msg)
        warnings.append(msg)
        return {"ok": False, "path": None, "cached": False, "warnings": warnings, "error": msg}

    if final_path != cached_path:
        final_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cached_path, final_path)
    _emit(stream_cb, "graphic_broll_ready", {"template": template, "path": str(final_path), "cached": False})
    return {"ok": True, "path": str(final_path), "cached": False, "warnings": warnings, "error": None}
