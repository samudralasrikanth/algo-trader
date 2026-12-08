import React from "react";
import { AbsoluteFill, Sequence, useVideoConfig } from "remotion";
import { EpisodePayload, NEXUS_PALETTE } from "./types";
import { CharacterStage } from "./components/CharacterStage";
import { DataHud } from "./components/DataHud";
import { BilingualSubtitles } from "./components/BilingualSubtitles";
import { BrandingOverlay } from "./components/BrandingOverlay";

export const NexusShort: React.FC<EpisodePayload> = ({ episode, scenes }) => {
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill
      style={{
        backgroundColor: NEXUS_PALETTE.midnight,
        fontFamily: "Inter, Noto Sans Telugu, system-ui, sans-serif",
      }}
    >
      <BrandingOverlay title={episode.title} snapshotId={episode.snapshot_id} />

      {scenes.map((scene) => {
        const from = Math.round(scene.start_sec * fps);
        const durationInFrames = Math.max(
          1,
          Math.round((scene.end_sec - scene.start_sec) * fps)
        );
        return (
          <Sequence key={scene.scene_id} from={from} durationInFrames={durationInFrames}>
            <DataHud overlay={scene.overlay} marketDate={episode.market_date} />
            <CharacterStage
              scene={scene}
              durationFrames={durationInFrames}
              sceneCount={scenes.length}
            />
            <BilingualSubtitles
              textEn={scene.text_en}
              textTe={scene.text_te}
              accentColor={scene.accent_color}
              speaker={scene.character_name}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
