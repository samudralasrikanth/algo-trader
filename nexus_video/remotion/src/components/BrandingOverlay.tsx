import React from "react";
import { NEXUS_PALETTE } from "../types";

interface Props {
  title: string;
  snapshotId: string;
}

export const BrandingOverlay: React.FC<Props> = ({ title, snapshotId }) => {
  return (
    <>
      <div
        style={{
          position: "absolute",
          top: 90,
          left: 60,
          display: "flex",
          alignItems: "center",
          gap: 14,
          backgroundColor: "rgba(7, 22, 41, 0.92)",
          border: `1px solid ${NEXUS_PALETTE.cyan}`,
          padding: "10px 20px",
          borderRadius: 999,
        }}
      >
        <div
          style={{
            width: 16,
            height: 16,
            borderRadius: "50%",
            backgroundColor: NEXUS_PALETTE.cyan,
          }}
        />
        <span style={{ color: NEXUS_PALETTE.textPrimary, fontSize: 24, fontWeight: 800 }}>
          NEXUS AI
        </span>
        <span style={{ color: NEXUS_PALETTE.gold, fontSize: 22, fontWeight: 700 }}>
          · {title}
        </span>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 430,
          left: 60,
          color: NEXUS_PALETTE.textMuted,
          fontSize: 18,
        }}
      >
        Educational market analysis · Verified data {snapshotId}
      </div>
    </>
  );
};
