import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, spring, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { BrandMark } from "../lib/BrandMark";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const introSchema = baseGraphicSchema.extend({
  title: z.string().optional(),
  subtitle: z.string().optional(),
});

export type IntroProps = z.infer<typeof introSchema>;

export const Intro: React.FC<IntroProps> = ({
  marca,
  fuentes,
  title,
  subtitle,
  logoDataUri,
}) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const markScale = spring({ frame, fps, config: { damping: 14, stiffness: 140 } });
  const textOpacity = interpolate(frame, [fps * 0.5, fps * 1], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const textY = interpolate(frame, [fps * 0.5, fps * 1], [20, 0], {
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
          size={260}
        />
      </div>
      {title && (
        <div
          style={{
            marginTop: 40,
            fontFamily: brand.fontDisplay,
            fontSize: 64,
            color: brand.text,
            opacity: textOpacity,
            transform: `translateY(${textY}px)`,
            textAlign: "center",
          }}
        >
          {title}
        </div>
      )}
      {subtitle && (
        <div
          style={{
            marginTop: 16,
            fontFamily: brand.fontSans,
            fontSize: 30,
            color: brand.primary,
            opacity: textOpacity,
            transform: `translateY(${textY}px)`,
            textAlign: "center",
          }}
        >
          {subtitle}
        </div>
      )}
    </AbsoluteFill>
  );
};
