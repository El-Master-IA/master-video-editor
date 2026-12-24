/**
 * Marca para las plantillas: la que llega por props (desde el brief) o, si no llega, la de ejemplo.
 * Cambiar la marca cambia colores, tipografías y @handle sin tocar el layout.
 */
import ejemplo from "../../../marca/ejemplo/brand.json";
import type { Marca } from "./types";

export interface NormalizedBrand {
  name: string;
  handle: string;
  background: string;
  primary: string;
  secondary: string;
  text: string;
  fontDisplay: string;
  fontSans: string;
}

export function getBrand(marca?: Marca): NormalizedBrand {
  const m = (marca ?? (ejemplo as unknown as Marca)) as Marca;
  return {
    name: m.nombre,
    handle: m.handle ?? "",
    background: m.colores.fondo,
    primary: m.colores.primario,
    secondary: m.colores.secundario,
    text: m.colores.texto,
    fontDisplay: m.tipografias.titulos,
    fontSans: m.tipografias.texto,
  };
}
