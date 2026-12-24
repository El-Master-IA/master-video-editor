# Criterio editorial (todas las líneas)

Criterio para proponer y revisar una edición de video hablado. Los tiempos que propongas van en segundos de la
línea de tiempo **actual** (después de cortes y velocidad), nunca del original. No inventes transcripción,
silencios ni duración: usa los datos que da el editor (`/qa-corte/<job>`, subtítulos, `qa_video.py`).

## 1. Ritmo y retención
- **Gancho en los primeros 3 s**: no lo recortes, no lo tapes con b-roll ni pongas música fuerte encima. Un
  zoom o texto en el gancho, sutil y reforzando la frase.
- **Corta lo que no aporta**: silencios largos, muletillas, repeticiones, tropiezos, respiraciones largas.
  Regla: si al quitarlo no se nota que faltó algo, se quita.
- **Cambio visual** (zoom, corte, texto o b-roll) cada 2-4 s en el centro de un video de 15-60 s; en videos
  largos se relaja, pero nunca más de 6-8 s sin ningún cambio (salvo clase o podcast, ver su guía).
- **CTA al final**: si el discurso cierra con una invitación (seguir, comprar, comentar, guardar), refuérzala
  con texto en pantalla y, si aplica, un remate de música o efecto.

## 2. Zooms
- Para puntuar frases clave (una cifra, la promesa, el giro, el remate), nunca en cada frase.
- Máximo uno cada 3-6 s en tramos densos y nunca dos seguidos sin una frase a escala normal entre medio.
- Escala 1.05-1.25; más de 1.3 solo en un remate puntual. Transición 0.3-1.5 s, sostenido mientras dura la frase.

## 3. Subtítulos
- Siempre activos, legibles y dentro de la zona segura (`tools/zonas_seguras.json`).
- Plantilla según el tono: `impacto` venta o autoridad; `clasico` testimonio calmado o educativo; `karaoke`
  ritmo marcado; `neon` o `rebote` contenido lúdico; `caja` o `marcador` cuando el fondo está cargado.
- Una sola plantilla por video salvo que la persona pida otra cosa.

## 4. B-roll y pantalla dividida
- Solo si refuerza lo que se dice (un lugar, un objeto, un resultado, un proceso). Decorativo resta.
- Nunca sobre el gancho ni sobre el CTA final (salvo que sea el remate visual del CTA). Clips de 2-4 s.
- Pantalla dividida solo si dos cosas deben verse a la vez (antes y después, reacción y contenido).

## 5. Música y efectos
- Música de fondo 18-24 dB por debajo de la voz (volumen 0.06-0.20 con la voz en 1.0). Sube solo donde no
  hay voz y baja en cuanto vuelve a hablar (el editor hace ducking).
- El estilo según el tono real del video, no por costumbre.
- Efectos en golpes de énfasis, cambios de bloque o remates; nunca uno cada pocos segundos ni tapando la voz.

## 6. Transiciones y velocidad
- Corte seco por defecto. Fundido, deslizar o zoom solo entre bloques claramente distintos, 0.2-0.5 s.
- Velocidad: la del brief para todo el video (1.0-1.2); acelerar o ralentizar un tramo solo si aporta.

## 7. Textos y gráficos
- Para la cifra clave, el titular, una palabra a remarcar o el CTA. No repitas lo que ya dicen los subtítulos.
- Máximo 5-7 palabras, 1.5-3 s, en el tercio medio o superior, nunca sobre los subtítulos.

## 8. Color
- Solo si hace falta (balance muy desviado, muy oscuro o plano) o si el brief trae un look. Debe seguir
  pareciendo un video real.

## 9. Qué no hacer
- Recortar el gancho, la respiración de una frase importante o el remate de un chiste o CTA.
- Zoom en cada frase o zooms agresivos repetidos.
- Música por encima de la voz o al mismo volumen en tramos hablados.
- B-roll "para llenar" sin relación con lo que se dice.
- Cambiar de plantilla de subtítulos dentro del mismo video.
- Tiempos que se salen del video o que se pisan sin sentido (dos zooms encima, un corte dentro de otro).
- Proponer una edición completa cuando pidieron un ajuste puntual, y viceversa.
