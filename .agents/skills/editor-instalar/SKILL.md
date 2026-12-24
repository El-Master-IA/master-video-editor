---
name: editor-instalar
description: "Instala y deja corriendo el editor de video con IA en este computador: revisa Python, FFmpeg y Node, crea app/.venv, instala dependencias, arma app/.env con las claves y arranca el servidor en http://127.0.0.1:8000. Úsalo la primera vez, en una computadora nueva, o cuando alguien diga \"instala el editor\", \"no arranca el editor\" o \"falta una clave\"."
---

# Instalar el editor

Guía para personas: [`README.md`](../../../README.md). Pide permiso antes de instalar cualquier programa.

## 1. Revisar
```
python -I tools/doctor.py
```
Lee el resultado y arregla solo lo que diga FALTA, en este orden:

| Falta | Windows | Mac | Linux |
|---|---|---|---|
| Python 3.10+ | `winget install Python.Python.3.12` | `brew install python@3.12` | `sudo apt install python3 python3-venv` |
| FFmpeg | `winget install Gyan.FFmpeg` (luego abrir otra terminal) | `brew install ffmpeg` | `sudo apt install ffmpeg` |
| Node 22+ (solo motion) | `winget install OpenJS.NodeJS.LTS` | `brew install node` | nodesource |

Si FFmpeg está instalado pero no en el PATH, pon su ruta en `app/.env` (`FFMPEG_PATH=` y `FFPROBE_PATH=`).

## 2. Entorno de Python
```
python -m venv app/.venv
app/.venv/Scripts/pip install -r app/requirements.txt      # Windows
app/.venv/bin/pip install -r app/requirements.txt          # Mac/Linux
```
Tarda 3-6 minutos (PyTorch y faster-whisper). Si pip falla por espacio o red, repite; no cambies versiones.
En Linux sin GPU agrega `--extra-index-url https://download.pytorch.org/whl/cpu` (PyTorch para CPU, ~2 GB menos).
Las fuentes de subtítulos ya vienen en `app/fuentes/` (Google Fonts, OFL); las de la marca se bajan en el brief.

## 3. Claves
- Si no existe `app/.env`, cópialo de `app/.env.example`.
- Pídele a la persona **en un solo mensaje** las claves que falten, explicando dónde sacarlas (el doctor lo dice):
  - **Ninguna es obligatoria.** Sin claves el editor funciona en modo sin LLM (cortes, subtítulos, color, música gratis).
  - Recomendada y gratis: `GOOGLE_API_KEY` (Gemini mira el video y elige mejor b-roll y muletillas; aistudio.google.com/apikey con la cuenta de Google).
  - La transcripción corre **en el computador** (Whisper local, gratis, sin cuenta). La primera edición baja el modelo (~500 MB): avísalo. Solo si el computador es muy lento, ofrece la nube: `TRANSCRIPTION=openai` + `OPENAI_API_KEY` (paga, centavos por video).
  - Recomendadas y gratis: `PEXELS_API_KEY` y `PIXABAY_API_KEY` (b-roll), `FREESOUND_API_KEY` (efectos).
  - Opcionales y pagas: `ELEVENLABS_API_KEY` (efectos con IA), `FAL_KEY` (b-roll con IA).
- **Nunca** escribas una clave en el chat de vuelta, en un commit ni fuera de `app/.env`. Si la persona prefiere, que la pegue ella misma en el archivo.
- Vuelve a correr `python -I tools/doctor.py` hasta que diga "Todo listo".

## 4. Arrancar
Corre en segundo plano (no bloquees la conversación):
```
python -I tools/servidor.py
```
Abre `http://127.0.0.1:8000` en el panel del navegador y confirma que carga la interfaz. Luego corre
**`editor-brief`** (una pregunta a la vez). Con el brief listo, la persona puede arrastrar su video a la interfaz o
pedirte `/editor-express` (PROMPT.md, pedido 4).

## Si algo falla
- `ffmpeg failed` o `FileNotFoundError: ffmpeg` → FFmpeg no está en el PATH: `FFMPEG_PATH` en `app/.env`.
- `Local transcription failed` → reinstala dependencias; si sigue, usa la nube (`TRANSCRIPTION=openai` + `OPENAI_API_KEY`).
- Transcribe muy lento → `WHISPER_MODEL=base` en `app/.env` (más rápido, algo menos preciso) o la nube de OpenAI.
- `... is not configured` → falta esa clave en `app/.env` (y reinicia el servidor); sin ella el paso se salta.
- Subtítulos con otra letra → faltan las fuentes de `app/fuentes/` (vuelve a clonar o `tools/fuentes.py Poppins Anton`).
- Puerto ocupado → `python -I tools/servidor.py --puerto 8010` y usa `--api http://127.0.0.1:8010` en `tools/editar.py`.
- Aviso `google.generativeai` deprecado al arrancar → es solo un aviso; funciona.
