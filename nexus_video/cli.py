"""CLI orchestrator for the independent NEXUS AI Video Production System."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any, Dict

from nexus_video.db.sqlite_store import VideoStore
from nexus_video.pipeline.fact_extractor import extract_facts_from_data_json, validate_facts
from nexus_video.pipeline.scene_planner import build_scenes_and_render_payload
from nexus_video.pipeline.script_generator import generate_script
from nexus_video.pipeline.voice_planner import prepare_voice_manifest, write_bilingual_srt


NEXUS_VIDEO_ROOT = Path(__file__).resolve().parent
REPO_ROOT = NEXUS_VIDEO_ROOT.parent
DEFAULT_DB = NEXUS_VIDEO_ROOT / "video_studio.db"
DEFAULT_DATA_JSON = REPO_ROOT / "web_app" / "data.json"


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_configs() -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    brand = _load_json(NEXUS_VIDEO_ROOT / "config" / "brand.json")
    characters = _load_json(NEXUS_VIDEO_ROOT / "config" / "characters.json")
    formats = _load_json(NEXUS_VIDEO_ROOT / "config" / "formats.json")
    return brand, characters, formats


def cmd_seed(store: VideoStore) -> None:
    _, characters, _ = _load_configs()
    store.seed_characters(characters, NEXUS_VIDEO_ROOT)
    print("Seeded 7 canonical NEXUS characters into", store.db_path)


def cmd_characters(store: VideoStore) -> None:
    rows = store.list_character_status()
    if not rows:
        cmd_seed(store)
        rows = store.list_character_status()
    for r in rows:
        status = "APPROVED" if r["approved"] else ("READY_FOR_REVIEW" if r["file_path"] else "MISSING_REF")
        print(f"{r['character_id']:7s} | {r['archetype']:18s} | {status:16s} | {r['file_path'] or '-'}")


def cmd_approve_character(store: VideoStore, character_id: str, reviewer: str) -> None:
    updated = store.approve_character_asset(character_id, reviewer=reviewer)
    if not updated:
        raise SystemExit(f"No reference sheet asset registered for {character_id.upper()}.")
    print(f"Approved character reference sheet for {character_id.upper()} (reviewer={reviewer}).")


def cmd_plan_day(store: VideoStore, publish_date: str) -> None:
    _, _, formats = _load_configs()
    for slot in formats["daily_schedule_ist"]:
        if not slot.get("enabled_month_1", True):
            continue
        slot_key = f"{publish_date}_{slot['slot_id']}"
        store.upsert_calendar_slot(
            slot_key=slot_key,
            publish_date=publish_date,
            scheduled_time_ist=slot["time_ist"],
            format_id=slot["format_id"],
            title=slot["title"],
            characters=slot["characters"],
            status="PLANNED",
        )
        print(f"Planned {slot_key} ({slot['time_ist']} IST · {slot['title']})")


def _sync_remotion_public_references() -> None:
    """Copy available character reference images into remotion/public/references for staticFile()."""
    src_root = NEXUS_VIDEO_ROOT / "references"
    dst_root = NEXUS_VIDEO_ROOT / "remotion" / "public" / "references"
    if not src_root.exists():
        return
    for img in src_root.rglob("*"):
        if img.is_file() and img.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            rel = img.relative_to(src_root)
            target = dst_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(img, target)


def cmd_generate(
    store: VideoStore,
    slot_id: str,
    publish_date: str,
    data_json_path: Path,
    use_llm: bool,
    synthesize_tts: bool,
    render_mp4: bool,
) -> None:
    brand, characters, formats = _load_configs()
    store.seed_characters(characters, NEXUS_VIDEO_ROOT)

    slot_map = {s["slot_id"]: s for s in formats["daily_schedule_ist"]}
    if slot_id in slot_map:
        slot = slot_map[slot_id]
        format_id = slot["format_id"]
        time_ist = slot["time_ist"]
        title = slot["title"]
        cast = slot["characters"]
    elif slot_id in formats["formats"]:
        fmt = formats["formats"][slot_id]
        format_id = slot_id
        time_ist = "ADHOC"
        title = fmt["label"]
        cast = fmt["characters"]
    else:
        raise SystemExit(f"Unknown slot or format: {slot_id}")

    facts = extract_facts_from_data_json(data_json_path)
    ok_facts, fact_errors = validate_facts(facts)
    if not ok_facts:
        raise SystemExit(f"Fact validation failed: {'; '.join(fact_errors)}")

    slot_key = f"{publish_date}_{slot_id}"
    store.upsert_calendar_slot(
        slot_key=slot_key,
        publish_date=publish_date,
        scheduled_time_ist=time_ist,
        format_id=format_id,
        title=title,
        characters=cast,
        fact_snapshot_id=facts.snapshot_id,
        status="PLANNED",
    )

    script = generate_script(slot_key, format_id, facts, formats, use_llm=use_llm)
    if not script["validation_passed"]:
        raise SystemExit(f"Script validation failed: {script['validation_notes']}")

    payload = build_scenes_and_render_payload(script, characters, formats, brand)

    ep_dir = NEXUS_VIDEO_ROOT / "episodes" / slot_key
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "facts.json").write_text(
        json.dumps(facts.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (ep_dir / "script.json").write_text(
        json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    render_payload_path = ep_dir / "render_payload.json"
    render_payload_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    srt_path = write_bilingual_srt(payload["scenes"], ep_dir / "subtitles.srt")
    prepare_voice_manifest(
        payload["scenes"], characters, ep_dir / "audio_stems", synthesize=synthesize_tts
    )

    store.save_script_and_scenes(
        script_id=script["script_id"],
        slot_key=slot_key,
        format_id=format_id,
        fact_payload=facts.to_dict(),
        lines=script["lines"],
        scenes=payload["scenes"],
        validation_passed=script["validation_passed"],
        validation_notes=script["validation_notes"],
    )

    job_id = f"JOB-{slot_key}"
    output_mp4: str | None = None
    if render_mp4:
        _sync_remotion_public_references()
        out_file = ep_dir / "final_1080x1920.mp4"
        remotion_dir = NEXUS_VIDEO_ROOT / "remotion"
        cmd = [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "NexusShort",
            str(out_file),
            f"--props={render_payload_path}",
        ]
        subprocess.run(cmd, cwd=remotion_dir, check=True)
        output_mp4 = str(out_file)

    store.create_or_update_job(
        job_id=job_id,
        slot_key=slot_key,
        script_id=script["script_id"],
        status="AWAITING_APPROVAL",
        output_mp4_path=output_mp4,
        duration_sec=float(script["target_duration_sec"]),
    )

    print(f"Generated episode bundle in {ep_dir}")
    print(f"  Script ID : {script['script_id']} (facts={facts.snapshot_id})")
    print(f"  Subtitles : {srt_path}")
    print(f"  Job Queue : {job_id} -> AWAITING_APPROVAL")


def cmd_queue(store: VideoStore, status_filter: str | None) -> None:
    rows = store.list_approval_queue(status_filter)
    if not rows:
        print("Approval queue is empty.")
        return
    for r in rows:
        print(
            f"{r['job_id']:28s} | {r['status']:18s} | {r['scheduled_time_ist']:5s} | "
            f"{r['title']} ({r['publish_date']})"
        )


def cmd_review_job(store: VideoStore, job_id: str, approve: bool, reviewer: str, notes: str) -> None:
    updated = store.review_job(job_id=job_id, approve=approve, reviewer=reviewer, notes=notes)
    if not updated:
        raise SystemExit(f"Job not found: {job_id}")
    print(f"Job {job_id} marked {'APPROVED' if approve else 'REJECTED'} by {reviewer}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="NEXUS AI Video Production System CLI")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed", help="Seed canonical 7 characters into SQLite")
    sub.add_parser("characters", help="Show character reference sheet approval status")

    p_app_char = sub.add_parser("approve-character", help="Approve a character reference sheet")
    p_app_char.add_argument("--character", required=True)
    p_app_char.add_argument("--reviewer", default="human")

    p_plan = sub.add_parser("plan-day", help="Populate Month-1 daily schedule (08:30 & 16:00 IST)")
    p_plan.add_argument("--date", default=date.today().isoformat())

    p_gen = sub.add_parser("generate", help="Extract facts, script, plan scenes, and queue episode")
    p_gen.add_argument("--slot", required=True, help="morning_brief | market_wrap | bull_vs_bear | stock_of_the_day | risk_police")
    p_gen.add_argument("--date", default=date.today().isoformat())
    p_gen.add_argument("--data-json", type=Path, default=DEFAULT_DATA_JSON)
    p_gen.add_argument("--use-llm", action="store_true")
    p_gen.add_argument("--tts", action="store_true")
    p_gen.add_argument("--render", action="store_true")

    p_q = sub.add_parser("queue", help="List Human Approval Queue")
    p_q.add_argument("--status", default=None)

    p_rev = sub.add_parser("review-job", help="Approve or reject a queued video job")
    p_rev.add_argument("--job", required=True)
    grp = p_rev.add_mutually_exclusive_group(required=True)
    grp.add_argument("--approve", action="store_true")
    grp.add_argument("--reject", action="store_true")
    p_rev.add_argument("--reviewer", default="human")
    p_rev.add_argument("--notes", default="")

    args = parser.parse_args()
    store = VideoStore(args.db)

    if args.command == "seed":
        cmd_seed(store)
    elif args.command == "characters":
        cmd_characters(store)
    elif args.command == "approve-character":
        cmd_approve_character(store, args.character, args.reviewer)
    elif args.command == "plan-day":
        cmd_plan_day(store, args.date)
    elif args.command == "generate":
        cmd_generate(
            store,
            slot_id=args.slot,
            publish_date=args.date,
            data_json_path=args.data_json,
            use_llm=args.use_llm,
            synthesize_tts=args.tts,
            render_mp4=args.render,
        )
    elif args.command == "queue":
        cmd_queue(store, args.status)
    elif args.command == "review-job":
        cmd_review_job(store, args.job, approve=args.approve, reviewer=args.reviewer, notes=args.notes)


if __name__ == "__main__":
    main()
