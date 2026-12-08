# NEXUS AI — Video Production System (`nexus_video/`)

Independent 9:16 bilingual (English + Telugu) automated video factory for NEXUS AI.

## Architectural Boundary
- **Read-only market facts:** `nexus_video` only reads validated snapshots from `web_app/data.json` (or an explicit facts file).
- **Zero trading side-effects:** It never imports trading execution, risk gates, broker adapters, or portfolio state modules.

## Directory Layout
- `config/` — Canonical `brand.json`, `characters.json` (7-cast spec), and `formats.json` (08:30 & 16:00 IST daily schedule + 5 formats).
- `db/` — Supabase PostgreSQL DDL (`schema_video.sql`) and local SQLite ledger (`sqlite_store.py`).
- `pipeline/` — Fact extraction & validation, bilingual EN+TE script synthesis + compliance guard, 9:16 scene blocking, and ElevenLabs/SRT voice planning.
- `references/` — Canonical character model sheets (`01_NEX` .. `07_BYTE`).
- `remotion/` — `1080 × 1920` (30 FPS) Remotion vertical video renderer.

## Quick Start
```bash
# 1. Seed character registry & inspect reference approval status
python3 -m nexus_video.cli seed
python3 -m nexus_video.cli characters

# 2. Plan today's Month-1 schedule (08:30 Morning Brief + 16:00 Market Wrap)
python3 -m nexus_video.cli plan-day --date 2026-12-08

# 3. Generate validated bilingual script, scene payload, SRT, and queue for approval
python3 -m nexus_video.cli generate --slot morning_brief --date 2026-12-08

# 4. Inspect Human Approval Queue & approve
python3 -m nexus_video.cli queue
python3 -m nexus_video.cli review-job --job JOB-2026-12-08_morning_brief --approve --reviewer srikanth

# 5. (Optional) Install Remotion deps once & render MP4
cd nexus_video/remotion && npm install && npm run typecheck
```
