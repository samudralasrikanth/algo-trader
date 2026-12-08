"""Scene & character blocking planner producing Remotion 9:16 render payloads."""

from __future__ import annotations

from typing import Any, Dict, List


FRAMING_BY_BEAT = {
    "hook": "tight_closeup_9x16",
    "situation": "medium_anchor_9x16",
    "analysis": "over_shoulder_chart_9x16",
    "evidence": "split_data_focus_9x16",
    "conclusion": "medium_closeup_9x16",
    "cta": "hero_outro_9x16",
}


def build_scenes_and_render_payload(
    script: Dict[str, Any],
    characters_cfg: Dict[str, Any],
    formats_cfg: Dict[str, Any],
    brand_cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """Convert bilingual script lines into Remotion-ready scene blocking."""
    char_map = {c["id"]: c for c in characters_cfg["characters"]}
    fmt = formats_cfg["formats"][script["format_id"]]
    background_key = fmt.get("studio_background", "newsroom_morning")

    scenes: List[Dict[str, Any]] = []
    for idx, line in enumerate(script["lines"]):
        char_id = line["speaker"]
        char_info = char_map[char_id]
        ref_sheet = char_info.get("reference_assets", {}).get("master_sheet")
        scenes.append(
            {
                "scene_id": f"{script['script_id']}-SC{idx + 1:02d}",
                "scene_index": idx,
                "beat_id": line["beat_id"],
                "character_id": char_id,
                "character_name": char_info["display_name"],
                "archetype": char_info["archetype"],
                "accent_color": char_info["accent_color"],
                "expression_tag": line.get("emotion", "neutral"),
                "background_key": background_key,
                "camera_framing": FRAMING_BY_BEAT.get(line["beat_id"], "medium_closeup_9x16"),
                "reference_asset_path": ref_sheet,
                "start_sec": line["start_sec"],
                "end_sec": line["end_sec"],
                "text_en": line["text_en"],
                "text_te": line["text_te"],
                "overlay": line.get("chart_overlay", {}),
            }
        )

    return {
        "brand": brand_cfg,
        "episode": {
            "script_id": script["script_id"],
            "slot_key": script["slot_key"],
            "format_id": script["format_id"],
            "title": script["title"],
            "duration_sec": script["target_duration_sec"],
            "market_date": script["facts"]["market_date"],
            "snapshot_id": script["facts"]["snapshot_id"],
        },
        "scenes": scenes,
    }
