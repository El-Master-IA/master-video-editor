---
name: editor-perfil
description: "(Antigua; usa editor-brief) Guía para analizar videos de referencia y elegir proveedor de IA para música. Arma el perfil de edición de la persona ANTES de su primer video: brand kit, 1-2 videos de referencia (línea de edición y estructura), velocidad (p. ej. 1.2x), galerías de recursos conectadas y proveedor de IA para música (ElevenLabs, APIMart, OpenRouter o Magnific). Lo guarda en perfil/ y editor-express lo usa en cada video. Úsalo al instalar, si no existe perfil/perfil.json, o cuando digan \"cambia mi estilo\", \"nueva referencia\", \"otra marca\"."
---

# Perfil de edición

> **Ahora se usa el brief** (skill `editor-brief`, `perfil/brief.json`). Esta skill queda para dos cosas que el
> brief usa: analizar referencias (§3) y elegir proveedor de IA para música (§4). Si alguien pide su perfil,
> corre `editor-brief`.

Sin perfil no se edita: el perfil es lo que hace que el video salga con **su** marca y **su** ritmo, no con uno genérico. Todo queda en `perfil/` (no se sube a git). Si la persona maneja varias marcas: `perfil/<marca>/` y pregunta cuál usar en cada video.

## 1. Pídelo en UN solo mensaje
1. **Brand kit**: logo (PNG con fondo transparente si tiene), colores (hex), tipografías, y si tiene, manual de marca o link a su web/Instagram. Si no tiene, sácalo de su logo o perfil y confírmalo.
2. **1 o 2 videos de referencia** de cómo quiere que se vea la edición (suyos o de otra cuenta): archivo o link. Son para copiar el **ritmo y la estructura**, no el contenido.
3. **Velocidad**: ¿acelera sus videos? (ejemplo: 1.2x para que se sienta más dinámico). Por defecto 1.0. Recomienda 1.1–1.2 si habla pausado; nunca más de 1.3 (la voz suena artificial).
4. **Galerías de recursos**: cuáles quiere conectar (ver `editor-recursos-gratis`): Pexels, Pixabay, Freesound gratis; y si tiene cuenta paga (Envato, Storyblocks, Artlist) para descargas manuales.
5. **Música y extras con IA**: ¿quiere música creada a la medida (no de biblioteca) o efectos generados? Si sí, preséntale los 4 proveedores de la tabla del §4 y que elija uno.

## 2. Guardar el brand kit
- Archivos en `perfil/marca/` (logo, fuentes, manual).
- `perfil/perfil.json` (créalo o actualízalo):
```json
{
  "marca": {"nombre": "", "colores": {"primario": "#", "secundario": "#", "acento": "#", "texto": "#"},
            "tipografias": {"titulos": "", "texto": ""}, "logo": "perfil/marca/logo.png", "web": "", "redes": []},
  "referencias": ["perfil/referencias/ref1.mp4"],
  "edicion": {"velocidad": 1.0, "estilo_subtitulos": "hormozi", "color": "dopamine", "formato": "vertical 9:16 · Instagram + TikTok",
              "broll_por_minuto": 0, "musica": true, "volumen_musica": 0.18, "motion": [], "notas": ""},
  "galerias": {"pexels": false, "pixabay": false, "freesound": false, "openverse": true, "pagas": []},
  "ia_musica": {"proveedor": "ninguno", "conexion": "mcp|api", "notas": ""}
}
```

## 3. Analizar las referencias
Descárgalas a `perfil/referencias/` (si es un link de redes y la persona lo autoriza, con `yt-dlp`; si no, que la suba). Luego:
```
python -I tools/analizar_referencia.py perfil/referencias/ref1.mp4
```
Da cortes por minuto, duración promedio de plano, formato, volumen y una hoja de contacto (`*.ref.jpg`). **Mira la hoja** y escribe `perfil/linea-edicion.md` con:
- **Estructura**: gancho (qué pasa en los primeros 3 s), desarrollo, cierre/CTA, duración total.
- **Ritmo**: cortes por minuto, si hay zooms/punch-ins, pausas.
- **Subtítulos**: tamaño, colores, palabra por palabra o frase, emojis → elige el `estilo_subtitulos` más parecido (hormozi, beast, minimal, karaoke, bouncy).
- **B-roll**: cuánto y de qué tipo (stock, capturas, producto) → `broll_por_minuto`.
- **Color y look** → `color` (dopamine, cinematic, warm, cool, bw, none).
- **Música y SFX**: si hay, estilo y volumen.
- **Motion**: títulos, lower thirds, intro/cierre → lista en `edicion.motion`.
Si la referencia pone texto fuera de la zona segura común de Instagram + TikTok, copia el estilo pero no la posición: en este kit todo va dentro de la zona segura (`tools/zonas_seguras.json`).
Resume a la persona en 5 líneas lo que viste y confirma antes de guardar.

## 4. Proveedor de IA para música (si lo quiere)
Preséntale esta tabla, recomienda uno según su caso y, al que elija, dale los pasos exactos.

| Proveedor | Qué da para editar | Pros | Contras | Conexión |
|---|---|---|---|---|
| **ElevenLabs** | Música a medida (Eleven Music), efectos de sonido | Música entrenada con datos licenciados y pensada para uso comercial; muy buena calidad; el editor ya usa su clave para SFX | Plan de pago para uso comercial; solo audio | MCP oficial de ElevenLabs o `ELEVENLABS_API_KEY` en `app/.env` (elevenlabs.io → Profile → API Keys) |
| **APIMart** | Suno (canciones e instrumentales, stems), Flow Music, más 190 modelos con una sola clave | El más barato por canción (Suno ~0,05 USD); pago por uso sin suscripción; misma clave para video e imagen | Es un revendedor: revisa los términos de uso comercial del modelo que uses; soporte menos directo | Clave en `app/.env` como `APIMART_API_KEY` (apimart.ai → API Keys); Claude llama su API |
| **OpenRouter** | Lyria (Google) y otros modelos de audio, más todos los LLM con una clave | Una sola cuenta para muchos modelos; precios transparentes; sirve también para análisis con IA | Catálogo de música corto; generación de audio más técnica (streaming) | `OPENROUTER_API_KEY` en `app/.env` (openrouter.ai → Keys) |
| **Magnific** | Música y SFX generados, y además herramientas de video (upscale, color, reencuadre) | Ya es conector de Claude: cero código; créditos compartidos con imagen y video | Funciona por créditos; menos control fino de la música que un modelo dedicado | Claude → Configuración → Conectores → Magnific |

- Precios y catálogos cambian: confirma en la web del proveedor antes de recomendar uno por precio.
- La clave nunca se escribe en el chat de vuelta ni en git: solo en `app/.env` o en el conector.
- Guarda la elección en `perfil.json → ia_musica`. Prueba con una pieza corta (15 s) y que la persona la apruebe antes de usarla en un video.
- La música generada va a `recursos/musica/` con una nota en `atribucion.json` (`fuente: <proveedor>`, `licencia: según términos del proveedor`).

## 5. Cerrar
Dile a la persona en 4 líneas cómo quedó su perfil (marca, ritmo de referencia, velocidad, recursos y música) y que desde ahora cada video sale con eso. Puede cambiarlo cuando quiera pidiendo "actualiza mi perfil".
