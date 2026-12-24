"""Busca y descarga recursos GRATIS para tus videos, con su licencia y atribución.

Uso:
  python -I tools/recursos.py "ciudad de noche" --tipo video --vertical
  python -I tools/recursos.py "whoosh" --tipo sfx --descargar 3
  python -I tools/recursos.py "lofi chill" --tipo musica --descargar 2
  python -I tools/recursos.py "oficina moderna" --tipo foto --fuente pexels

Galerías (claves gratis en app/.env; Openverse no necesita clave):
  video  → pexels, pixabay
  foto   → pexels, pixabay, openverse
  sfx    → freesound, openverse
  musica → openverse (Jamendo, ccMixter, Wikimedia…), freesound

Descarga en recursos/<tipo>/ y deja recursos/<tipo>/atribucion.json con autor, licencia y enlace.
Por defecto solo trae licencias que permiten uso comercial y editar (CC0, CC BY, Pexels, Pixabay).
Revisa siempre la licencia antes de publicar: CC BY pide dar crédito en la descripción.
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "master-video-editor/1.0"}


def claves() -> dict:
    env = ROOT / "app" / ".env"
    datos = {}
    if env.is_file():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                k, v = linea.split("=", 1)
                datos[k.strip()] = v.strip().strip('"').strip("'")
    return datos


def get_json(url: str, cabeceras=None) -> dict:
    req = urllib.request.Request(url, headers={**UA, **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def pexels(q, tipo, n, vertical, k, comercial=True):
    if not k.get("PEXELS_API_KEY"):
        return []
    h = {"Authorization": k["PEXELS_API_KEY"]}
    params = {"query": q, "per_page": n, **({"orientation": "portrait"} if vertical else {})}
    if tipo == "video":
        d = get_json("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(params), h)
        out = []
        for v in d.get("videos", []):
            files = sorted((f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f.get("width")),
                           key=lambda f: abs(f["height" if vertical else "width"] - 1920))
            if files:
                f = files[0]
                out.append({"fuente": "pexels", "titulo": v["url"].rstrip("/").split("/")[-1], "dl": f["link"],
                            "pagina": v["url"], "autor": v["user"]["name"], "licencia": "Pexels License",
                            "ancho": f["width"], "alto": f["height"], "duracion_s": v.get("duration")})
        return out
    d = get_json("https://api.pexels.com/v1/search?" + urllib.parse.urlencode(params), h)
    return [{"fuente": "pexels", "titulo": p.get("alt") or str(p["id"]), "dl": p["src"]["large2x"],
             "pagina": p["url"], "autor": p["photographer"], "licencia": "Pexels License",
             "ancho": p["width"], "alto": p["height"]} for p in d.get("photos", [])]


def pixabay(q, tipo, n, vertical, k, comercial=True):
    if not k.get("PIXABAY_API_KEY"):
        return []
    params = {"key": k["PIXABAY_API_KEY"], "q": q, "per_page": max(n, 3), "safesearch": "true"}
    if tipo == "video":
        d = get_json("https://pixabay.com/api/videos/?" + urllib.parse.urlencode(params))
        out = []
        for h in d.get("hits", []):
            f = h["videos"].get("large") or h["videos"].get("medium") or {}
            if f.get("url") and (not vertical or f.get("height", 0) > f.get("width", 1)):
                out.append({"fuente": "pixabay", "titulo": h.get("tags", ""), "dl": f["url"], "pagina": h["pageURL"],
                            "autor": h["user"], "licencia": "Pixabay Content License",
                            "ancho": f.get("width"), "alto": f.get("height"), "duracion_s": h.get("duration")})
        return out[:n]
    params.update({"image_type": "photo", **({"orientation": "vertical"} if vertical else {})})
    d = get_json("https://pixabay.com/api/?" + urllib.parse.urlencode(params))
    return [{"fuente": "pixabay", "titulo": h.get("tags", ""), "dl": h["largeImageURL"], "pagina": h["pageURL"],
             "autor": h["user"], "licencia": "Pixabay Content License",
             "ancho": h["imageWidth"], "alto": h["imageHeight"]} for h in d.get("hits", [])][:n]


def openverse(q, tipo, n, vertical, k, comercial=True):
    if tipo == "video":
        return []
    endpoint = "images" if tipo == "foto" else "audio"
    params = {"q": q, "page_size": n}
    if tipo == "foto" and vertical:
        params["aspect_ratio"] = "tall"
    if tipo == "musica":
        params["category"] = "music"
    if comercial:
        params["license_type"] = "commercial,modification"
    d = get_json(f"https://api.openverse.org/v1/{endpoint}/?" + urllib.parse.urlencode(params))
    return [{"fuente": f"openverse/{r.get('source')}", "titulo": r.get("title", ""), "dl": r.get("url"),
             "pagina": r.get("foreign_landing_url"), "autor": r.get("creator"),
             "licencia": f"{'CC0' if r.get('license') == 'cc0' else 'CC ' + r.get('license', '').upper()} "
                         f"{r.get('license_version', '')}".strip(),
             "duracion_s": round(r["duration"] / 1000, 1) if r.get("duration") else None}
            for r in d.get("results", []) if r.get("url")]


def freesound(q, tipo, n, vertical, k, comercial=True):
    if tipo not in ("sfx", "musica") or not k.get("FREESOUND_API_KEY"):
        return []
    filtro = "duration:[0 TO 8]" if tipo == "sfx" else "duration:[30 TO 300]"
    if comercial:
        filtro += ' license:("Creative Commons 0" OR "Attribution")'
    params = {"query": q, "token": k["FREESOUND_API_KEY"], "page_size": n, "filter": filtro,
              "fields": "id,name,previews,license,username,duration,url"}
    d = get_json("https://freesound.org/apiv2/search/text/?" + urllib.parse.urlencode(params))
    return [{"fuente": "freesound", "titulo": r["name"], "dl": r["previews"]["preview-hq-mp3"], "pagina": r["url"],
             "autor": r["username"], "licencia": r["license"], "duracion_s": round(r["duration"], 1)}
            for r in d.get("results", [])]


FUENTES = {"video": ["pexels", "pixabay"], "foto": ["pexels", "pixabay", "openverse"],
           "sfx": ["freesound", "openverse"], "musica": ["openverse", "freesound"]}
FUNCS = {"pexels": pexels, "pixabay": pixabay, "openverse": openverse, "freesound": freesound}


def nombre_archivo(r: dict, i: int, tipo: str) -> str:
    ext = Path(urllib.parse.urlparse(r["dl"]).path).suffix.lower() or (".mp4" if tipo == "video" else ".mp3")
    base = re.sub(r"[^a-z0-9]+", "-", (r.get("titulo") or "recurso").lower())[:40].strip("-") or "recurso"
    return f"{i:02d}-{r['fuente'].split('/')[0]}-{base}{ext}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("busqueda")
    ap.add_argument("--tipo", choices=list(FUENTES), default="video")
    ap.add_argument("--fuente", help="una o varias separadas por coma (por defecto todas las del tipo)")
    ap.add_argument("--cantidad", type=int, default=6)
    ap.add_argument("--vertical", action="store_true", help="solo formato vertical (9:16)")
    ap.add_argument("--descargar", type=int, default=0, help="descarga los N primeros")
    ap.add_argument("--todas-licencias", action="store_true",
                    help="incluye licencias no comerciales o sin derivados (por defecto solo uso comercial)")
    a = ap.parse_args()

    k = claves()
    fuentes = a.fuente.split(",") if a.fuente else FUENTES[a.tipo]
    resultados, avisos = [], []
    for f in fuentes:
        try:
            r = FUNCS[f](a.busqueda, a.tipo, a.cantidad, a.vertical, k, not a.todas_licencias)
            if not r and f != "openverse":
                avisos.append(f"{f}: sin resultados o sin clave en app/.env")
            resultados += r
        except Exception as exc:
            avisos.append(f"{f}: {exc}")

    for i, r in enumerate(resultados, 1):
        extra = f"{r.get('ancho')}x{r.get('alto')}" if r.get("ancho") else ""
        dur = f"{r['duracion_s']} s" if r.get("duracion_s") else ""
        print(f"{i:>2}. [{r['fuente']}] {r['titulo'][:60]} · {r['autor']} · {r['licencia']} {extra} {dur}".rstrip())
    for av in avisos:
        print("  aviso → " + av)

    if a.descargar and resultados:
        carpeta = ROOT / "recursos" / a.tipo
        carpeta.mkdir(parents=True, exist_ok=True)
        atr_path = carpeta / "atribucion.json"
        atr = json.loads(atr_path.read_text(encoding="utf-8")) if atr_path.is_file() else []
        for i, r in enumerate(resultados[:a.descargar], 1):
            destino = carpeta / nombre_archivo(r, len(atr) + i, a.tipo)
            req = urllib.request.Request(r["dl"], headers=UA)
            with urllib.request.urlopen(req, timeout=120) as resp:
                destino.write_bytes(resp.read())
            atr.append({"archivo": destino.name, "busqueda": a.busqueda, **r})
            print(f"  descargado → {destino.relative_to(ROOT)}")
        atr_path.write_text(json.dumps(atr, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  atribución → {atr_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
