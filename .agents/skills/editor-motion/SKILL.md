---
name: editor-motion
description: "Agrega motion graphics profesionales al video editado con HyperFrames (HeyGen, gratis y local; motor por defecto) o Remotion (opcional, si el brief lo elige): intro con logo o nombre, títulos animados, nombre en pantalla (lower third), cifras, llamada a la acción y cierre. Los renderiza y los pega al video con tools/pegar_motion.py. Úsalo cuando pidan \"ponle una intro\", \"un título animado\", \"el nombre abajo\", \"un cierre con mi logo\" o motion graphics."
---

# Motion graphics con HyperFrames

HyperFrames convierte composiciones HTML + GSAP en video, en tu computador y sin costo. Requiere **Node 22+** y FFmpeg.

## 1. Instalar (una vez)
```
npx skills add heygen-com/hyperframes --all
npx hyperframes doctor
```
Esto instala las skills oficiales de HeyGen (`hyperframes`, `hyperframes-core`, `-animation`, `-creative`, `-keyframes`, `-registry`, `-cli`…) junto a las de este kit. Licencia Apache 2.0 de HeyGen: no se copian a este repo, se instalan desde su fuente.
**Desde aquí, para escribir cualquier composición, sigue la skill `hyperframes`** (es el punto de entrada obligatorio: elige el workflow `motion-graphics` y aplica sus reglas de determinismo). Esta skill solo dice qué piezas hacer y cómo pegarlas al video.

## 1b. Tarjetas listas con la marca del brief (lo más rápido)
```
python -I tools/motion_tarjeta.py intro --texto "<título>"
python -I tools/motion_tarjeta.py lower_third --texto "<Nombre>" --detalle "<cargo>"
python -I tools/motion_tarjeta.py cifra --texto "3x" --detalle "<qué mide>"
python -I tools/motion_tarjeta.py cta                      # usa el CTA y el @handle del brief
```
Toma colores, tipografías (de `app/fuentes/`; baja otras con `tools/fuentes.py`) y @handle del brief, respeta la
zona segura y usa el motor del brief (`motor_motion`). Con `--solo-proyecto` deja el proyecto HyperFrames en
`motion/<pieza>/` para ajustarlo siguiendo la skill `hyperframes` antes de renderizar.

**Remotion (opcional):** solo si el brief dice `"motor_motion": "remotion"`. Instala una vez con
`cd remotion && npm install` después de avisar la licencia: gratis para personas y empresas de hasta 3 personas;
más grandes necesitan licencia de empresa de Remotion. Plantillas en `remotion/src/compositions/` (intro, lower
third, cifra, cita, transición, CTA), parametrizadas por la marca (`marca/ejemplo/brand.json` es la de prueba).

## 2. Qué piezas hacer
Lee la resolución y fps del video editado (`python -I tools/qa_video.py <video>`) y renderiza **todo a esa misma resolución**.

| Pieza | Duración | Formato de render | Cómo se pega |
|---|---|---|---|
| Intro (logo/nombre/tema) | 1,5–3 s | `--format mp4` (pantalla completa) | `--intro` |
| Título o idea clave | 2–3 s | `--format webm` (fondo transparente) | `--overlay archivo.webm@segundo` |
| Nombre en pantalla (lower third) | 3–4 s | `--format webm` | `--overlay …@segundo` |
| Cifra / dato | 2–3 s | `--format webm` | `--overlay …@segundo` |
| Cierre / CTA ("sígueme", web) | 2–4 s | `--format mp4` | `--cierre` |

- **Zona segura Instagram + TikTok** (`tools/zonas_seguras.json`): todo texto, logo y elemento clave dentro de x 60-918, y 230-1152 (en 1080x1920). Títulos en el tercio superior (y 230-700); lower thirds justo encima de los subtítulos o arriba, nunca abajo de 1152; logo arriba a la izquierda dentro de la zona. En la intro y el cierre a pantalla completa aplica lo mismo.
- Para elegir el segundo de cada overlay, mira la transcripción (subtítulos en la interfaz web o el tiempo en que se dice la frase) y evita taparlos: los overlays van en el tercio superior; los subtítulos ya ocupan el centro-bajo.
- Colores y tipografía: los de la marca de la persona (pregúntalos o sácalos de su logo). Sin marca: fondo oscuro, un acento, una sola tipografía sans.
- Máximo 3–4 piezas por minuto de video: el motion acompaña, no compite con quien habla.

## 3. Proyecto y render
```
npx hyperframes init motion/<slug>
# escribe las composiciones siguiendo la skill hyperframes (una por pieza)
npx hyperframes lint
npx hyperframes check --snapshots           # mira los cuadros antes de renderizar
npx hyperframes render --format mp4  --output motion/<slug>/intro.mp4
npx hyperframes render --format webm --output motion/<slug>/titulo.webm
```
Si una pieza tiene varias composiciones, usa los flags de composición que indique `hyperframes-cli`.
Antes de agregar algo hecho a mano, busca en el registro: `npx hyperframes catalog --query "lower third"` y `npx hyperframes add <nombre>`.

## 4. Pegar al video
```
python -I tools/pegar_motion.py videos/editados/<video>.mp4 --intro motion/<slug>/intro.mp4 \
  --overlay motion/<slug>/titulo.webm@2.5 --overlay motion/<slug>/nombre.webm@6 --cierre motion/<slug>/cierre.mp4
python -I tools/qa_video.py videos/editados/<video>-motion.mp4
```
Mira la hoja de contacto (trae la zona segura dibujada): todo el motion dentro del recuadro verde, nada tapa la cara ni los subtítulos, textos sin errores, transparencia correcta (sin recuadro negro).

## Reglas
- Todo local y gratis: no uses la nube ni Lambda de HyperFrames sin OK (cuestan).
- Logos y marcas: solo los de la persona o con su permiso.
- Si Node < 22 o `npx` falla, sigue sin motion y avísalo: el video editado ya está listo.
