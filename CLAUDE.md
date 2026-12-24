# Master Video Editor · kit para Claude Code

Video de la persona → video editado con su marca y su línea de edición (corte fino de silencios, muletillas y
tropiezos; subtítulos con 14 plantillas; b-roll y música gratis con licencia; color) y, opcional, motion graphics
con HyperFrames (por defecto) o Remotion (opcional).

- Primera vez: skill `editor-instalar` y luego `editor-brief` (una pregunta a la vez → `perfil/brief.json`, esquema
  `perfil/brief.schema.json`, ejemplo `perfil/brief.ejemplo.json`). Cada video: `editor-express` con su `Línea:`.
  Recursos: `editor-recursos-gratis`. Motion: `editor-motion`. Pedidos copiables: `PROMPT.md` (1-10).
- Líneas de edición en `lineas/` (guía por línea + `criterio-editorial.md` + valores en `lineas.json`). El brief
  las ajusta por línea; `python -I tools/brief.py parametros --linea <id>` muestra lo que se usa.
- Agentes: `.claude/agents/editor-*.md` (`editor-qa`, `editor-motion`).
- El editor vive en `app/` (FastAPI `main.py` + `api/`, interfaz `app/frontend/index.html`). Arranque:
  `python -I tools/servidor.py [--puerto N]` → `http://127.0.0.1:8000`. Claves en `app/.env` (plantilla
  `app/.env.example`), **todas opcionales**: sin `GOOGLE_API_KEY` (o con `EDITOR_SIN_LLM=1`) corre en modo sin LLM
  (`api/heuristica.py`). Transcripción local con faster-whisper (`WHISPER_MODEL=small`); `TRANSCRIPTION=openai` usa la API.
- Módulos nuevos: `api/corte_fino.py` (muletillas, repeticiones, tropiezos, guion, alinear subtítulos),
  `api/plantillas_ass.py` + `api/subtitulos/catalogo.json` (plantillas ASS, fuentes OFL de `app/fuentes/` vía
  fontsdir), `api/linea_tiempo.py` (subtítulos a la línea de tiempo cortada), `api/brief.py` (pydantic) y
  `api/brief_parametros.py` (stdlib), `api/marca.py`, `api/remotion_service.py` (opcional).
- Scripts (siempre `python -I`): `doctor`, `servidor`, `editar` (lee brief + `--linea` + `--guion`), `brief`,
  `fuentes`, `qa_audio` (con app/.venv), `qa_video`, `motion_tarjeta`, `pegar_motion`, `recursos`,
  `analizar_referencia`, `sync_codex`.
- API: `POST /upload` → `POST /prepare {file_id, options:{subtitle_style, fuente, colores, palabras_por_pagina,
  muletillas, guion, cortar_fuera_de_guion, silencio_min_ms, sin_llm}}` → `GET /qa-corte/{job}` →
  `POST /export {job_id, options:{color_grade, quality, skip_broll, skip_sfx, skip_subtitles}}` →
  `GET /download/{job}`. Subtítulos: `GET/PUT /subtitles/{job}`. Plantillas: `GET /plantillas`.
- Zona segura común Instagram + TikTok: `tools/zonas_seguras.json` = `app/api/safe_zone.py`. Texto, logos y caras
  fuera de la zona = no se entrega.
- Tests: `app/.venv/bin/python -m pytest -q` (clips sintéticos, sin llaves; Gemini y Whisper mockeados).
- Reglas: el original nunca se toca (salidas en `videos/editados/`); solo recursos con licencia comercial y
  créditos CC BY entregados; nada se publica sin OK; claves solo en `app/.env`; proveedores de pago solo si el brief
  los permite con tope > 0; sin voces clonadas ni caras de terceros; sin rutas absolutas ni datos de clientes en el repo.
- Español en textos, docs y commits; el código nuevo usa identificadores en español (el heredado del editor sigue
  en inglés). Tras editar skills o agentes: `python -I tools/sync_codex.py`.
