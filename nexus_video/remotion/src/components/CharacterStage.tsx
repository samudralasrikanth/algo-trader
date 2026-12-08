import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { NEXUS_PALETTE, VideoScene } from "../types";

interface Props {
  scene: VideoScene;
  durationFrames: number;
  sceneCount: number;
}

const BEAT_LABELS: Record<string, string> = {
  hook: "01 · HOOK",
  situation: "02 · MARKET CONTEXT",
  analysis: "03 · ANALYSIS",
  evidence: "04 · KEY LEVELS",
  conclusion: "05 · TAKEAWAY",
  cta: "06 · NEXUS AI",
};

export const CharacterStage: React.FC<Props> = ({ scene, durationFrames, sceneCount }) => {
  const frame = useCurrentFrame();
  const scale = interpolate(frame, [0, 14, durationFrames], [0.98, 1.0, 1.025], {
    extrapolateRight: "clamp",
  });
  const opacity = interpolate(frame, [0, 8], [0, 1], { extrapolateRight: "clamp" });

  const hasRef = Boolean(scene.reference_asset_path && scene.reference_asset_path.endsWith(".jpg"));
  const nifty = scene.overlay.nifty_price ?? 23446.8;
  const support = scene.overlay.support ?? 23200;
  const resistance = scene.overlay.resistance ?? 23600;
  const span = Math.max(1, resistance - support);
  const priceRatio = Math.min(1, Math.max(0, (nifty - support) / span));
  const markerY = 230 - priceRatio * 150;

  return (
    <AbsoluteFill
      style={{
        alignItems: "center",
        justifyContent: "center",
        paddingTop: 220,
        paddingBottom: 560,
        opacity,
      }}
    >
      <div
        style={{
          width: 920,
          height: 640,
          borderRadius: 32,
          border: `2px solid ${scene.accent_color}`,
          background: `radial-gradient(circle at 30% 25%, ${scene.accent_color}24, ${NEXUS_PALETTE.midnight} 78%)`,
          boxShadow: `0 24px 60px rgba(0, 0, 0, 0.55), 0 0 36px ${scene.accent_color}2e`,
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          transform: `scale(${scale})`,
          padding: 24,
        }}
      >
        {/* Top Speaker Pill & Beat Progress */}
        <div
          style={{
            width: "100%",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span
            style={{
              backgroundColor: `${scene.accent_color}24`,
              border: `1px solid ${scene.accent_color}`,
              color: NEXUS_PALETTE.textPrimary,
              padding: "6px 18px",
              borderRadius: 999,
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: 1.4,
            }}
          >
            {scene.character_name} · {scene.archetype.toUpperCase()}
          </span>
          <span
            style={{
              color: NEXUS_PALETTE.cyan,
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: 1.1,
            }}
          >
            {BEAT_LABELS[scene.beat_id] ?? scene.beat_id.toUpperCase()}
          </span>
        </div>

        {/* Split Stage: Focused Front Character Crop + Live Data Graphic */}
        <div
          style={{
            display: "flex",
            gap: 20,
            height: 470,
            alignItems: "stretch",
          }}
        >
          <div
            style={{
              width: 430,
              height: 470,
              borderRadius: 22,
              overflow: "hidden",
              position: "relative",
              border: "1px solid rgba(255,255,255,0.14)",
              backgroundColor: "#1B263B",
              flexShrink: 0,
            }}
          >
            {hasRef ? (
              <Img
                src={staticFile(scene.reference_asset_path!)}
                style={{
                  position: "absolute",
                  height: 920,
                  width: 1648,
                  left: -18,
                  top: -12,
                  maxWidth: "none",
                }}
              />
            ) : (
              <div
                style={{
                  width: "100%",
                  height: "100%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 72,
                  fontWeight: 800,
                  color: scene.accent_color,
                }}
              >
                {scene.character_id}
              </div>
            )}
          </div>

          {/* Right Panel: Live Level Range + Speaking Equalizer */}
          <div
            style={{
              flex: 1,
              borderRadius: 22,
              border: "1px solid rgba(255,255,255,0.12)",
              backgroundColor: "rgba(7, 22, 41, 0.72)",
              padding: 20,
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div>
              <div style={{ color: NEXUS_PALETTE.textMuted, fontSize: 17, fontWeight: 700 }}>
                RANGE MONITOR
              </div>
              <div style={{ color: NEXUS_PALETTE.textPrimary, fontSize: 26, fontWeight: 800, marginTop: 4 }}>
                {support.toLocaleString("en-IN")} – {resistance.toLocaleString("en-IN")}
              </div>
            </div>

            <svg width="100%" height="260" viewBox="0 0 360 260">
              <line x1="20" y1="60" x2="340" y2="60" stroke={NEXUS_PALETTE.crimson} strokeWidth="2" strokeDasharray="6 6" />
              <text x="24" y="50" fill={NEXUS_PALETTE.crimson} fontSize="16" fontWeight="700">
                RES {resistance.toLocaleString("en-IN")}
              </text>

              <polyline
                fill="none"
                stroke={NEXUS_PALETTE.cyan}
                strokeWidth="4"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={`24,185 88,162 146,174 212,126 276,138 330,${markerY.toFixed(0)}`}
              />
              <circle cx="330" cy={markerY} r="8" fill={NEXUS_PALETTE.gold} />

              <line x1="20" y1="230" x2="340" y2="230" stroke={NEXUS_PALETTE.green} strokeWidth="2" strokeDasharray="6 6" />
              <text x="24" y="250" fill={NEXUS_PALETTE.green} fontSize="16" fontWeight="700">
                SUP {support.toLocaleString("en-IN")}
              </text>
            </svg>

            {/* Animated voice activity bars */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div style={{ display: "flex", alignItems: "flex-end", gap: 6, height: 28 }}>
                {[0, 1, 2, 3, 4, 5, 6].map((bar) => {
                  const h = 8 + Math.abs(Math.sin((frame + bar * 5) * 0.28)) * 20;
                  return (
                    <div
                      key={bar}
                      style={{
                        width: 6,
                        height: h,
                        borderRadius: 4,
                        backgroundColor: scene.accent_color,
                      }}
                    />
                  );
                })}
              </div>
              <span style={{ color: NEXUS_PALETTE.textMuted, fontSize: 16, fontWeight: 600 }}>
                VIX {scene.overlay.india_vix ?? "--"}
              </span>
            </div>
          </div>
        </div>

        {/* Bottom Beat Segmented Bar */}
        <div style={{ display: "flex", gap: 8, width: "100%" }}>
          {Array.from({ length: sceneCount }).map((_, idx) => (
            <div
              key={idx}
              style={{
                flex: 1,
                height: 6,
                borderRadius: 99,
                backgroundColor:
                  idx === scene.scene_index
                    ? NEXUS_PALETTE.cyan
                    : idx < scene.scene_index
                      ? scene.accent_color
                      : "rgba(255,255,255,0.14)",
              }}
            />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};
