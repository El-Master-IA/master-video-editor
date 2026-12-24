import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, spring, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const statCardSchema = baseGraphicSchema.extend({
  value: z.string(),
  label: z.string(),
  prefix: z.string().optional(),
  suffix: z.string().optional(),
});

export type StatCardProps = z.infer<typeof statCardSchema>;

export const StatCard: React.FC<StatCardProps> = ({
  marca,
  fuentes,
  value,
  label,
  prefix = "",
  suffix = "",
}) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const numberScale = spring({ frame, fps, config: { damping: 12, stiffness: 120 } });
  const labelOpacity = interpolate(frame, [fps * 0.6, fps * 1.1], [0, 1], {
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
      <div
        style={{
          fontFamily: brand.fontDisplay,
          fontSize: 140,
          color: brand.primary,
          transform: `scale(${numberScale})`,
        }}
      >
        {prefix}
        {value}
        {suffix}
      </div>
      <div
        style={{
          marginTop: 20,
          fontFamily: brand.fontSans,
          fontSize: 34,
          color: brand.text,
          opacity: labelOpacity,
          textAlign: "center",
          maxWidth: 800,
        }}
      >
        {label}
      </div>
    </AbsoluteFill>
  );
};
