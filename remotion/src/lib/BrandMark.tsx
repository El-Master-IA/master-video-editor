import React from "react";
import { Img } from "remotion";
import type { NormalizedBrand } from "./brand";

interface BrandMarkProps {
  brand: NormalizedBrand;
  /** Logo en data URI (base64) o null/undefined si la marca no tiene logo. */
  assetDataUri?: string | null;
  size?: number;
}

/** Logo de la marca; sin logo, la inicial sobre el color primario. Nunca deja de renderizar. */
export const BrandMark: React.FC<BrandMarkProps> = ({ brand, assetDataUri, size = 180 }) => {
  if (assetDataUri) {
    return <Img src={assetDataUri} style={{ width: size, height: size, objectFit: "contain" }} />;
  }
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        backgroundColor: brand.primary,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <span style={{ fontFamily: brand.fontDisplay, fontSize: size * 0.42, color: brand.background }}>
        {brand.name.charAt(0).toUpperCase()}
      </span>
    </div>
  );
};
