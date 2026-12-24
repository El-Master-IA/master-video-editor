import { z } from "zod";

/** Marca ya normalizada: la arma api/remotion_service.py desde el brief o desde marca/<slug>/brand.json. */
export const marcaSchema = z.object({
  nombre: z.string(),
  handle: z.string().nullable().optional(),
  colores: z.object({
    fondo: z.string(),
    primario: z.string(),
    secundario: z.string(),
    texto: z.string(),
  }),
  tipografias: z.object({ titulos: z.string(), texto: z.string() }),
});

export const fuenteSchema = z.object({ familia: z.string(), archivo: z.string() });

/** Props comunes a las 6 plantillas. Cada una extiende este esquema con sus textos. */
export const baseGraphicSchema = z.object({
  marca: marcaSchema.optional(),
  fuentes: z.array(fuenteSchema).optional(),
  durationInFrames: z.number().optional(),
  /** Resolución del video al que se pega la pieza (por defecto 1080x1920). */
  ancho: z.number().optional(),
  alto: z.number().optional(),
  /** Logo en data URI (base64) o null. */
  logoDataUri: z.string().nullable().optional(),
});

export type Marca = z.infer<typeof marcaSchema>;
export type Fuente = z.infer<typeof fuenteSchema>;
export type BaseGraphicProps = z.infer<typeof baseGraphicSchema>;
