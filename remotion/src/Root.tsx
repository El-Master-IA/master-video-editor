import React from "react";
import { Composition } from "remotion";
import { Intro, introSchema } from "./compositions/Intro";
import { LowerThird, lowerThirdSchema } from "./compositions/LowerThird";
import { StatCard, statCardSchema } from "./compositions/StatCard";
import { QuoteCard, quoteCardSchema } from "./compositions/QuoteCard";
import { Transition, transitionSchema } from "./compositions/Transition";
import { OutroCTA, outroCtaSchema } from "./compositions/OutroCTA";

const FPS = 30;

// Duración y resolución llegan por --props (durationInFrames, ancho, alto): api/remotion_service.py las fija
// según el video editado sin tocar este archivo.
const meta =
  (porDefecto: number) =>
  ({ props }: { props: { durationInFrames?: number; ancho?: number; alto?: number } }) => ({
    durationInFrames: props.durationInFrames ?? porDefecto,
    width: props.ancho ?? 1080,
    height: props.alto ?? 1920,
  });

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition id="intro" component={Intro} schema={introSchema} fps={FPS} width={1080} height={1920}
        durationInFrames={90} calculateMetadata={meta(90)}
        defaultProps={{ title: "Marca de Ejemplo", subtitle: "@marcadeejemplo" }} />
      <Composition id="lower-third" component={LowerThird} schema={lowerThirdSchema} fps={FPS} width={1080}
        height={1920} durationInFrames={90} calculateMetadata={meta(90)}
        defaultProps={{ primaryText: "Nombre Apellido", secondaryText: "Cargo o tema" }} />
      <Composition id="stat-card" component={StatCard} schema={statCardSchema} fps={FPS} width={1080}
        height={1920} durationInFrames={90} calculateMetadata={meta(90)}
        defaultProps={{ value: "3x", label: "Dato clave del video" }} />
      <Composition id="quote-card" component={QuoteCard} schema={quoteCardSchema} fps={FPS} width={1080}
        height={1920} durationInFrames={150} calculateMetadata={meta(150)}
        defaultProps={{ quote: "Una frase que resume la idea del video.", author: "Nombre Apellido", role: "Cargo" }} />
      <Composition id="transition" component={Transition} schema={transitionSchema} fps={FPS} width={1080}
        height={1920} durationInFrames={20} calculateMetadata={meta(20)} defaultProps={{}} />
      <Composition id="outro-cta" component={OutroCTA} schema={outroCtaSchema} fps={FPS} width={1080}
        height={1920} durationInFrames={90} calculateMetadata={meta(90)}
        defaultProps={{ ctaText: "Sígueme para más", handle: "@marcadeejemplo" }} />
    </>
  );
};
