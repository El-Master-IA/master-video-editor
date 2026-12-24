# Master Video Editor

**Le das a Claude tu video y te lo devuelve editado con tu marca y tu línea de edición:** sin silencios, muletillas
ni tropiezos, con subtítulos animados, b-roll y música gratis con licencia, color, y si quieres intro, nombre en
pantalla y cierre animados. Corre en tu computador. Todo es gratis por defecto.

Es el kit de edición de **El Master IA** para estudiantes y miembros del Club: un repositorio que Claude Code (o Codex) entiende de
punta a punta. Tú hablas en español; Claude instala, pregunta, edita y revisa.

---

## Qué hace

- **Brief inicial**: antes del primer video, Claude te hace preguntas de una en una (marca, @handle, logo,
  colores, tipografías de Google Fonts, qué tipo de videos haces, 1-2 referencias, velocidad, tono, subtítulos,
  música, motion, muletillas, cuánto quieres gastar) y lo guarda en `perfil/brief.json`.
- **Líneas de edición**: cada tipo de video tiene su receta (estructura, ritmo, subtítulos, b-roll, música,
  motion, formato y duración): reel hablado, UGC/testimonio, anuncio (gancho × cuerpo × CTA), tutorial con
  pantalla, noticia y clase o podcast. Ver [`lineas/`](lineas/README.md).
- **Corte fino**: silencios, respiraciones largas, muletillas (las de siempre y las tuyas), palabras repetidas,
  tropiezos ("respondes con he… respondes con hechos") y, si das el guion, lo que dijiste fuera de guion.
  Te deja un informe con cada corte.
- **Subtítulos** palabra por palabra con 14 plantillas (impacto, clásico, karaoke, neón, caja, marcador, rebote,
  máquina de escribir, MrBeast, minimal, cine, sombra 3D, glitch, burbuja), con tus colores y fuentes de Google
  Fonts incluidas. Con guion, los subtítulos quedan con el texto exacto.
- **Instagram y TikTok a la vez**: subtítulos, títulos y motion siempre dentro de la zona segura común.
- **B-roll y música** de galerías gratis con licencia comercial (Pexels, Pixabay, Openverse, Freesound), con los
  créditos listos para la descripción.
- **Motion graphics** con HyperFrames (por defecto) o, si lo eliges, Remotion: intro, lower third, cifra y CTA
  con tu marca.
- **Revisión antes de entregar**: volumen para redes, cuadros negros, zona segura, tropiezos que quedaron.
- **Interfaz web** local para ver el plan, cambiar clips y corregir subtítulos, o todo por chat.

## Requisitos

| Necesitas | Para qué | Costo |
|---|---|---|
| Claude Code (o Codex) | Corre todo y te guía | Tu plan |
| Python 3.10+ y FFmpeg | El motor del editor | Gratis (Claude los instala si faltan) |
| Node 22+ | Motion graphics con HyperFrames | Gratis, opcional |
| GPU NVIDIA | Transcribe más rápido | Opcional: sin GPU funciona en CPU |
| Espacio | ~3 GB (PyTorch, modelo de Whisper ~500 MB) | — |

## Instalación

1. Abre Claude Code en una conversación nueva.
2. Copia y pega el pedido **1 · Instalar** de [`PROMPT.md`](PROMPT.md).
3. Responde las preguntas. Claude clona el kit, instala todo, arma tu brief y edita tu primer video.

A mano, si prefieres:
```
git clone https://github.com/El-Master-IA/master-video-editor
cd master-video-editor
python -m venv app/.venv
app/.venv/bin/pip install -r app/requirements.txt        # Windows: app\.venv\Scripts\pip
cp app/.env.example app/.env                            # claves opcionales
python -I tools/doctor.py
python -I tools/servidor.py                              # http://127.0.0.1:8000
```
En Linux sin GPU puedes ahorrar ~2 GB instalando PyTorch para CPU:
`pip install --extra-index-url https://download.pytorch.org/whl/cpu -r app/requirements.txt`.

## Pon tu marca

