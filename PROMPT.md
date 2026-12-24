# Pedidos para copiar y pegar · Master Video Editor

Copia el bloque que necesites y pégalo en **Claude Code** (abierto en la carpeta del kit, salvo el 1).
Cambia solo lo que está entre `< >`. Claude pregunta lo que falte, de a una cosa.

## 1 · Instalar
```
Instala el kit "Master Video Editor": https://github.com/El-Master-IA/master-video-editor
Clónalo en una carpeta "master-video-editor" (dentro de Documentos si estoy en mi carpeta de inicio) y trabaja
desde ahí; si ya existe, actualízalo con git pull. Sigue la skill editor-instalar: revisa Python, FFmpeg y Node,
pídeme permiso antes de instalar algo, crea app/.venv y deja el editor corriendo. Las claves son opcionales:
explícame qué agrega cada una y si cuesta. Después corre editor-brief. Háblame en español y simple.
```

## 2 · Arma o actualiza mi brief
```
Corre la skill editor-brief: arma (o actualiza) mi brief con una pregunta a la vez.
```

## 3 · Agrega una línea de edición
```
Agrega a mi brief la línea de edición <reel-hablado | ugc-testimonio | anuncio | tutorial-pantalla | noticia |
clase-podcast | una nueva: descríbela>. Pregúntame red, formato y 1-2 referencias, y valida el brief.
```

## 4 · Edita este video (express)
```
/editor-express
Video: <ruta o lo arrastro aquí>
Línea: <la de mi brief | reel-hablado | ugc-testimonio | anuncio | tutorial-pantalla | noticia | clase-podcast>
Guion: <no | ruta del guion>
Música: <la del brief | no | estilo ____>
Motion: <el del brief | no | intro | lower third | CTA>
```

## 5 · Revisa este video (QA)
```
Revisa <ruta del video editado> con el agente editor-qa (técnica, zona segura, subtítulos, b-roll) y con
tools/qa_audio.py --final (tropiezos y muletillas que quedaron). Dime OK o NO OK y arregla lo que puedas.
```

## 6 · Ponle intro o CTA (motion)
```
Ponle a <ruta del video editado> <intro | lower third con "<nombre>" | cifra "<dato>" | CTA "<texto>">
con mi marca. Usa la skill editor-motion (motor del brief) y pégalo al video.
```

## 7 · Busca música o b-roll
```
Busca <música estilo ____ | b-roll de ____> gratis con licencia comercial (skill editor-recursos-gratis).
Muéstrame 3 opciones con su licencia y los créditos que debo poner.
```

## 8 · Conecta un proveedor
```
Quiero conectar <Gemini | Pexels | Pixabay | Freesound | OpenAI | ElevenLabs | fal.ai | Replicate>.
Dime qué agrega, cuánto cuesta y dónde saco la clave. La pego yo en app/.env. Si es de pago, súmalo a mi brief
con un tope de gasto de <USD por mes>.
```

## 9 · Actualiza el kit
```
Actualiza el kit: git pull, reinstala dependencias si cambió app/requirements.txt, corre tools/doctor.py y
valida mi brief (tools/brief.py validar). Dime qué cambió en una lista corta.
```

## 10 · Algo falla (doctor)
```
Algo falla: <qué pasó o pega el error>. Corre python -I tools/doctor.py, lee el error, arréglalo y dime en una
línea qué era. Si es una clave o un programa que falta, pídeme permiso antes de instalar.
```
