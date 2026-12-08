"""Tests for the independent NEXUS AI Video Production System."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from nexus_video.db.sqlite_store import VideoStore
from nexus_video.pipeline.fact_extractor import extract_facts_from_data_json, validate_facts
from nexus_video.pipeline.scene_planner import build_scenes_and_render_payload
from nexus_video.pipeline.script_generator import generate_script, verify_script_against_facts
from nexus_video.pipeline.voice_planner import prepare_voice_manifest, write_bilingual_srt


REPO_ROOT = Path(__file__).resolve().parents[1]
NEXUS_VIDEO_ROOT = REPO_ROOT / "nexus_video"


def _sample_data_json(tmp_path: Path) -> Path:
    payload = {
        "generated_at": "2026-12-08T08:15:00+05:30",
        "next_trading_day": "2026-12-08",
        "regime": {
            "composite_regime": "NEUTRAL",
            "confidence": 72.0,
            "dimensions": {"volatility": "NORMAL", "liquidity": "NEUTRAL"},
        },
        "indian_closing_benchmarks": {
            "NIFTY 50": {
                "asset": "NIFTY 50",
                "price": 24500.5,
                "change": 120.25,
                "change_pct": 0.49,
                "market_state": "CLOSED",
                "source": "NSE",
            },
            "NIFTY BANK": {
                "asset": "BANK NIFTY",
                "price": 52100.0,
                "change": 210.0,
                "change_pct": 0.41,
                "market_state": "CLOSED",
                "source": "NSE",
            },
            "INDIA VIX": {
                "asset": "INDIA VIX",
                "price": 13.8,
                "change": -0.3,
                "change_pct": -2.1,
                "market_state": "CLOSED",
                "source": "NSE",
            },
        },
        "international_markets": {
            "S&P 500": {
                "asset": "S&P 500",
                "price": 6050.0,
                "change": 18.0,
                "change_pct": 0.30,
                "market_state": "CLOSED",
                "source": "NYSE",
            }
        },
        "macro_events": {"upcoming": [{"event": "RBI Policy", "date": "2026-12-10", "impact": "HIGH"}]},
        "news_intelligence": [{"title": "FIIs turn net buyers in index futures"}],
    }
    p = tmp_path / "data.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    return p


def _load_cfgs():
    brand = json.loads((NEXUS_VIDEO_ROOT / "config" / "brand.json").read_text())
    chars = json.loads((NEXUS_VIDEO_ROOT / "config" / "characters.json").read_text())
    fmts = json.loads((NEXUS_VIDEO_ROOT / "config" / "formats.json").read_text())
    return brand, chars, fmts


def test_independence_no_trading_engine_imports():
    forbidden_roots = {"execution", "risk", "agent", "strategy", "backtest", "auth", "scheduler"}
    for py_file in NEXUS_VIDEO_ROOT.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_roots
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_roots


def test_fact_extraction_and_all_five_formats(tmp_path: Path):
    data_path = _sample_data_json(tmp_path)
    facts = extract_facts_from_data_json(data_path)
    ok, errors = validate_facts(facts)
    assert ok, errors
    assert facts.nifty.price == 24500.5

    brand, chars, fmts = _load_cfgs()
    for format_id in fmts["formats"]:
        script = generate_script(f"2026-12-08_{format_id}", format_id, facts, fmts, use_llm=False)
        assert script["validation_passed"], script["validation_notes"]
        payload = build_scenes_and_render_payload(script, chars, fmts, brand)
        assert len(payload["scenes"]) == len(fmts["formats"][format_id]["beats"])
        # Verify continuous monotonic scene timing
        prev_end = 0
        for sc in payload["scenes"]:
            assert sc["start_sec"] == prev_end
            assert sc["end_sec"] > sc["start_sec"]
            prev_end = sc["end_sec"]


def test_compliance_guard_blocks_forbidden_advisory():
    ok, issues = verify_script_against_facts(
        [{"text_en": "Buy immediately for guaranteed return!", "text_te": "వెంటనే కొనండి"}]
    )
    assert not ok
    assert len(issues) >= 1


def test_store_seed_script_and_approval_queue(tmp_path: Path):
    brand, chars, fmts = _load_cfgs()
    store = VideoStore(tmp_path / "video.db")
    store.seed_characters(chars, NEXUS_VIDEO_ROOT)
    statuses = store.list_character_status()
    assert len(statuses) == 7

    facts = extract_facts_from_data_json(_sample_data_json(tmp_path))
    slot_key = "2026-12-08_morning_brief"
    store.upsert_calendar_slot(
        slot_key=slot_key,
        publish_date="2026-12-08",
        scheduled_time_ist="08:30",
        format_id="nifty_morning_brief",
        title="NIFTY Morning Brief",
        characters=["NEX", "MACRO"],
        fact_snapshot_id=facts.snapshot_id,
    )
    script = generate_script(slot_key, "nifty_morning_brief", facts, fmts)
    payload = build_scenes_and_render_payload(script, chars, fmts, brand)

    srt = write_bilingual_srt(payload["scenes"], tmp_path / "subtitles.srt")
    assert "శుభోదయం" in srt.read_text(encoding="utf-8")
    manifest = prepare_voice_manifest(payload["scenes"], chars, tmp_path / "audio", synthesize=False)
    assert len(manifest["clips"]) == len(payload["scenes"])

    store.save_script_and_scenes(
        script_id=script["script_id"],
        slot_key=slot_key,
        format_id="nifty_morning_brief",
        fact_payload=facts.to_dict(),
        lines=script["lines"],
        scenes=payload["scenes"],
        validation_passed=True,
        validation_notes="OK",
    )
    store.create_or_update_job("JOB-1", slot_key, script["script_id"], status="AWAITING_APPROVAL")
    assert len(store.list_approval_queue("AWAITING_APPROVAL")) == 1

    assert store.review_job("JOB-1", approve=True, reviewer="srikanth") == 1
    assert len(store.list_approval_queue("APPROVED")) == 1
