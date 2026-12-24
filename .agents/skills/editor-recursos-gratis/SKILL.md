---
name: editor-recursos-gratis
description: "Conecta y usa galerías GRATIS de recursos para editar: b-roll y fotos (Pexels, Pixabay), música y efectos de sonido (Openverse, Freesound), con licencia y atribución guardadas. Úsalo cuando alguien pida \"busca b-roll de…\", \"ponle música\", \"necesito un whoosh\", \"conecta Pexels\" o quiera saber de dónde sale el material."
---

# Recursos gratis para tus videos

Script: `tools/recursos.py` (solo librería estándar). Las claves viven en `app/.env`; el editor usa las mismas para su b-roll automático.

## 1. Conectar las galerías (una vez, todas gratis)
| Galería | Qué trae | Clave en `app/.env` | Dónde se saca |
|---|---|---|---|
| **Pexels** | Video y fotos de stock HD/4K, vertical y horizontal | `PEXELS_API_KEY` | pexels.com/api → "Your API Key" (cuenta gratis, aprobación inmediata) |
| **Pixabay** | Video, fotos e ilustraciones | `PIXABAY_API_KEY` | pixabay.com/api/docs (inicia sesión; la clave aparece en la página) |
| **Freesound** | Efectos de sonido y ambientes | `FREESOUND_API_KEY` | freesound.org/apiv2/apply → "Client secret/Api key" |
| **Openverse** | Música (Jamendo, ccMixter, Wikimedia) y SFX con licencia CC | no necesita | — |

Pídele a la persona las claves que falten en un solo mensaje, o que las pegue ella en `app/.env`. Luego `python -I tools/doctor.py`. Si el servidor estaba corriendo, reinícialo para que el editor tome las claves nuevas.

## 2. Buscar y descargar
```
python -I tools/recursos.py "<búsqueda en inglés>" --tipo video|foto|musica|sfx [--vertical] [--descargar N]
```
- Busca **en inglés** (los catálogos están en inglés): "coffee shop", "city night timelapse", "whoosh transition", "upbeat corporate".
- `--vertical` para reels/TikTok. Para música, pide duración ≥ a la del video (si es más corta, `tools/editar.py --musica` la repite en loop).
- Sin `--descargar` solo lista. Muestra los candidatos a la persona (título, autor, licencia, duración) y descarga los que elija.
- Quedan en `recursos/<tipo>/` con `atribucion.json`.

## 3. Licencias (no negociable)
- Por defecto el script **solo trae licencias de uso comercial y que permiten editar**: Pexels License, Pixabay Content License, CC0 y CC BY / BY-SA. `--todas-licencias` incluye NC/ND: úsalo solo para pruebas personales y avísalo.
- **CC BY / BY-SA**: hay que dar crédito. Entrega el texto listo para la descripción, sacado de `atribucion.json`: `Música: "<título>" de <autor> (<licencia>) – <página>`.
- No uses música de artistas conocidos, de YouTube sin licencia ni de "bancos gratis" que no estén aquí: el video puede perder el audio o la cuenta recibir un strike.
- Mixkit y Coverr son gratis pero no tienen API ni permiten redistribuir: si la persona descarga a mano desde ahí, que lo guarde en `recursos/` y anote la fuente.

## 4. Usarlos en la edición
- Música → `python -I tools/editar.py videos/<archivo> --musica recursos/musica/<archivo>` (baja sola cuando hay voz).
- B-roll extra o un clip específico → la interfaz web (`http://127.0.0.1:8000`) permite cambiar clips antes de exportar.
- SFX → la interfaz web, o pídeselos al editor (si hay `ELEVENLABS_API_KEY` los genera solo).

## Galerías pagas (aún no conectadas)
Storyblocks, Envato Elements, Artlist y Artgrid no tienen API abierta para esto o la cobran aparte. Si la persona tiene cuenta, que descargue a mano a `recursos/<tipo>/` y lo use igual que lo gratis.
