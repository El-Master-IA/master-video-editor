"""Crea y renderiza una tarjeta de motion con la marca del brief: intro, lower third, cifra o CTA.

Motor por defecto: HyperFrames (HeyGen, Apache 2.0, gratis y local). Opcional: Remotion, si el brief dice
"motor_motion": "remotion" o se pasa --motor remotion (ver su licencia en el README).

Uso:
  python -I tools/motion_tarjeta.py cta --texto "Sígueme para más"
  python -I tools/motion_tarjeta.py intro --texto "Cómo editar en 5 minutos" --segundos 2.5
  python -I tools/motion_tarjeta.py lower_third --texto "Nombre Apellido" --detalle "Cargo o tema"
  python -I tools/motion_tarjeta.py cifra --texto "3x" --detalle "más alcance en 30 días"
  python -I tools/motion_tarjeta.py cta --solo-proyecto        # escribe el proyecto sin renderizar

Sale en motion/<tipo>-<slug>/ (proyecto HyperFrames) y el video en motion/<tipo>-<slug>.mp4 (intro y CTA, pantalla
completa) o .webm (lower third y cifra, fondo transparente para pegar con tools/pegar_motion.py --overlay).
Todo el texto va dentro de la zona segura común de Instagram + TikTok (tools/zonas_seguras.json).
Requiere Node 22+ (npx). Solo usa la librería estándar de Python.
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
from api.brief_parametros import cargar_brief  # noqa: E402
from api.marca import archivo_de_fuente, cargar_marca  # noqa: E402

HYPERFRAMES = "hyperframes@0.10.46"
TIPOS = {"intro": "mp4", "cta": "mp4", "lower_third": "webm", "cifra": "webm"}
REMOTION = {"intro": "intro", "cta": "outro_cta", "lower_third": "lower_third", "cifra": "stat_card"}


def slug(texto: str) -> str:
    plano = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", plano).strip("-")
    return s[:40] or "tarjeta"


def css_fuentes(marca: dict, destino: Path) -> str:
    """Copia las fuentes de la marca al proyecto y arma los @font-face."""
    reglas = []
    (destino / "fonts").mkdir(parents=True, exist_ok=True)
    for familia in dict.fromkeys(marca["tipografias"].values()):
        ruta = archivo_de_fuente(familia)
        if not ruta:
            print(f"  Aviso: la fuente '{familia}' no está en app/fuentes → python -I tools/fuentes.py \"{familia}\"")
            continue
        shutil.copy2(ruta, destino / "fonts" / ruta.name)
        reglas.append(f'@font-face {{ font-family: "{familia}"; src: url("fonts/{ruta.name}"); }}')
    return "\n      ".join(reglas)


def html_tarjeta(tipo: str, texto: str, detalle: str, marca: dict, ancho: int, alto: int, seg: float, fuentes: str) -> str:
    c, t = marca["colores"], marca["tipografias"]
    transparente = TIPOS[tipo] == "webm"
    # zona segura (fracciones de app/api/safe_zone.py): x 5,5 %-85 %, y 12 %-60 %
    izq, der, arr, aba = 0.055 * ancho, 0.85 * ancho, 0.12 * alto, 0.60 * alto
    ancho_zona = der - izq
    e = html.escape
    handle = e(marca.get("handle") or "")
    if tipo == "intro":
        cuerpo = f"""<div id="marco" class="centro">
        <div id="inicial">{e(marca['nombre'][:1].upper())}</div>
        <h1 id="t1">{e(texto)}</h1>
        <p id="t2">{e(detalle or handle)}</p>
      </div>"""
        anim = """tl.from("#inicial", { scale: 0.6, opacity: 0, duration: 0.45, ease: "back.out(2)" }, 0.1)
        .from("#t1", { y: 40, opacity: 0, duration: 0.5, ease: "power3.out" }, 0.35)
        .from("#t2", { y: 20, opacity: 0, duration: 0.4, ease: "power3.out" }, 0.6)
        .to("#marco", { opacity: 0, duration: 0.3, ease: "power2.in" }, DUR - 0.3);"""
    elif tipo == "cta":
        cuerpo = f"""<div id="marco" class="centro">
        <h1 id="t1">{e(texto)}</h1>
        <p id="t2">{e(detalle or handle)}</p>
        <div id="barra"></div>
      </div>"""
        anim = """tl.from("#t1", { y: 60, opacity: 0, duration: 0.5, ease: "power3.out" }, 0.1)
        .from("#t2", { y: 30, opacity: 0, duration: 0.4, ease: "power3.out" }, 0.35)
        .from("#barra", { scaleX: 0, duration: 0.5, ease: "power2.out" }, 0.45);"""
    elif tipo == "lower_third":
        cuerpo = f"""<div id="lt">
        <div id="acento"></div>
        <div><div id="t1">{e(texto)}</div><div id="t2">{e(detalle or handle)}</div></div>
      </div>"""
        anim = """tl.from("#lt", { x: -120, opacity: 0, duration: 0.45, ease: "power3.out" }, 0)
        .from("#acento", { scaleY: 0, duration: 0.3, ease: "power2.out" }, 0.15)
        .to("#lt", { x: -120, opacity: 0, duration: 0.35, ease: "power2.in" }, DUR - 0.4);"""
    else:  # cifra
        cuerpo = f"""<div id="cifra">
        <div id="t1">{e(texto)}</div>
        <div id="t2">{e(detalle)}</div>
      </div>"""
        anim = """tl.from("#t1", { scale: 0.5, opacity: 0, duration: 0.45, ease: "back.out(1.8)" }, 0)
        .from("#t2", { y: 20, opacity: 0, duration: 0.35, ease: "power3.out" }, 0.3)
        .to("#cifra", { opacity: 0, duration: 0.3, ease: "power2.in" }, DUR - 0.35);"""
    fondo = "transparent" if transparente else c["fondo"]
    return f"""<!doctype html>
