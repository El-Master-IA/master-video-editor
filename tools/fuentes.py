"""Descarga familias de Google Fonts (licencia OFL o Apache) a app/fuentes/ para subtítulos y motion.

Uso:
  python -I tools/fuentes.py "Montserrat" "Bebas Neue"
  python -I tools/fuentes.py --lista        # las que ya están

Baja los .ttf del repositorio oficial github.com/google/fonts y su licencia (OFL-<Familia>.txt). Las fuentes
OFL se pueden usar en videos comerciales y redistribuir junto al kit; no se venden solas.
Solo usa la librería estándar de Python.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "app" / "fuentes"
API = "https://api.github.com/repos/google/fonts/contents/{lic}/{slug}"
LICENCIAS = ["ofl", "apache", "ufl"]


def pedir(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "master-video-editor"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def descargar(familia: str) -> list:
    slug = "".join(c for c in familia.lower() if c.isalnum())
    for lic in LICENCIAS:
        try:
            items = json.loads(pedir(API.format(lic=lic, slug=slug)))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise
        bajadas = []
        for it in items:
            nombre = it["name"]
            if nombre.endswith(".ttf"):
                destino = DESTINO / nombre
                if not destino.exists():
                    destino.write_bytes(pedir(it["download_url"]))
                bajadas.append(nombre)
            elif nombre in ("OFL.txt", "LICENSE.txt"):
                (DESTINO / f"{'OFL' if lic == 'ofl' else 'LICENCIA'}-{familia.replace(' ', '')}.txt").write_bytes(
                    pedir(it["download_url"]))
        return bajadas
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("familias", nargs="*")
    ap.add_argument("--lista", action="store_true")
    a = ap.parse_args()
    DESTINO.mkdir(parents=True, exist_ok=True)
    if a.lista or not a.familias:
        for f in sorted(DESTINO.glob("*.ttf")):
            print(f.name)
        return 0
    falla = 0
    for fam in a.familias:
        try:
            archivos = descargar(fam)
        except (urllib.error.URLError, OSError) as exc:
            print(f"[FALLA] {fam}: {exc}")
            falla += 1
            continue
        if archivos:
            print(f"[OK] {fam}: {', '.join(archivos)}")
        else:
            print(f"[NO ESTÁ] {fam}: no aparece en Google Fonts (revisa el nombre en fonts.google.com)")
            falla += 1
    print("Las variables ('[wght]') sirven en motion; para subtítulos ASS usa las estáticas cuando existan.")
    return 1 if falla else 0


if __name__ == "__main__":
    sys.exit(main())
