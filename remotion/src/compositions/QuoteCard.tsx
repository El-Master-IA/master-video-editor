import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const quoteCardSchema = baseGraphicSchema.extend({
  quote: z.string(),
  author: z.string(),
  role: z.string().optional(),
});

export type QuoteCardProps = z.infer<typeof quoteCardSchema>;


export const QuoteCard: React.FC<QuoteCardProps> = ({ marca, fuentes, quote, author, role }) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const quoteFont = brand.fontDisplay;

  const opacity = interpolate(frame, [0, fps * 0.6], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const authorOpacity = interpolate(frame, [fps * 0.8, fps * 1.3], [0, 1], {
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
        padding: 100,
      }}
    >
      <div
        style={{
          fontFamily: quoteFont,
          fontSize: 52,
          color: brand.text,
          textAlign: "center",
          opacity,
          lineHeight: 1.35,
        }}
      >
        &ldquo;{quote}&rdquo;
      </div>
      <div style={{ marginTop: 50, opacity: authorOpacity, textAlign: "center" }}>
        <div style={{ fontFamily: brand.fontSans, fontSize: 30, color: brand.primary, fontWeight: 700 }}>
          {author}
        </div>
        {role && (
          <div style={{ fontFamily: brand.fontSans, fontSize: 22, color: brand.text, marginTop: 4 }}>
            {role}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
