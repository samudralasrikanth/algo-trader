import React from "react";
import { NEXUS_PALETTE } from "../types";

interface Props {
  textEn: string;
  textTe: string;
  accentColor: string;
  speaker: string;
}

export const BilingualSubtitles: React.FC<Props> = ({ textEn, textTe, accentColor, speaker }) => {
  return (
    <div
      style={{
        position: "absolute",
        top: 1210,
        left: 60,
        right: 150, // keep clear of right-side YT Shorts / IG Reels action rail
        backgroundColor: "rgba(7, 22, 41, 0.90)",
        borderLeft: `8px solid ${accentColor}`,
        borderRadius: 18,
        padding: "20px 24px",
        boxShadow: "0 12px 32px rgba(0, 0, 0, 0.45)",
      }}
    >
      <div
        style={{
          color: accentColor,
          fontSize: 20,
          fontWeight: 800,
          letterSpacing: 1.2,
          marginBottom: 8,
        }}
      >
        {speaker}
      </div>
      <div
        style={{
          color: NEXUS_PALETTE.textPrimary,
          fontSize: 30,
          fontWeight: 700,
          lineHeight: 1.28,
          marginBottom: 10,
        }}
      >
        {textEn}
      </div>
      <div
        style={{
          color: NEXUS_PALETTE.cyan,
          fontSize: 27,
          fontWeight: 600,
          lineHeight: 1.35,
        }}
      >
        {textTe}
      </div>
    </div>
  );
};