<html lang="es">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={ancho}, height={alto}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      {fuentes}
      :root {{ --fondo: {c['fondo']}; --primario: {c['primario']}; --secundario: {c['secundario']}; --texto: {c['texto']};
        --titulos: "{t['titulos']}", sans-serif; --cuerpo: "{t['texto']}", sans-serif; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {ancho}px; height: {alto}px; overflow: hidden; background: {fondo}; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
      .centro {{ position: absolute; left: {izq:.0f}px; width: {ancho_zona:.0f}px; top: {arr:.0f}px; height: {aba - arr:.0f}px;
        display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 28px; }}
      #inicial {{ width: 180px; height: 180px; border-radius: 50%; background: var(--primario); color: var(--fondo);
        font-family: var(--titulos); font-size: 96px; display: flex; align-items: center; justify-content: center; }}
      .centro h1 {{ font-family: var(--titulos); color: var(--texto); font-size: {int(ancho * 0.085)}px; line-height: 1.05;
        font-weight: 400; text-transform: uppercase; }}
      .centro p {{ font-family: var(--cuerpo); color: var(--primario); font-size: {int(ancho * 0.04)}px; }}
      #barra {{ width: 40%; height: 10px; background: var(--primario); transform-origin: left center; }}
      #lt {{ position: absolute; left: {izq:.0f}px; top: {0.30 * alto:.0f}px; max-width: {ancho_zona:.0f}px; display: flex; gap: 18px; }}
      #acento {{ width: 10px; background: var(--primario); transform-origin: top center; }}
      #lt #t1 {{ font-family: var(--titulos); font-size: {int(ancho * 0.05)}px; color: var(--texto); background: var(--fondo);
        padding: 6px 20px; display: inline-block; text-transform: uppercase; }}
      #lt #t2 {{ font-family: var(--cuerpo); font-size: {int(ancho * 0.028)}px; color: var(--fondo); background: var(--primario);
        padding: 4px 20px; margin-top: 6px; display: inline-block; }}
      #cifra {{ position: absolute; left: {izq:.0f}px; width: {ancho_zona:.0f}px; top: {arr + 0.03 * alto:.0f}px; text-align: center; }}
      #cifra #t1 {{ font-family: var(--titulos); font-size: {int(ancho * 0.16)}px; color: var(--primario);
        text-shadow: 0 6px 24px rgba(0,0,0,.55); }}
      #cifra #t2 {{ font-family: var(--cuerpo); font-size: {int(ancho * 0.036)}px; color: var(--texto); font-weight: 700;
        text-shadow: 0 3px 12px rgba(0,0,0,.8); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{seg}" data-width="{ancho}" data-height="{alto}">
      <div class="clip" data-start="0" data-duration="{seg}" data-track-index="0">
      {cuerpo}
      </div>
    </div>
    <script>
      const DUR = {seg};
      const tl = gsap.timeline({{ paused: true }});
      {anim}
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def escribir_proyecto(dest: Path, nombre: str, contenido: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "index.html").write_text(contenido, encoding="utf-8")
    (dest / "hyperframes.json").write_text(json.dumps({
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
    }, indent=2) + "\n", encoding="utf-8")
    (dest / "meta.json").write_text(json.dumps({"id": nombre, "name": nombre}, indent=2) + "\n", encoding="utf-8")
    (dest / "package.json").write_text(json.dumps({
        "name": nombre, "private": True, "type": "module",
        "scripts": {"check": f"npx --yes {HYPERFRAMES} check", "render": f"npx --yes {HYPERFRAMES} render"},
    }, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tipo", choices=list(TIPOS))
    ap.add_argument("--texto", help="texto principal (por defecto: CTA del brief o nombre de la marca)")
    ap.add_argument("--detalle", default="", help="segunda línea (por defecto el @handle)")
    ap.add_argument("--segundos", type=float, default=3.0)
    ap.add_argument("--ancho", type=int, default=1080)
    ap.add_argument("--alto", type=int, default=1920)
    ap.add_argument("--brief", type=Path, default=RAIZ / "perfil" / "brief.json")
    ap.add_argument("--marca", help="usar marca/<slug>/brand.json en vez del brief")
    ap.add_argument("--motor", choices=["hyperframes", "remotion"], help="por defecto el del brief (hyperframes)")
    ap.add_argument("--salida", type=Path, help="archivo de video de salida")
    ap.add_argument("--solo-proyecto", action="store_true", help="no renderiza (HyperFrames)")
    a = ap.parse_args()

    brief = cargar_brief(a.brief)
    marca = cargar_marca(brief, a.marca)
    motor = a.motor or (brief or {}).get("motor_motion") or "hyperframes"
    cta = (((brief or {}).get("edicion") or {}).get("motion") or {}).get("cta_texto")
    texto = a.texto or (cta if a.tipo == "cta" and cta else marca["nombre"])
    nombre = f"{a.tipo.replace('_', '-')}-{slug(texto)}"
    ext = TIPOS[a.tipo] if motor == "hyperframes" else "mp4"
    salida = (a.salida or RAIZ / "motion" / f"{nombre}.{ext}").resolve()
    salida.parent.mkdir(parents=True, exist_ok=True)

    if motor == "remotion":
        import asyncio
        from api.remotion_service import render_graphic
        props = {"durationInFrames": int(a.segundos * 30), "ancho": a.ancho, "alto": a.alto}
        props.update({"intro": {"title": texto, "subtitle": a.detalle or marca.get("handle")},
                      "cta": {"ctaText": texto, "handle": a.detalle or marca.get("handle")},
                      "lower_third": {"primaryText": texto, "secondaryText": a.detalle or None},
                      "cifra": {"value": texto, "label": a.detalle or ""}}[a.tipo])
        print("Motor Remotion (opcional). Licencia: gratis para personas y empresas de hasta 3 personas.")
        r = asyncio.run(render_graphic(REMOTION[a.tipo], props, brief=brief, marca_slug=a.marca, out_path=str(salida),
                                       timeout=900))
        for w in r["warnings"]:
            print("  Aviso:", w)
        if not r["ok"]:
            print("ERROR:", r["error"])
            return 1
        print(f"ok · {salida.relative_to(RAIZ) if salida.is_relative_to(RAIZ) else salida}")
        return 0

    proyecto = RAIZ / "motion" / nombre
    proyecto.mkdir(parents=True, exist_ok=True)
    fuentes = css_fuentes(marca, proyecto)
    escribir_proyecto(proyecto, nombre, html_tarjeta(a.tipo, texto, a.detalle, marca, a.ancho, a.alto, a.segundos, fuentes))
    print(f"Proyecto HyperFrames: {proyecto.relative_to(RAIZ)}")
    if a.solo_proyecto:
        return 0
    npx = shutil.which("npx")
    if not npx:
        print("ERROR: falta Node 22+ (npx). El video editado no lo necesita; el motion sí.")
        return 1
    cmd = [npx, "--yes", HYPERFRAMES, "render", "--format", TIPOS[a.tipo], "--output", str(salida), "--quiet"]
    print("Renderizando:", " ".join(cmd[1:]))
    r = subprocess.run(cmd, cwd=proyecto)
    if r.returncode != 0 or not salida.is_file():
        print(f"ERROR: HyperFrames falló (exit {r.returncode}). Prueba: cd {proyecto} && npx {HYPERFRAMES} check")
        return 1
    print(f"ok · {salida.relative_to(RAIZ) if salida.is_relative_to(RAIZ) else salida}")
    pega = "--intro" if a.tipo == "intro" else "--cierre" if a.tipo == "cta" else "--overlay"
    print(f"Pégalo: python -I tools/pegar_motion.py videos/editados/<video>.mp4 {pega} "
          f"{salida.relative_to(RAIZ) if salida.is_relative_to(RAIZ) else salida}{'@<segundo>' if pega == '--overlay' else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
