import { useEffect, useState } from "react";
import { continueRender, delayRender, staticFile } from "remotion";
import type { Fuente } from "./types";

/** Carga las fuentes de la marca (copiadas a public/fuentes por api/remotion_service.py) antes de dibujar. */
export function useFuentes(fuentes?: Fuente[]) {
  const [handle] = useState(() => delayRender("Cargando fuentes de la marca"));
  useEffect(() => {
    const lista = fuentes ?? [];
    Promise.all(
      lista.map((f) => {
        const face = new FontFace(f.familia, `url(${staticFile(`fuentes/${f.archivo}`)})`);
        return face.load().then((cargada) => {
          (document.fonts as unknown as { add: (f: FontFace) => void }).add(cargada);
        });
      })
    )
      .catch((e) => console.warn("[fuentes] no se pudo cargar una fuente", e))
      .finally(() => continueRender(handle));
  }, [fuentes, handle]);
}
