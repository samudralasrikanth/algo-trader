"""Owner-scoped Creator Studio persistence with a local compatibility fallback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> dict[str, str]:
    values: dict[str, str] = {}
    path = ROOT / ".env"
    if not path.is_file():
        return values
    for line in path.read_text(errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def setting(key: str) -> str:
    return os.environ.get(key) or _load_dotenv().get(key, "")


def deterministic_id(value: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"creator-studio:{value}"))


def material_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


class CreatorPersistence:
    """Mirror structured records to Supabase without moving media implicitly.

    The service key is read only by the server-side Mac worker. Browser access is
    expected to use Supabase Auth and the RLS policies in the migration.
    """

    def __init__(self, runtime: Path):
        self.runtime = runtime
        self.runtime.mkdir(parents=True, exist_ok=True)
        self.worker_id = self._read_or_create(runtime / "worker-id", lambda: f"mac-{secrets.token_hex(8)}")
        self.worker_token = self._read_or_create(runtime / "worker-token", lambda: secrets.token_urlsafe(32))
        self.url = setting("SUPABASE_URL").rstrip("/")
        self.key = setting("SUPABASE_SERVICE_ROLE_KEY")
        self.enabled = bool(self.url and self.key and setting("CREATOR_STUDIO_PERSISTENCE").lower() in ("1", "true", "yes"))
        self.last_error = ""

    @staticmethod
    def _read_or_create(path: Path, create):
        if path.is_file():
            return path.read_text().strip()
        value = create()
        path.write_text(value)
        path.chmod(0o600)
        return value

    @property
    def mode(self) -> str:
        return "supabase" if self.enabled else "local-fallback"

    def _request(self, table: str, method: str = "GET", query: str = "", body: Any = None, prefer: str = ""):
        if not self.enabled:
            return []
        request = Request(f"{self.url}/rest/v1/{table}{query}", method=method,
                          headers={"apikey": self.key, "Authorization": f"Bearer {self.key}",
                                   "Content-Type": "application/json", **({"Prefer": prefer} if prefer else {})},
                          data=json.dumps(body).encode() if body is not None else None)
        try:
            with urlopen(request, timeout=12) as response:
                raw = response.read()
                return json.loads(raw) if raw else []
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            self.last_error = f"{type(error).__name__}: persistence request failed"
            return None

    def _upsert(self, table: str, row: dict[str, Any], conflict: str = "id") -> bool:
        result = self._request(table, "POST", f"?on_conflict={conflict}", [row], "resolution=merge-duplicates,return=minimal")
        return result is not None

    def ensure_worker_record(self, owner_id: str | None = None) -> None:
        if not self.enabled or not owner_id:
            return
        token_hash = hashlib.sha256(self.worker_token.encode()).hexdigest()
        self._upsert("creator_worker_tokens", {"owner_id": owner_id, "token_hash": token_hash,
            "worker_id": self.worker_id, "scopes": ["jobs:claim", "jobs:update"], "is_active": True}, "token_hash")

    def upsert_job(self, job: dict[str, Any], owner_id: str | None = None) -> None:
        if not self.enabled:
            return
        owner_id = owner_id or setting("CREATOR_OWNER_ID")
        if not owner_id:
            return
        series_id = job.get("seriesId") or deterministic_id(f"series:{job.get('platform', 'general')}")
        project_id = job.get("projectId") or deterministic_id(f"project:{job.get('id')}")
        version_id = job.get("versionId") or deterministic_id(f"version:{job.get('id')}:1")
        dialogue = job.get("plan", {}).get("dialogue", job.get("topic", {}).get("script", ""))
        scenes = job.get("plan", {}).get("shots", [])
        self._upsert("creator_series", {"id": series_id, "owner_id": owner_id,
            "name": job.get("seriesName", "Smart Living Studio"), "niche": job.get("platform", "general"),
            "automation_mode": "review"})
        self._upsert("creator_projects", {"id": project_id, "owner_id": owner_id, "series_id": series_id,
            "title": job.get("title", "Creator Studio project"), "status": "in_production", "current_version_id": version_id})
        self._upsert("creator_project_versions", {"id": version_id, "owner_id": owner_id, "project_id": project_id,
            "version_number": 1, "script": dialogue, "scenes": scenes,
            "metadata": {"localJobId": job.get("id")}, "material_hash": material_hash({"dialogue": dialogue, "scenes": scenes})},
            "project_id,version_number")
        status = job.get("status", "queued")
        status = {"preparing": "rendering", "complete": "ready", "submitted": "processing", "publishing": "uploading"}.get(status, status)
        self._upsert("creator_jobs", {"id": deterministic_id(f"job:{job.get('id')}"), "owner_id": owner_id,
            "series_id": series_id, "project_id": project_id, "version_id": version_id,
            "platform": job.get("platform"), "status": status,
            "attempts": int(job.get("attempts", 0)), "lease_owner": job.get("leaseOwner"),
            "lease_expires_at": job.get("leaseUntil"), "output_metadata": job.get("files", {}),
            "last_error": job.get("internalError") or job.get("error")})

    def upsert_generation_job(self, job: dict[str, Any], owner_id: str | None = None) -> None:
        """Persist an account-specific generation job using the shared schema."""
        if not self.enabled:
            return
        owner_id = owner_id or setting("CREATOR_OWNER_ID")
        if not owner_id:
            return
        series = job.get("series") or {}
        series_key = series.get("id") or job.get("seriesId") or "general"
        series_id = job.get("seriesId") or deterministic_id(f"series:{series_key}")
        project_id = job.get("projectId") or deterministic_id(f"generation-project:{job.get('id')}")
        version_id = job.get("versionId") or deterministic_id(f"generation-version:{job.get('id')}:1")
        destination = (series.get("destinations") or [{}])[0]
        plan = job.get("plan") or {}
        scenes = plan.get("shots") or []
        script = "\n".join(str(scene.get("text", "")) for scene in scenes)
        version_hash = material_hash({"script": script, "scenes": scenes, "title": plan.get("title")})
        self._upsert("creator_series", {"id": series_id, "owner_id": owner_id,
            "name": series.get("name", "Creator Studio"), "niche": series.get("niche", ""),
            "language": "en-US", "audience_region": "US", "format": "vertical_short",
            "duration_seconds": sum(int(scene.get("seconds", 10)) for scene in scenes) or 30,
            "voice_profile": {"narration": series.get("narration", "local"), "providerVoice": series.get("providerVoice", "")},
            "visual_style": series.get("visualStyle", ""), "research_sources": plan.get("sources", []),
            "daily_frequency": 1, "timezone": series.get("timezone", "Asia/Kolkata"),
            "automation_mode": "review", "is_active": bool(series.get("enabled", False))})
        if destination.get("platform") and destination.get("accountId"):
            self._upsert("creator_destinations", {"id": deterministic_id(f"destination:{destination['platform']}:{destination['accountId']}"),
                "owner_id": owner_id, "series_id": series_id, "platform": destination["platform"],
                "account_id": destination["accountId"], "account_name": destination.get("label", ""),
                "permissions": {}, "timezone": series.get("timezone", "America/New_York"),
                "publish_schedule": {"generationTime": series.get("generationTime", "09:00")},
                "automation_mode": "review", "connection_status": "unverified"},
                "owner_id,platform,account_id")
        self._upsert("creator_projects", {"id": project_id, "owner_id": owner_id, "series_id": series_id,
            "title": plan.get("title") or series.get("name", "Creator Studio original"),
            "status": "ready" if job.get("status") == "ready" else "in_production", "current_version_id": version_id})
        self._upsert("creator_project_versions", {"id": version_id, "owner_id": owner_id, "project_id": project_id,
            "version_number": 1, "script": script, "scenes": scenes,
            "metadata": {"localGenerationJobId": job.get("id"), "fiction": bool(plan.get("fiction"))},
            "material_hash": job.get("versionHash") or version_hash}, "project_id,version_number")
        for key, asset in (plan.get("assets") or {}).items():
            self._upsert("creator_assets", {"id": deterministic_id(f"asset:{job.get('id')}:{key}"), "owner_id": owner_id,
                "project_id": project_id, "version_id": version_id, "asset_kind": key,
                "availability": "browser_preview" if job.get("status") == "ready" else "mac_only",
                "local_path": asset.get("file"), "storage_path": None, "public_url": None,
                "rights": {"source": asset.get("source", ""), "license": asset.get("license", ""), "type": asset.get("type", "")},
                "metadata": {"providerTaskId": asset.get("providerTaskId")}})
        status = job.get("status", "queued")
        status = {"running": "rendering", "blocked": "failed", "failed": "failed"}.get(status, status)
        self._upsert("creator_jobs", {"id": deterministic_id(f"job:{job.get('id')}"), "owner_id": owner_id,
            "series_id": series_id, "project_id": project_id, "version_id": version_id,
            "platform": destination.get("platform"), "status": status,
            "attempts": int(job.get("attempts", 0)), "lease_owner": job.get("leaseOwner"),
            "lease_expires_at": job.get("leaseUntil"), "output_metadata": job.get("files", {}),
            "last_error": job.get("message") if status == "failed" else None})
        if destination.get("platform"):
            approval_status = "approved" if (job.get("approval") or {}).get("status") == "approved" else "pending"
            self._upsert("creator_approvals", {"id": deterministic_id(f"approval:{job.get('id')}:{job.get('versionHash') or version_hash}"),
                "owner_id": owner_id, "job_id": deterministic_id(f"job:{job.get('id')}"), "version_id": version_id,
                "material_hash": job.get("versionHash") or version_hash,
                "metadata": {"title": plan.get("title", ""), "caption": plan.get("postCaption", "")},
                "destinations": [destination], "schedule": {"date": job.get("date"), "generationTime": series.get("generationTime")},
                "status": approval_status, "approved_at": (job.get("approval") or {}).get("approvedAt")})

    def worker_event(self, job: dict[str, Any], event: str, status: str | None = None,
                     owner_id: str | None = None, details: dict[str, Any] | None = None) -> None:
        if not self.enabled or not owner_id:
            return
        self._request("creator_worker_runs", "POST", "", [{"owner_id": owner_id, "worker_id": self.worker_id,
            "job_id": deterministic_id(f"job:{job.get('id')}"), "event": event, "status": status,
            "details": details or {}}], "return=minimal")

    def claim(self, job: dict[str, Any], owner_id: str | None = None, lease_seconds: int = 900) -> bool:
        if not self.enabled or not owner_id:
            return True
        remote_id = deterministic_id(f"job:{job.get('id')}")
        now = datetime.now(timezone.utc)
        expires = (now + timedelta(seconds=lease_seconds)).isoformat()
        query = f"?id=eq.{remote_id}&status=in.(queued,claimed,rendering,interrupted)&or=(lease_expires_at.is.null,lease_expires_at.lt.{now.isoformat()})"
        result = self._request("creator_jobs", "PATCH", query, {"status": "claimed", "lease_owner": self.worker_id,
            "lease_expires_at": expires, "attempts": int(job.get("attempts", 0)) + 1}, "return=representation")
        return bool(result)

    def heartbeat(self, job: dict[str, Any], owner_id: str | None = None, lease_seconds: int = 900) -> None:
        if not self.enabled or not owner_id:
            return
        remote_id = deterministic_id(f"job:{job.get('id')}")
        expires = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat()
        self._request("creator_jobs", "PATCH", f"?id=eq.{remote_id}&lease_owner=eq.{self.worker_id}",
                      {"lease_expires_at": expires, "updated_at": datetime.now(timezone.utc).isoformat()}, "return=minimal")
