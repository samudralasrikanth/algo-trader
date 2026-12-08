"""Voice manifest & dual-language SRT subtitle generator (ElevenLabs optional)."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any, Dict, List


def _format_srt_ts(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    hrs = ms_total // 3_600_000
    mins = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def write_bilingual_srt(scenes: List[Dict[str, Any]], srt_path: Path) -> Path:
    """Write dual English + Telugu SRT file for Shorts/Reels accessibility."""
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    blocks: List[str] = []
    for i, sc in enumerate(scenes, start=1):
        start_ts = _format_srt_ts(float(sc["start_sec"]))
        end_ts = _format_srt_ts(float(sc["end_sec"]))
        blocks.append(
            f"{i}\n{start_ts} --> {end_ts}\n"
            f"[{sc['character_id']}] {sc['text_en']}\n{sc['text_te']}\n"
        )
    srt_path.write_text("\n".join(blocks), encoding="utf-8")
    return srt_path


def _synthesize_elevenlabs_clip(text: str, voice_id: str, out_mp3: Path, api_key: str) -> bool:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps(
        {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.55, "similarity_boost": 0.75},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out_mp3.write_bytes(resp.read())
        return True
    except Exception:
        return False


def prepare_voice_manifest(
    scenes: List[Dict[str, Any]],
    characters_cfg: Dict[str, Any],
    audio_dir: Path,
    synthesize: bool = False,
) -> Dict[str, Any]:
    """Build per-scene voice synthesis plan (synthesizes via ElevenLabs only when requested & configured)."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    char_map = {c["id"]: c for c in characters_cfg["characters"]}
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    default_voice = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()

    clips: List[Dict[str, Any]] = []
    for idx, sc in enumerate(scenes):
        char_info = char_map[sc["character_id"]]
        vp = char_info.get("voice_profile", {})
        env_var = vp.get("provider_voice_env", "")
        voice_id = os.environ.get(env_var, "").strip() or default_voice
        clip_path = audio_dir / f"scene_{idx + 1:02d}_{sc['character_id'].lower()}.mp3"

        synthesized = False
        if synthesize and api_key and voice_id:
            combined_text = f"{sc['text_en']} {sc['text_te']}"
            synthesized = _synthesize_elevenlabs_clip(combined_text, voice_id, clip_path, api_key)

        clips.append(
            {
                "scene_id": sc["scene_id"],
                "character_id": sc["character_id"],
                "voice_description": vp.get("description"),
                "speaking_rate": vp.get("speaking_rate", 1.0),
                "voice_id_configured": bool(voice_id),
                "synthesized": synthesized,
                "audio_path": str(clip_path) if synthesized else None,
            }
        )

    manifest = {"provider": "elevenlabs", "clips": clips}
    (audio_dir / "voice_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest
