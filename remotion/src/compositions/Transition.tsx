import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame, interpolate } from "remotion";
import { getBrand } from "../lib/brand";
import { baseGraphicSchema } from "../lib/types";
import { useFuentes } from "../lib/fuentes";

export const transitionSchema = baseGraphicSchema.extend({
  label: z.string().optional(),
});

export type TransitionProps = z.infer<typeof transitionSchema>;

/** Wipe solido de color de marca -- para cortar entre dos clips de B-roll realista. */
export const Transition: React.FC<TransitionProps> = ({ marca, fuentes, label, durationInFrames = 20 }) => {
  const brand = getBrand(marca);
  useFuentes(fuentes);
  const frame = useCurrentFrame();

  const mid = durationInFrames / 2;
  // Barre de un lado a otro y se va (wipe), cubriendo totalmente el frame en el punto medio.
  const wipeX = interpolate(
    frame,
    [0, mid, durationInFrames],
    [-100, 0, 100],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const labelOpacity = interpolate(
    frame,
    [mid - 4, mid, mid + 4],
    [0, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          backgroundColor: brand.primary,
          transform: `translateX(${wipeX}%)`,
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {label && (
          <div
            style={{
              fontFamily: brand.fontDisplay,
              fontSize: 56,
              color: brand.background,
              opacity: labelOpacity,
            }}
          >
            {label}
          </div>
        )}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
