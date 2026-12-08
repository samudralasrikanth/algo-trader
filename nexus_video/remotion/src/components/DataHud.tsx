import React from "react";
import { NEXUS_PALETTE, SceneOverlay } from "../types";

interface Props {
  overlay: SceneOverlay;
  marketDate: string;
}

export const DataHud: React.FC<Props> = ({ overlay, marketDate }) => {
  const pct = overlay.nifty_change_pct ?? 0;
  const isUp = pct >= 0;

  return (
    <div
      style={{
        position: "absolute",
        top: 230,
        left: 60,
        right: 60,
        display: "flex",
        justifyContent: "space-between",
        gap: 14,
      }}
    >
      <div
        style={{
          flex: 1,
          backgroundColor: "rgba(7, 22, 41, 0.88)",
          border: `1px solid ${NEXUS_PALETTE.blue}`,
          borderRadius: 16,
          padding: "12px 18px",
        }}
      >
        <div style={{ color: NEXUS_PALETTE.textMuted, fontSize: 18 }}>NIFTY 50 · {marketDate}</div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginTop: 4 }}>
          <span style={{ color: NEXUS_PALETTE.textPrimary, fontSize: 34, fontWeight: 800 }}>
            {overlay.nifty_price ? overlay.nifty_price.toLocaleString("en-IN") : "--"}
          </span>
          <span
            style={{
              color: isUp ? NEXUS_PALETTE.green : NEXUS_PALETTE.crimson,
              fontSize: 24,
              fontWeight: 700,
            }}
          >
            {pct >= 0 ? `+${pct.toFixed(2)}%` : `${pct.toFixed(2)}%`}
          </span>
        </div>
      </div>

      <div
        style={{
          backgroundColor: "rgba(7, 22, 41, 0.88)",
          border: `1px solid ${NEXUS_PALETTE.gold}`,
          borderRadius: 16,
          padding: "12px 18px",
          minWidth: 280,
        }}
      >
        <div style={{ color: NEXUS_PALETTE.textMuted, fontSize: 18 }}>
          KEY ZONE · {overlay.regime ?? "NEUTRAL"}
        </div>
        <div style={{ color: NEXUS_PALETTE.gold, fontSize: 26, fontWeight: 700, marginTop: 4 }}>
          {overlay.support ? `${overlay.support} – ${overlay.resistance}` : "VIX --"}
        </div>
      </div>
    </div>
  );
};
