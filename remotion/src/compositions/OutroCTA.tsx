import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, spring, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { BrandMark } from "../lib/BrandMark";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const outroCtaSchema = baseGraphicSchema.extend({
  ctaText: z.string(),
  handle: z.string().optional(),
});

export type OutroCTAProps = z.infer<typeof outroCtaSchema>;

export const OutroCTA: React.FC<OutroCTAProps> = ({
  marca,
  fuentes,
  ctaText,
  handle,
  logoDataUri,
}) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const markScale = spring({ frame, fps, config: { damping: 15, stiffness: 130 } });
  const ctaOpacity = interpolate(frame, [fps * 0.4, fps * 0.9], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: brand.background,
        alignItems: "center",
        justifyContent: "center",
        flexDirection: "column",
      }}
    >
      <div style={{ transform: `scale(${markScale})` }}>
        <BrandMark
          brand={brand}
          assetDataUri={logoDataUri}
          size={140}
        />
      </div>
      <div
        style={{
          marginTop: 36,
          fontFamily: brand.fontDisplay,
          fontSize: 58,
          color: brand.text,
          opacity: ctaOpacity,
          textAlign: "center",
          maxWidth: 850,
        }}
      >
        {ctaText}
      </div>
      {handle && (
        <div
          style={{
            marginTop: 18,
            fontFamily: brand.fontSans,
            fontSize: 30,
            color: brand.primary,
            opacity: ctaOpacity,
          }}
        >
          {handle}
        </div>
      )}
    </AbsoluteFill>
  );
};
