# Líneas de edición

Una **línea** es un tipo de video con su propia receta: estructura, ritmo, subtítulos, b-roll, música, motion,
formato y duración. La persona elige sus líneas en el brief (`perfil/brief.json`, skill `editor-brief`) y cada
pedido de edición dice cuál usar (`Línea:` en `/editor-express`, o `--linea` en `tools/editar.py`).

| Línea | Formato | Duración | Subtítulos | Guía |
|---|---|---|---|---|
| Reel hablado | 9:16 | 20-60 s | impacto | [reel-hablado.md](reel-hablado.md) |
| UGC / testimonio | 9:16 | 15-45 s | clasico | [ugc-testimonio.md](ugc-testimonio.md) |
| Anuncio (gancho × cuerpo × CTA) | 9:16 | 15-30 s | caja | [anuncio.md](anuncio.md) |
| Tutorial con pantalla | 16:9 | 2-15 min | minimal | [tutorial-pantalla.md](tutorial-pantalla.md) |
| Noticia | 9:16 | 30-90 s | clasico | [noticia.md](noticia.md) |
| Clase o podcast | 16:9 | 10-90 min | cine | [clase-podcast.md](clase-podcast.md) |

- Los valores por defecto que usa el editor están en [`lineas.json`](lineas.json); el brief los ajusta por línea.
- El criterio común a todas (cortes, zooms, b-roll, música, textos, qué no hacer) está en
  [`criterio-editorial.md`](criterio-editorial.md). Léelo antes de proponer una edición.
- **Agregar una línea:** copia la guía más parecida a `lineas/<id>.md`, agrega su entrada en `lineas.json`
  (mismos campos), súmala al brief de la persona y corre `python -I tools/brief.py validar`.
