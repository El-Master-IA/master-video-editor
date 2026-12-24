"""QA de voz de una toma o de un video editado: bloques de voz, muletillas, repeticiones, tropiezos, palabras
estiradas, pausas largas y, si hay guion, lo dicho fuera de guion. No edita nada: escribe un informe.

Uso (con el Python del entorno, app/.venv):
  python -I tools/qa_audio.py videos/toma.mp4
  python -I tools/qa_audio.py videos/toma.mp4 --guion guiones/toma.txt --modelo small
  python -I tools/qa_audio.py videos/editados/x-editado.mp4 --final     # segunda red: debe dar 0 tropiezos

Cada bloque de voz se transcribe SOLO (si Whisper oye la frase completa fusiona las repeticiones y se traga los
"eeh"). Escribe <video>.qa-voz.md y .qa-voz.json junto al video. Muletillas propias: las del brief.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

from api import corte_fino  # noqa: E402
from api.brief_parametros import cargar_brief  # noqa: E402

PROMPT = "Eh... mmm, este, o sea, eh, pues..."  # hace que Whisper escriba las muletillas en vez de omitirlas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--guion", type=Path)
    ap.add_argument("--modelo", default=os.environ.get("WHISPER_MODEL", "small"))
    ap.add_argument("--idioma", default=None, help="es por defecto (o el del brief)")
    ap.add_argument("--final", action="store_true", help="sale con código 1 si quedan tropiezos o repeticiones")
    a = ap.parse_args()
    if not a.video.is_file():
        sys.exit(f"No encuentro {a.video}")

    import soundfile as sf
    from faster_whisper import WhisperModel
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    brief = cargar_brief() or {}
    idioma = a.idioma or brief.get("idioma") or "es"
    guion = a.guion.read_text(encoding="utf-8") if a.guion else ""

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "toma16k.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(a.video), "-ac", "1", "-ar", "16000", str(wav)], check=True)
        x, sr = sf.read(wav, dtype="float32")
        ts = get_speech_timestamps(x, VadOptions(threshold=0.5, min_silence_duration_ms=90, speech_pad_ms=30,
                                                 min_speech_duration_ms=120))
        voz = [[round(t["start"] / sr, 2), round(t["end"] / sr, 2)] for t in ts]
        print(f"{len(voz)} bloques de voz · modelo {a.modelo}", flush=True)
        modelo = WhisperModel(a.modelo, device="cpu", compute_type="int8")
        palabras = []
        tramo = Path(tmp) / "bloque.wav"
        for ini, fin in voz:
            sf.write(tramo, x[int(ini * sr):int(fin * sr)], sr)
            segs, _ = modelo.transcribe(str(tramo), language=idioma, beam_size=5, word_timestamps=True, vad_filter=False,
                                        condition_on_previous_text=False, initial_prompt=PROMPT)
            ws = [{"word": w.word.strip(), "start": round(ini + w.start, 2), "end": round(ini + w.end, 2)}
                  for s in segs for w in s.words if w.word.strip()]
            print(f"[{ini:6.2f}-{fin:6.2f}] {' '.join(w['word'] for w in ws)}", flush=True)
            palabras += ws

    informe = corte_fino.analizar(palabras, guion, brief.get("muletillas_propias") or [])
    informe["bloques_de_voz"] = voz
    informe["palabras"] = palabras
    base = a.video.with_suffix("")
    Path(f"{base}.qa-voz.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(f"{base}.qa-voz.md").write_text(corte_fino.informe_markdown(informe, f"QA de voz · {a.video.name}"), encoding="utf-8")
    pendientes = len(informe["reinicios"]) + len(informe["repeticiones"])
    print(f"\n{len(informe['muletillas'])} muletillas · {pendientes} tropiezos/repeticiones · "
          f"{len(informe['pausas_largas'])} pausas largas · {len(informe['guion'])} diferencias con el guion")
    print(f"Informe: {base}.qa-voz.md")
    if a.final:
        print("QA final:", "OK, sin tropiezos" if not pendientes else f"{pendientes} por corregir: NO entregar")
        return 1 if pendientes else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
