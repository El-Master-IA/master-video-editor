---
name: editor-brief
description: "Arma o actualiza el brief inicial de la persona (perfil/brief.json) conversando, UNA pregunta a la vez: marca, @handle, logo, colores, tipografías de Google Fonts, líneas de edición con red y formato, 1-2 referencias por línea, velocidad, tono, subtítulos, look de color, música, SFX, motion, idioma y muletillas propias, proveedores de pago y tope de gasto, motor de motion (HyperFrames o Remotion). Úsalo al instalar, si no existe perfil/brief.json, o cuando digan \"arma mi brief\", \"actualiza mi brief\", \"agrega una línea\", \"cambia mi estilo\"."
---

# Brief inicial

El brief es lo que hace que cada video salga con **su** marca y **su** línea de edición. Vive en
`perfil/brief.json` (no se sube a git), sigue el esquema `perfil/brief.schema.json` y el ejemplo completo es
`perfil/brief.ejemplo.json`. `tools/editar.py` y `/editor-express` lo leen solos.

## Cómo preguntar
- **Una pregunta por mensaje**, en palabras simples, con la opción por defecto entre paréntesis para que la
  persona pueda responder "sí" o "la de siempre". Nunca un formulario largo.
- Si ya existe `perfil/brief.json`, léelo primero y pregunta solo lo que falte o lo que quiere cambiar.
- Si la persona manda su web, Instagram o logo, saca de ahí colores y nombre y **confírmalos** en una pregunta.
- Lo que no sepa, queda con el valor por defecto. No inventes datos de la marca.

## Orden de las preguntas
1. Nombre de la marca o de la persona.
2. @handle principal (lo usa el CTA y el motion).
3. Logo: ruta o archivo arrastrado → cópialo a `perfil/marca/logo.png` (mejor PNG con transparencia). Puede no tener.
4. Colores: primario, acento (el de la palabra activa y los CTA) y fondo, en hex. Si no los sabe, propón 2-3
   combinaciones sacadas de su logo o web y que elija.
5. Tipografías de Google Fonts: una para títulos (por defecto Anton) y una para texto (por defecto Poppins).
   Luego descárgalas: `python -I tools/fuentes.py "<Familia>"` (OFL; quedan en `app/fuentes/`).
6. Líneas de edición: muestra la tabla de `lineas/README.md` y que elija 1-3. Para cada una: red(es) y formato
   (9:16 o 16:9).
7. Referencias: 1-2 videos o links **por línea** de cómo quiere que se vea. Guárdalas en
   `perfil/referencias/<linea>-N.mp4` y analízalas con `python -I tools/analizar_referencia.py <video>`; resume en
   3 líneas lo que viste (cortes por minuto, subtítulos, b-roll, música) y ajusta `ajustes` de esa línea.
8. Velocidad (1.0; recomienda 1.1-1.2 si habla pausado; nunca más de 1.3).
9. Tono: energético, educativo, elegante, divertido, cercano o serio.
10. Estilo de subtítulo: muestra `GET /plantillas` o la lista de `app/api/subtitulos/catalogo.json` (14 dibujables)
    y recomienda según la línea. Pregunta si la palabra activa va con su color de acento (sí por defecto).
11. Look de color: dopamine, cinematic, warm, cool, bw o ninguno.
12. Música: ¿sí o no?, estilo (lofi, upbeat, piano, corporativo…) y fuente: **gratis** por defecto (Openverse,
    Pixabay, Freesound con licencia comercial) o IA (solo si permite un proveedor de pago, paso 16).
13. Efectos de sonido (SFX): sí o no (no por defecto: los automáticos necesitan ElevenLabs).
14. Motion: intro, lower third, CTA y texto en pantalla (sí/no cada uno) y el texto del CTA ("Sígueme para más").
15. Idioma de los videos (es) y muletillas propias: las palabras que repite y quiere que se corten siempre
    ("o sea", "bueno", "tipo", "¿sí?"). Las dudosas no se cortan si no están aquí.
16. Proveedores de pago permitidos (ninguno por defecto) y tope de gasto mensual en USD (0 = todo gratis).
    Explica en una línea qué cuesta cada uno (README → Costos). Sin tope > 0 no se permite ninguno.
17. Motor de motion: **hyperframes** (por defecto, Apache 2.0, gratis) o **remotion** (opcional; gratis para
    personas y empresas de hasta 3 personas, más grandes necesitan licencia de empresa de Remotion).

## Guardar y validar
Escribe `perfil/brief.json` con la forma del ejemplo y valida:
```
app/.venv/bin/python -I tools/brief.py validar          (Windows: app\.venv\Scripts\python)
app/.venv/bin/python -I tools/brief.py parametros --linea <id>
```
Si falla, corrige y vuelve a validar (el mensaje dice qué campo). Muéstrale a la persona en 5 líneas cómo quedó:
marca, líneas, subtítulos, música, motion y gasto.

## Agregar una línea
Si pide una línea que no existe: copia la guía más parecida a `lineas/<id>.md`, ajústala (estructura, ritmo,
subtítulo, b-roll, música, motion, formato, duración, errores a evitar), agrega su entrada en
`lineas/lineas.json`, súmala al brief y valida.

## Reglas
- Claves de API nunca en el brief: van en `app/.env`.
- Logos y referencias son de la persona o con su permiso; las referencias solo se usan para medir estilo.
- El brief anterior se guarda como `perfil/brief.anterior.json` antes de sobrescribirlo.
