-- ============================================================================
-- NEXUS AI Video Production System — PostgreSQL / Supabase Schema
-- Strictly isolated from trading engine tables (no FK writes to positions/orders).
-- ============================================================================

-- 1. Video Characters
CREATE TABLE IF NOT EXISTS public.video_characters (
    character_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    archetype TEXT NOT NULL,
    species TEXT NOT NULL,
    age_appearance TEXT,
    personality_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    costume_spec TEXT NOT NULL,
    accent_color TEXT NOT NULL,
    voice_profile_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    signature_en TEXT NOT NULL,
    signature_te TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Character Reference Assets (Turnarounds, Portraits, Expressions)
CREATE TABLE IF NOT EXISTS public.character_assets (
    id BIGSERIAL PRIMARY KEY,
    asset_id TEXT UNIQUE NOT NULL,
    character_id TEXT NOT NULL REFERENCES public.video_characters(character_id) ON DELETE CASCADE,
    asset_type TEXT NOT NULL, -- master_portrait | turnaround_sheet | expression_sheet | pose
    expression_tag TEXT,      -- neutral | happy | serious | surprised | skeptical
    file_path TEXT NOT NULL,
    public_url TEXT,
    prompt_used TEXT,
    model_name TEXT,
    approved BOOLEAN NOT NULL DEFAULT FALSE,
    approved_by TEXT,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_char_assets_char ON public.character_assets(character_id);

-- 3. Content Calendar
CREATE TABLE IF NOT EXISTS public.content_calendar (
    id BIGSERIAL PRIMARY KEY,
    slot_key TEXT UNIQUE NOT NULL, -- e.g. 2026-12-08_morning_brief
    publish_date DATE NOT NULL,
    scheduled_time_ist TEXT NOT NULL,
    format_id TEXT NOT NULL,
    title TEXT NOT NULL,
    characters_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'PLANNED', -- PLANNED | SCRIPTED | RENDERED | PENDING_APPROVAL | APPROVED | PUBLISHED | SKIPPED
    fact_snapshot_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_calendar_date ON public.content_calendar(publish_date);

-- 4. Video Scripts (Validated EN + TE Dialogue)
CREATE TABLE IF NOT EXISTS public.video_scripts (
    id BIGSERIAL PRIMARY KEY,
    script_id TEXT UNIQUE NOT NULL,
    slot_key TEXT NOT NULL REFERENCES public.content_calendar(slot_key) ON DELETE CASCADE,
    format_id TEXT NOT NULL,
    fact_payload_json JSONB NOT NULL,
    lines_json JSONB NOT NULL, -- ordered list of {beat_id, speaker, start_sec, end_sec, text_en, text_te, emotion, chart_overlay}
    fact_validation_passed BOOLEAN NOT NULL DEFAULT FALSE,
    validation_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Video Scenes (Scene & Character Blocking)
CREATE TABLE IF NOT EXISTS public.video_scenes (
    id BIGSERIAL PRIMARY KEY,
    scene_id TEXT UNIQUE NOT NULL,
    script_id TEXT NOT NULL REFERENCES public.video_scripts(script_id) ON DELETE CASCADE,
    scene_index INTEGER NOT NULL,
    beat_id TEXT NOT NULL,
    character_id TEXT NOT NULL REFERENCES public.video_characters(character_id),
    expression_tag TEXT NOT NULL DEFAULT 'neutral',
    background_key TEXT NOT NULL,
    camera_framing TEXT NOT NULL DEFAULT 'medium_closeup_9x16',
    reference_asset_path TEXT,
    start_sec NUMERIC NOT NULL,
    end_sec NUMERIC NOT NULL,
    overlay_json JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_scenes_script ON public.video_scenes(script_id);

-- 6. Video Generation Jobs & Human Approval Queue
CREATE TABLE IF NOT EXISTS public.video_jobs (
    id BIGSERIAL PRIMARY KEY,
    job_id TEXT UNIQUE NOT NULL,
    slot_key TEXT NOT NULL REFERENCES public.content_calendar(slot_key) ON DELETE CASCADE,
    script_id TEXT NOT NULL REFERENCES public.video_scripts(script_id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'remotion_local',
    provider_job_id TEXT,
    status TEXT NOT NULL DEFAULT 'QUEUED', -- QUEUED | RENDERING | AWAITING_APPROVAL | APPROVED | REJECTED | PUBLISHED | FAILED
    output_mp4_path TEXT,
    duration_sec NUMERIC,
    error_message TEXT,
    reviewed_by TEXT,
    review_notes TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Video Assets (Audio stems, Scene frames, Rendered MP4s)
CREATE TABLE IF NOT EXISTS public.video_assets (
    id BIGSERIAL PRIMARY KEY,
    asset_id TEXT UNIQUE NOT NULL,
    job_id TEXT NOT NULL REFERENCES public.video_jobs(job_id) ON DELETE CASCADE,
    asset_kind TEXT NOT NULL, -- audio_en | audio_te | scene_frame | subtitle_srt | final_mp4 | thumbnail
    character_id TEXT,
    file_path TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Video Analytics
CREATE TABLE IF NOT EXISTS public.video_analytics (
    id BIGSERIAL PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES public.video_jobs(job_id) ON DELETE CASCADE,
    platform TEXT NOT NULL, -- youtube_shorts | instagram_reels
    external_video_id TEXT,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    comments INTEGER NOT NULL DEFAULT 0,
    avg_retention_pct NUMERIC DEFAULT 0.0,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