Lo hace el brief inicial. Si quieres cambiarla después, pega el pedido **2** de [`PROMPT.md`](PROMPT.md): nombre, @, logo,
colores y tipografías quedan en `perfil/brief.json` y los usan los subtítulos, la intro, el nombre en pantalla y el cierre.
Ese archivo es tuyo: no se sube a git. Si también usas [Master Motion](https://github.com/El-Master-IA/master-motion), allá
puedes reutilizarlo con `node scripts/marca.mjs --desde <esta carpeta>/perfil/brief.json`.

## Uso

- **Por chat** (lo normal): los pedidos copiables de [`PROMPT.md`](PROMPT.md). Ejemplo:
  ```
  /editor-express
  Video: videos/mi-video.mp4
  Línea: reel-hablado
  ```
- **En la interfaz web**: `http://127.0.0.1:8000`, arrastras el video, revisas y exportas.
- **En la terminal**:
  ```
  python -I tools/editar.py videos/mi-video.mp4 --linea anuncio --guion guiones/anuncio.txt
  python -I tools/qa_video.py videos/editados/mi-video-editado.mp4 --original videos/mi-video.mp4
  python -I tools/motion_tarjeta.py cta --texto "Sígueme para más"
  ```

El video original nunca se toca: todo sale en `videos/editados/`.

## Costos

**Todo es gratis por defecto.** Sin ninguna clave de API el editor corta, subtitula, corrige color y pone música
gratis (modo sin LLM: el b-roll sale de palabras clave y las muletillas de una lista). Cada clave suma algo:

| Clave | Qué agrega | Costo |
|---|---|---|
| `GOOGLE_API_KEY` (Gemini) | Mira el video: b-roll mejor elegido, muletillas con contexto | Gratis con nivel gratuito; pago solo si activas facturación |
| `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `FREESOUND_API_KEY` | B-roll y efectos de galerías | Gratis |
| `OPENAI_API_KEY` | Transcripción en la nube (si tu PC es lento) | ~0,006 USD por minuto |
| `ELEVENLABS_API_KEY` | Efectos de sonido y música generados | Plan de pago de ElevenLabs |
| `FAL_KEY`, `REPLICATE_API_TOKEN` | B-roll generado con IA | Pago por uso (centavos a dólares por clip) |

Los proveedores de pago solo se usan si están en tu brief (`proveedores.permitidos`) y con un tope de gasto
mensual mayor que cero. Los precios de terceros cambian: Claude los confirma antes de usar uno.

## Licencias de terceros

- **Remotion** (motor opcional): gratis para personas y para empresas de **hasta 3 personas**; empresas más
  grandes necesitan una licencia de empresa de Remotion (remotion.pro). Por eso no viene activado: se instala
  solo si lo eliges en el brief (`cd remotion && npm install`).
- **HyperFrames** de HeyGen (Apache 2.0): motor de motion por defecto; se usa con `npx hyperframes` y sus skills
  se instalan desde su fuente (`npx skills add heygen-com/hyperframes`), no vienen copiadas. Sus composiciones
  usan **GSAP** (licencia estándar sin costo).
- **Fuentes**: Poppins, Anton, Bebas Neue y Archivo Black de Google Fonts, licencia **SIL Open Font License 1.1**
  (incluidas en `app/fuentes/` con su licencia). Se pueden usar en videos comerciales; no se venden solas.
  `tools/fuentes.py` baja otras familias de Google Fonts.
- **faster-whisper** (MIT), **Silero VAD** (MIT), **PyTorch** (BSD), **FastAPI** (MIT), **FFmpeg** (LGPL/GPL, se
  instala aparte).
- **Recursos**: Pexels y Pixabay (licencias propias, uso comercial sin atribución obligatoria), Openverse
  (CC0/CC BY: cuando es CC BY, el crédito va en la descripción) y Freesound (según cada sonido). Cada descarga
  deja su `recursos/*/atribucion.json`.
- El kit no trae música, voces, caras ni videos de nadie: tu material queda en `videos/`, `recursos/` y `perfil/`,
  que no se suben a git.

## Qué trae el kit

```
PROMPT.md          10 pedidos copiables (instalar, brief, línea, editar, QA, motion, recursos, proveedor, actualizar, doctor)
app/               el editor: FastAPI + FFmpeg + Whisper + Gemini (opcional) e interfaz web
  api/             corte fino, plantillas de subtítulos, brief, modo sin LLM, Remotion (opcional)
  fuentes/         fuentes de Google (OFL) para subtítulos y motion
lineas/            una guía por línea de edición + criterio editorial + valores por defecto
perfil/            tu brief (no se sube) · brief.ejemplo.json · brief.schema.json
marca/ejemplo/     marca genérica para probar el motion
remotion/          plantillas de Remotion (opcional): intro, lower third, cifra, cita, transición, CTA
tools/             doctor · servidor · editar · brief · fuentes · qa_audio · qa_video · motion_tarjeta ·
                   pegar_motion · recursos · analizar_referencia · sync_codex
tests/             pytest con clips sintéticos (sin llaves de API)
.claude/           skills: editor-instalar · editor-brief · editor-perfil · editor-express · editor-recursos-gratis
                   · editor-motion; agentes editor-qa y editor-motion
.agents/ .codex/   la misma versión para Codex
docs/evidencia/    salidas de las pruebas en limpio
```

## Si algo falla

Pega el pedido **10 · Algo falla** de [`PROMPT.md`](PROMPT.md), o:

| Ves esto | Pídele a Claude |
|---|---|
| "El editor no está corriendo" | `arranca el editor` |
| Falta algo | `revisa todo con tools/doctor.py` |
| Transcribe lento | `usa el modelo base de Whisper` o `transcribe con OpenAI` |
| Sin b-roll | `conecta Pexels y Pixabay` (gratis) |
| No se parece a mi referencia | `actualiza mi brief con esta referencia: <link>` |
| Un subtítulo está mal | `corrige el subtítulo "<palabra>"` o pásale el guion |
| Quedó un tropiezo | `revisa la voz del video con qa_audio` |
| HyperFrames no arranca | `revisa Node con npx hyperframes doctor` (Node 22+) |

## Créditos

Hecho por **El Master IA**. Las plantillas de subtítulos y el corte fino vienen de las herramientas internas
con las que El Master IA edita su contenido, pasadas a un kit genérico. HyperFrames es de HeyGen; Remotion es de
Remotion AG; las fuentes son de sus autores en Google Fonts.

Licencia MIT ([`LICENSE`](LICENSE)).
