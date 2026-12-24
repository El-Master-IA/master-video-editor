"""Arranca el editor en http://127.0.0.1:8000 usando el entorno app/.venv.

Uso: python -I tools/servidor.py [--puerto 8000]
Abre http://127.0.0.1:8000 en el navegador para usar la interfaz, o usa tools/editar.py.
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
APP = Path(__file__).resolve().parents[1] / "app"


def python_venv() -> Path:
    for p in (APP / ".venv/Scripts/python.exe", APP / ".venv/bin/python"):
        if p.is_file():
            return p
    sys.exit("Falta app/.venv. Créalo con:\n  python -m venv app/.venv\n"
             "  y luego instala: app/.venv/Scripts/pip install -r app/requirements.txt  (Mac/Linux: app/.venv/bin/pip)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8000)
    a = ap.parse_args()
    print(f"Editor en http://127.0.0.1:{a.puerto}  (Ctrl+C para apagarlo)", flush=True)
    subprocess.run([str(python_venv()), "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
                    "--port", str(a.puerto)], cwd=APP)


if __name__ == "__main__":
    main()
