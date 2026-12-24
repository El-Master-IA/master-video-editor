"""Brief inicial: validar, ver qué parámetros salen para una línea y regenerar el esquema JSON.

Uso (con el Python del entorno: app/.venv):
  python -I tools/brief.py validar [perfil/brief.json]
  python -I tools/brief.py parametros [--linea reel-hablado] [--brief perfil/brief.json]
  python -I tools/brief.py esquema            # reescribe perfil/brief.schema.json
  python -I tools/brief.py lineas             # lista las líneas de edición
"""
import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

from api.brief_parametros import BriefError, cargar_brief, cargar_lineas, parametros  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validar")
    v.add_argument("ruta", nargs="?", type=Path, default=RAIZ / "perfil" / "brief.json")
    p = sub.add_parser("parametros")
    p.add_argument("--linea")
    p.add_argument("--brief", type=Path, default=RAIZ / "perfil" / "brief.json")
    sub.add_parser("esquema")
    sub.add_parser("lineas")
    a = ap.parse_args()

    if a.cmd == "lineas":
        for lid, d in cargar_lineas().items():
            print(f"{lid:18s} {d['formato']:5s} {d['duracion_s'][0]}-{d['duracion_s'][1]} s · {d['nombre']}")
        return 0
    if a.cmd == "parametros":
        try:
            print(json.dumps(parametros(cargar_brief(a.brief), a.linea), ensure_ascii=False, indent=2))
        except BriefError as exc:
            print(f"ERROR: {exc}")
            return 1
        return 0

    try:
        from pydantic import ValidationError
        from api.brief import esquema_json, validar_archivo
    except ImportError:
        print("Falta pydantic: usa el Python del entorno (app/.venv) o instala app/requirements.txt")
        return 2
    if a.cmd == "esquema":
        destino = RAIZ / "perfil" / "brief.schema.json"
        destino.write_text(json.dumps(esquema_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"ok · {destino.relative_to(RAIZ)}")
        return 0
    if not a.ruta.is_file():
        print(f"No existe {a.ruta}. Arma el brief con la skill editor-brief (o copia perfil/brief.ejemplo.json).")
        return 1
    try:
        b = validar_archivo(a.ruta)
    except (ValidationError, ValueError) as exc:
        print(f"Brief inválido ({a.ruta}):\n{exc}")
        return 1
    print(f"ok · {b.marca.nombre} · líneas: {', '.join(x.id for x in b.lineas)} · motion: {b.motor_motion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
