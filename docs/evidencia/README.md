# Evidencia de las pruebas en limpio (18 dic 2026)

Clon limpio desde GitHub en una carpeta temporal, `python3 -m venv app/.venv`, `pip install` de
`app/requirements.txt` (PyTorch para CPU) + pytest. Equipo de pruebas: Linux, Python 3.12, FFmpeg 6.1 con libass y
flite, Node 24, GPU NVIDIA **sin** librerías de CUDA, carga alta (~50) que alarga todos los tiempos. Sin ninguna
clave de API: todo corrió en **modo sin LLM**.

| Archivo | Qué prueba | Resultado |
|---|---|---|
| `doctor.txt` | `tools/doctor.py` antes y después de crear el brief | sin brief: falta 1; con brief: "Todo listo" |
| `pytest.txt` | 44 tests (clips sintéticos, Gemini y Whisper mockeados) | 44 passed |
| `edicion-intento1-whisper-sin-cublas.txt` | primera edición de punta a punta | salió el video pero **sin transcripción**: Whisper falló en la GPU sin cuBLAS → se corrigió (reintenta en CPU) |
| `edicion.txt` | edición de punta a punta sobre `tools/clip_prueba.py` (voz sintética flite, 11,5 s) con guion y música sintética | 11,5 s → 5,85 s; subtítulos `impacto` con el texto del guion y el color del brief; velocidad 1,15x; ducking |
| `qa-corte-clip-prueba.md` | informe de corte fino de esa edición | muletilla, pausas, palabra estirada y 2 tramos fuera de guion |
| `qa_video.txt`, `hoja-contacto-clip-prueba.jpg` | QA técnico | OK · -14,6 LUFS · pico -1,9 dBFS · subtítulos dentro de la zona segura |
| `servidor-curl.txt` | servidor en 127.0.0.1:48731, curl y apagado | 200 en `/jobs`, `/` → interfaz, 16 plantillas; luego 000 |
| `motion.txt` | tarjeta CTA en HyperFrames y lower third en Remotion con la marca de ejemplo | ambos renderizados (1080x1920) |
| `plantillas-subtitulos.jpg` | las 14 plantillas ASS con las fuentes OFL incluidas | — |
| `gitleaks.txt` | gitleaks 8.30.1 sobre el árbol publicado | no leaks found |
| `grep.txt` | rastros de clientes, rutas y material privado | 0 en el árbol publicado |

La voz sintética de FFmpeg (flite) solo habla inglés: por eso el clip de prueba está en inglés. Whisper no
transcribe los "um, uh" de esa voz como palabras, así que el corte de muletillas se prueba en los tests con
transcripciones simuladas.
