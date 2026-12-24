import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, spring, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const lowerThirdSchema = baseGraphicSchema.extend({
  primaryText: z.string(),
  secondaryText: z.string().optional(),
});

export type LowerThirdProps = z.infer<typeof lowerThirdSchema>;

export const LowerThird: React.FC<LowerThirdProps> = ({
  marca,
  fuentes,
  primaryText,
  secondaryText,
  durationInFrames = 90,
}) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Entra deslizando, se sostiene, sale deslizando.
  const outStart = durationInFrames - fps * 0.6;
  const slideIn = spring({ frame, fps, config: { damping: 18, stiffness: 160 } });
  const slideOut = interpolate(frame, [outStart, durationInFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const translateX = interpolate(slideIn, [0, 1], [-500, 0]) + slideOut * 500;
  const opacity = interpolate(slideIn, [0, 1], [0, 1]) * (1 - slideOut);

  return (
    <AbsoluteFill style={{ backgroundColor: "transparent" }}>
      <div
        style={{
          position: "absolute",
          // dentro de la zona segura de Instagram + TikTok: izquierda 5,5 %, encima de los subtítulos
          left: "5.5%",
          top: "30%",
          transform: `translateX(${translateX}px)`,
          opacity,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
          }}
        >
          <div style={{ width: 8, height: 90, backgroundColor: brand.primary, marginRight: 20 }} />
          <div>
            <div
              style={{
                fontFamily: brand.fontDisplay,
                fontSize: 46,
                color: brand.text,
                backgroundColor: brand.background,
                padding: "6px 20px",
                display: "inline-block",
              }}
            >
              {primaryText}
            </div>
            {secondaryText && (
              <div
                style={{
                  marginTop: 6,
                  fontFamily: brand.fontSans,
                  fontSize: 26,
                  color: brand.background,
                  backgroundColor: brand.primary,
                  padding: "4px 20px",
                  display: "inline-block",
                }}
              >
                {secondaryText}
              </div>
            )}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
