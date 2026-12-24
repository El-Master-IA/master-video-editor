---
name: editor-express
description: "Edita profesionalmente el video que sube la persona con su brief y la línea de edición elegida (reel hablado, UGC, anuncio, tutorial, noticia, clase/podcast): quita silencios, muletillas y tropiezos, pone subtítulos animados, b-roll de galerías gratis, efectos de sonido, color y música de fondo con ducking, y entrega un MP4 revisado. Opcional: intro, títulos y cierre animados con HyperFrames. Úsalo cuando alguien diga \"edítame este video\", \"déjalo profesional\", \"hazlo reel\" o /editor-express."
---

# Editor express · tu video editado en minutos

Guía para personas: [`README.md`](../../../README.md). Si el servidor no responde o falta algo → corre primero **`editor-instalar`**.

**Zona segura Instagram + TikTok (siempre):** un mismo video tiene que servir en las dos apps. Subtítulos, títulos, logos y caras van dentro de la zona segura común de `tools/zonas_seguras.json` (en 1080x1920: x 60-918, y 230-1152). La banda 1152-1459 (comentarios) solo lleva imagen; arriba de 230, a la derecha de 918 y abajo de 1459 no va nada importante. El editor ya pone los subtítulos ahí en videos verticales y `tools/qa_video.py` dibuja la zona en la hoja de contacto.

## 0. Brief primero
Si no existe `perfil/brief.json` → corre **`editor-brief`** antes de editar (marca, líneas, referencias, subtítulos,
música, motion, muletillas, gasto). Si solo existe el perfil antiguo `perfil/perfil.json`, se puede editar, pero
ofrece armar el brief. Lee el brief y la guía de la línea (`lineas/<linea>.md`) más `lineas/criterio-editorial.md`:
de ahí salen estructura, ritmo, plantilla de subtítulos, color, velocidad, música, b-roll y motion.
`python -I tools/brief.py parametros --linea <id>` muestra lo que se va a usar.

## 1. Entrada (lo que falte, una pregunta a la vez)
El pedido trae estos campos (PROMPT.md, pedido 4); lo que no diga sale del brief:
- **Video**: ruta o archivo arrastrado. Cópialo a `videos/` (el original no se toca nunca).
- **Línea**: una de `lineas/lineas.json` (si no la dice, la `linea_por_defecto` del brief). Si pide una línea que
  no está en su brief, úsala igual con sus valores por defecto y ofrece agregarla (pedido 3).
- **Guion** (opcional): texto de lo que debía decir. Con guion, los subtítulos salen con el texto exacto y el
  informe marca lo dicho fuera de guion (`--cortar-fuera-de-guion` solo si la persona lo pide).
- **Música** y **Motion**: los del brief salvo que diga otra cosa.

## 2. Recursos (música o b-roll extra)
```
python -I tools/recursos.py "<búsqueda>" --tipo musica --descargar 3
```
Si el perfil tiene proveedor de IA para música (`ia_musica`), puedes generar una pista a la medida en vez de buscarla (ver `editor-perfil` §4); confirma el costo antes.
Escucha no puedes: elige por título, duración (≥ duración del video o que haga loop) y licencia. Muéstrale a la persona los 3 candidatos y que elija. Detalle en la skill **`editor-recursos-gratis`**.

## 3. Editar
```
python -I tools/editar.py videos/<archivo> --linea <id> [--guion guiones/<archivo>.txt] [--musica recursos/musica/<archivo>]
```
Sin más flags usa el brief y la línea (plantilla, colores y fuente de subtítulos, color, velocidad, volumen de
música, muletillas propias, SFX y b-roll). Flags para cambiar algo puntual: `--estilo`, `--color`, `--velocidad`,
`--sin-broll`, `--sin-sfx`, `--volumen-musica`. Sin `GOOGLE_API_KEY` corre en **modo sin LLM** (reglas en vez de
Gemini; dilo en una línea). `--sin-llm` lo fuerza.
El editor transcribe con Whisper en el computador, corta silencios, muletillas, repeticiones y tropiezos (corte
fino), genera subtítulos, busca b-roll y exporta en una sola pasada de FFmpeg. Deja junto al video
`<nombre>-editado.qa-corte.md` con cada corte.
Avísale a la persona en una línea cuando empiece cada paso (1/4…4/4). Un video de 1 minuto toma 2-5 minutos.

## 4. Motion (si lo pidió o el perfil lo trae)
Corre la skill **`editor-motion`** con la marca del brief (colores, tipografías, logo, CTA) para crear intro, lower
third, cifra o cierre con el motor del brief (HyperFrames por defecto, Remotion si lo eligió) y pegarlos al video.

## 5. Revisar antes de entregar
```
python -I tools/qa_video.py videos/editados/<archivo> --original videos/<archivo>
```
- Mira la hoja de contacto `*.qa.jpg`: subtítulos, títulos y caras dentro del recuadro verde (zona segura IG + TikTok), nada de texto en la franja naranja ni en lo rojo, subtítulos legibles, b-roll coherente con lo que se dice, nada negro ni encimado.
- Si dice REVISAR: arregla y vuelve a exportar (ver tabla). No digas "listo" con problemas abiertos.
- Compara con la línea y sus referencias: duración dentro del rango de la línea, ritmo
  (`python -I tools/analizar_referencia.py <editado>` vs. `perfil/referencias/*.ref.json`), estilo y estructura.
- Voz: `app/.venv/bin/python -I tools/qa_audio.py videos/editados/<archivo> --final` debe dar 0 tropiezos; si no,
  vuelve a editar (o corta a mano en la interfaz web).
- Para revisar a detalle, usa el agente **`editor-qa`**.

| Problema | Arreglo |
|---|---|
| b-roll que no tiene que ver | Vuelve a editar con `--sin-broll`, o cambia clips en la interfaz web |
| Subtítulo mal escrito | Interfaz web → pestaña de subtítulos (corrige y re-exporta), o `POST /correct-subtitles/<job_id>` |
| Volumen bajo/alto | Volumen de música `--volumen-musica 0.12` (más bajo) o `0.25` |
| Cortes muy agresivos | Usa la interfaz web: ahí se ve y ajusta cada corte antes de exportar |
| Sin b-roll | Faltan `PEXELS_API_KEY`/`PIXABAY_API_KEY` (gratis) |

## 6. Entrega
Dile dónde quedó el MP4, cuánto duraba antes y después, qué se hizo y los créditos a dar en la descripción si alguna pieza es CC BY (`recursos/*/atribucion.json`).

## Reglas
- Zona segura Instagram + TikTok en todo video vertical (ver arriba). Si algo importante cae fuera, no se entrega.
- El original no se modifica ni se borra. Todo sale a `videos/editados/`.
- Solo recursos con licencia de uso comercial (el buscador ya filtra). Si son CC BY, dilo y entrega el texto de crédito.
- No publiques en redes ni subas el video a ningún servicio sin OK de la persona (Whisper y Gemini sí lo reciben para analizarlo: avísalo la primera vez).
- Sin voz en off ni voces clonadas en este kit.
