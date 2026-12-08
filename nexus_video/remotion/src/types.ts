export interface SceneOverlay {
  nifty_price?: number;
  nifty_change_pct?: number;
  banknifty_price?: number | null;
  india_vix?: number | null;
  support?: number;
  resistance?: number;
  regime?: string;
}

export interface VideoScene {
  scene_id: string;
  scene_index: number;
  beat_id: string;
  character_id: string;
  character_name: string;
  archetype: string;
  accent_color: string;
  expression_tag: string;
  background_key: string;
  camera_framing: string;
  reference_asset_path?: string | null;
  start_sec: number;
  end_sec: number;
  text_en: string;
  text_te: string;
  overlay: SceneOverlay;
}

export type EpisodePayload = {
  episode: {
    script_id: string;
    slot_key: string;
    format_id: string;
    title: string;
    duration_sec: number;
    market_date: string;
    snapshot_id: string;
  };
  scenes: VideoScene[];
};

export const NEXUS_PALETTE = {
  midnight: "#071629",
  blue: "#147DCE",
  cyan: "#11D5E8",
  gold: "#F4B942",
  green: "#19B978",
  crimson: "#E04F5F",
  textPrimary: "#F8FAFC",
  textMuted: "#94A3B8",
} as const;
