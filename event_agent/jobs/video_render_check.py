"""Generate and verify a paper-session Short without publishing or emailing it."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import date
from pathlib import Path

from event_agent.reporting.content_strategy import ContentIntelligenceEngine
from event_agent.reporting.trade_reconciliation import TradeReconciliationEngine
from event_agent.reporting.video_report.creatomate import CreatomateVideoService
from event_agent.reporting.video_report.elevenlabs import ElevenLabsVoiceService


def run_video_render_check(report_date: str, output_dir: Path) -> dict:
    date.fromisoformat(report_date)
    if report_date != "2026-12-08":
        raise ValueError("This verification job is scoped to the verified 2026-12-08 no-trade session.")
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # The 8 December production report recorded NO_TRADES. Keep that factual
    # ledger state for this render check; never substitute a synthetic fill.
    reconciliation = TradeReconciliationEngine.reconcile_date(
        report_date,
        custom_trades_fixture=[],
    )
    if reconciliation.total_trades != 0:
        raise RuntimeError("Render check expected the verified no-trade session.")

    content_package = ContentIntelligenceEngine.build_content_package(
        reconciliation=reconciliation,
        ai_analysis=None,
        data_mode="PAPER_RECONCILED",
    )
    if not content_package.video_script.strip():
        raise RuntimeError("No factual narration script was available.")

    audio_dir = output_dir / "audio"
    voice = ElevenLabsVoiceService(output_dir=audio_dir).generate_narration_audio(
        script_text=content_package.video_script,
        filename_prefix=f"nexus_report_{report_date}_check",
    )
    if voice.status != "SUCCESS" or not voice.audio_path:
        raise RuntimeError(f"Narration generation failed: {voice.error_message or voice.status}")

    previous_cwd = Path.cwd()
    try:
        os.chdir(output_dir)
        video = CreatomateVideoService(engine_mode="local").create_daily_report_video(
            reconciliation=reconciliation,
            ai_analysis=None,
            content_package=content_package,
            audio_url_or_path=voice.audio_path,
        )
    finally:
        os.chdir(previous_cwd)

    if video.status != "SUCCESS" or not video.video_url:
        raise RuntimeError(f"Video render failed: {video.error_message or video.status}")

    video_path = output_dir / "web_app" / video.video_url.lstrip("/")
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,codec_name", "-of", "json", str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    streams = json.loads(probe.stdout).get("streams", [])
    codecs = {stream.get("codec_type"): stream.get("codec_name") for stream in streams}
    if codecs.get("video") != "h264" or codecs.get("audio") != "aac":
        raise RuntimeError(f"Rendered MP4 has unexpected streams: {codecs}")

    result = {
        "report_date": report_date,
        "trading_status": reconciliation.trading_status,
        "paper_trades": reconciliation.total_trades,
        "voice_status": voice.status,
        "voice_id": voice.voice_id,
        "voice_duration_ms": voice.duration_ms,
        "video_status": video.status,
        "video_path": str(video_path.relative_to(output_dir)),
        "video_duration_seconds": video.duration_seconds,
        "video_bytes": video_path.stat().st_size,
        "verified_streams": codecs,
        "published_to_youtube": False,
        "email_sent": False,
    }
    (output_dir / "video-render-check.json").write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="Paper-session date (YYYY-MM-DD)")
    parser.add_argument("--output-dir", default="video-render-check-output")
    args = parser.parse_args()
    result = run_video_render_check(args.date, Path(args.output_dir))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
