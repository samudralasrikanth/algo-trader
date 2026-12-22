"""Validate and optionally mirror the local Creator Studio ledger.

The default mode is dry-run. Pass --apply only after checking the summary. A
timestamped local backup is always created before remote writes. Credentials and
generated media are never read or uploaded by this script.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_video.local_studio.persistence import CreatorPersistence, setting


ALLOWED_STATUSES = {"queued", "preparing", "rendering", "waiting_footage", "ready", "approved", "publishing",
                    "submitted", "published", "failed", "interrupted", "render_failed", "needs_review"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("web_app/creator-studio/.runtime/pipeline.json"))
    parser.add_argument("--apply", action="store_true", help="mirror validated jobs to Supabase")
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_file():
        print(f"Source ledger not found: {source}", file=sys.stderr)
        return 2
    try:
        data = json.loads(source.read_text())
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            raise ValueError("jobs must be a list")
        for job in jobs:
            if not isinstance(job, dict) or not isinstance(job.get("id"), str) or not job.get("id"):
                raise ValueError("every job needs a string id")
            if job.get("status") not in ALLOWED_STATUSES:
                raise ValueError(f"unsupported status for {job.get('id')}")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Invalid local ledger: {error}", file=sys.stderr)
        return 2

    backup_dir = source.parent / "import-backups" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(source, backup_dir / source.name)
    print(f"Validated {len(jobs)} job records; backup: {backup_dir / source.name}")
    if not args.apply:
        print("Dry run only. Re-run with --apply to mirror structured records.")
        return 0
    if setting("CREATOR_STUDIO_PERSISTENCE").lower() not in ("1", "true", "yes") or not setting("CREATOR_OWNER_ID"):
        print("Set CREATOR_STUDIO_PERSISTENCE=1 and CREATOR_OWNER_ID before --apply", file=sys.stderr)
        return 2
    persistence = CreatorPersistence(source.parent)
    if persistence.mode != "supabase":
        print("Supabase persistence is not configured", file=sys.stderr)
        return 2
    for job in jobs:
        persistence.upsert_job(job, setting("CREATOR_OWNER_ID"))
    if persistence.last_error:
        print(f"Remote import had an error: {persistence.last_error}", file=sys.stderr)
        return 1
    print(f"Mirrored {len(jobs)} records to Supabase. Media remains Mac-only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
