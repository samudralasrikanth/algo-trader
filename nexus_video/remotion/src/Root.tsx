import React from "react";
import { CalculateMetadataFunction, Composition } from "remotion";
import { NexusShort } from "./NexusShort";
import { EpisodePayload } from "./types";

const DEFAULT_PROPS: EpisodePayload = {
  episode: {
    script_id: "SCR-SAMPLE",
    slot_key: "sample_morning_brief",
    format_id: "nifty_morning_brief",
    title: "NIFTY Morning Brief",
    duration_sec: 50,
    market_date: "2026-12-08",
    snapshot_id: "FACT-DEMO",
  },
  scenes: [
    {
      scene_id: "SC01",
      scene_index: 0,
      beat_id: "hook",
      character_id: "NEX",
      character_name: "NEX",
      archetype: "Main Anchor",
      accent_color: "#147DCE",
      expression_tag: "confident",
      background_key: "newsroom_morning",
      camera_framing: "tight_closeup_9x16",
      reference_asset_path: null,
      start_sec: 0,
      end_sec: 50,
      text_en: "Good morning! Let's decode today's NIFTY outlook.",
      text_te: "శుభోదయం! ఈరోజు నిఫ్టీ మార్కెట్ ఎలా ఉండబోతోందో చూద్దాం.",
      overlay: {
        nifty_price: 23446.8,
        nifty_change_pct: 0.76,
        support: 23200,
        resistance: 23600,
        regime: "NEUTRAL",
      },
    },
  ],
};

const calculateMetadata: CalculateMetadataFunction<EpisodePayload> = ({ props }) => {
  const durationSec = props.episode?.duration_sec ?? 50;
  return {
    durationInFrames: Math.max(30, Math.round(durationSec * 30)),
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="NexusShort"
      component={NexusShort}
      durationInFrames={1500}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={calculateMetadata}
    />
  );
};
