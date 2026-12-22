"""Loopback-only Creator Studio API, durable render queue and daily scheduler."""
import argparse
import base64
import hmac
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import threading
from http.cookies import SimpleCookie
from urllib.parse import unquote, urlparse
import uuid
from zoneinfo import ZoneInfo

from .studio_production import STUDIO, capabilities, produce
from .social import SocialAccounts
from .pipeline import Pipeline
from .generation import Generation

RUNTIME = STUDIO / ".runtime"
OUTPUTS = STUDIO / "generated"
ET = ZoneInfo("America/New_York")


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def owner_token_valid(received, expected):
    return bool(received) and hmac.compare_digest(str(received), str(expected))


def validate_topic(value):
    if not isinstance(value, dict):
        raise ValueError("Choose a topic")
    result = {key: value.get(key) for key in ("day", "title", "category", "script", "visualPrompt", "shots", "products")}
    if type(result["day"]) is not int or not 1 <= result["day"] <= 10000:
        raise ValueError("Invalid topic day")
    for key, limit in (("title", 100), ("script", 1800), ("category", 80), ("visualPrompt", 2000)):
        if not isinstance(result[key], str) or not result[key].strip() or len(result[key]) > limit:
            raise ValueError(f"Provide {key} under {limit} characters")
    if len(result["script"].split()) > 220:
        raise ValueError("Keep scripts under 220 words")
    if not isinstance(result["products"], list) or len(result["products"]) > 20:
        raise ValueError("Too many products")
    if not isinstance(result["shots"], list):
        raise ValueError("Provide a shot plan")
    asset_day = value.get("assetDay", min(result["day"], 7))
    if type(asset_day) is not int or not 1 <= asset_day <= 7:
        raise ValueError("Choose one of the seven starter visuals")
    result["assetDay"] = asset_day
    result["visualMode"] = value.get("visualMode", "animation")
    if result["visualMode"] not in ("animation", "concept", "cinematic", "cinematic40"):
        raise ValueError("Choose cinematic, animation or concept visuals")
    return result


class Studio:
    def __init__(self, runtime=RUNTIME, outputs=OUTPUTS, start_worker=True):
        self.runtime, self.outputs = runtime, outputs
        runtime.mkdir(parents=True, exist_ok=True)
        outputs.mkdir(parents=True, exist_ok=True)
        (runtime / "uploads").mkdir(exist_ok=True)
        self.owner_token_path = runtime / "owner-token"
        if self.owner_token_path.exists():
            self.owner_token = self.owner_token_path.read_text().strip()
        else:
            self.owner_token = os.environ.get("CREATOR_STUDIO_OWNER_TOKEN") or secrets.token_urlsafe(32)
            self.owner_token_path.write_text(self.owner_token)
            self.owner_token_path.chmod(0o600)
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1) if start_worker else None
        self.stop = threading.Event()
        plan = json.loads((STUDIO / "plan.json").read_text())
        now = datetime.now(ET)
        first = now.date() + timedelta(days=now.time() >= time(17))
        self.path = runtime / "state.json"
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            "schedule": {"enabled": True, "time": "17:00", "timezone": "America/New_York",
                         "startDate": first.isoformat(), "topics": plan}, "jobs": []}
        for job in self.state["jobs"]:
            if job["status"] in ("queued", "running"):
                job.update(status="failed", stage="interrupted", error="Server stopped during this job. Use Retry.")
        self.save()

    def save(self):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state, indent=2))
        temporary.replace(self.path)

    def slots(self):
        setting = self.state["schedule"]
        zone = ZoneInfo(setting["timezone"])
        start = date.fromisoformat(setting["startDate"])
        hour, minute = map(int, setting["time"].split(":"))
        result = []
        for index, topic in enumerate(setting["topics"]):
            day = start + timedelta(days=index)
            instant = datetime.combine(day, time(hour, minute), zone)
            key = day.isoformat()
            jobs = [j for j in self.state["jobs"] if j.get("slotKey") == key]
            status = jobs[-1]["status"] if jobs else "missed" if day < datetime.now(zone).date() else "scheduled"
            result.append({"date": key, "at": instant.isoformat(), "title": topic["title"], "day": topic["day"],
                           "status": status, "jobId": jobs[-1]["id"] if jobs else None})
        return result

    def snapshot(self):
        with self.lock:
            slots = self.slots()
            now = datetime.now(timezone.utc)
            next_slot = next((s for s in slots if s["status"] == "scheduled" and
                              datetime.fromisoformat(s["at"]) >= now), None)
            return {"serverTime": utcnow(), "capabilities": capabilities(), "schedule": self.state["schedule"],
                    "slots": slots, "nextRun": next_slot if self.state["schedule"]["enabled"] else None,
                    "jobs": list(reversed(self.state["jobs"][-60:])), "schedulerRunning": not self.stop.is_set()}

    def update_schedule(self, value):
        if not isinstance(value, dict) or type(value.get("enabled")) is not bool:
            raise ValueError("Provide schedule enabled state")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(value.get("time", ""))):
            raise ValueError("Choose a valid generation time")
        if value.get("timezone") not in ("America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "Asia/Kolkata", "UTC"):
            raise ValueError("Choose a supported timezone")
        date.fromisoformat(value.get("startDate", ""))
        topics = value.get("topics")
        if not isinstance(topics, list) or not 1 <= len(topics) <= 31:
            raise ValueError("Schedule between one and 31 topics")
        topics = [validate_topic(topic) for topic in topics]
        with self.lock:
            self.state["schedule"] = {"enabled": value["enabled"], "time": value["time"],
                "timezone": value["timezone"], "startDate": value["startDate"], "topics": topics}
            self.save()

    def enqueue(self, topic, uploads=None, slot_key=None):
        topic = validate_topic(topic)
        uploads = uploads or {}
        if not isinstance(uploads, dict) or any(k not in ("image", "video", "audio") for k in uploads):
            raise ValueError("Invalid uploads")
        for token in uploads.values():
            if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{32}\.[a-z0-9]{1,5}", token) or not (self.runtime / "uploads" / token).is_file():
                raise ValueError("Upload the media again")
        with self.lock:
            if slot_key and any(j.get("slotKey") == slot_key for j in self.state["jobs"]):
                return None
            if sum(j["status"] in ("running", "queued") for j in self.state["jobs"]) >= 8:
                raise ValueError("Queue is full. Wait for existing videos to finish.")
            job = {"id": uuid.uuid4().hex, "title": topic["title"], "topic": topic,
                   "createdAt": utcnow(), "status": "queued", "stage": "queued", "progress": 0,
                   "message": "Waiting for the renderer", "uploads": uploads, "slotKey": slot_key,
                   "trigger": "daily schedule" if slot_key else "Generate Video"}
            self.state["jobs"].append(job)
            self.save()
        if self.executor:
            self.executor.submit(self.render, job["id"])
        return job.copy()

    def render(self, job_id):
        def update(**values):
            with self.lock:
                job.update(values)
                self.save()
        with self.lock:
            job = next(j for j in self.state["jobs"] if j["id"] == job_id)
        update(status="running", startedAt=utcnow())
        try:
            result = produce(job["topic"], self.outputs / job_id,
                lambda stage, percent, message: update(stage=stage, progress=percent, message=message),
                {kind: self.runtime / "uploads" / token for kind, token in job["uploads"].items()})
            prefix = f"/creator-studio/generated/{job_id}/"
            extras = {"scene": prefix + "scene.blend", "actions": prefix + "action-plan.json"} if (self.outputs / job_id / "scene.blend").exists() else {}
            update(status="complete", stage="complete", progress=100, completedAt=utcnow(),
                   message="MP4 ready for review", result=result,
                   files={**extras, **{name: prefix + filename for name, filename in {
                       "video": "video.mp4", "script": "script.txt", "captions": "captions.srt",
                       "sources": "sources.json", "poster": "poster.jpg", "narration": "narration.wav"}.items()}})
        except Exception as error:
            update(status="failed", stage="failed", error=str(error)[-2000:], message="Render failed. Review the error and retry.")

    def tick(self, now=None):
        with self.lock:
            setting = self.state["schedule"]
            if not setting["enabled"]:
                return
            now = now or datetime.now(timezone.utc)
            today = now.astimezone(ZoneInfo(setting["timezone"])).date().isoformat()
            for slot, topic in zip(self.slots(), setting["topics"]):
                if slot["date"] == today and now >= datetime.fromisoformat(slot["at"]):
                    self.enqueue(topic, slot_key=slot["date"])

    def scheduler(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception as error:
                print(f"Scheduler error: {error}", flush=True)
            self.stop.wait(10)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, studio, social, pipeline, generation=None, **kwargs):
        self.studio = studio
        self.social = social
        self.pipeline = pipeline
        self.generation = generation
        self.bootstrap_cookie = False
        super().__init__(*args, directory=str(STUDIO.parent), **kwargs)

    def log_message(self, format, *args):
        if "/social/callback/" not in self.path:
            super().log_message(format, *args)

    def json_response(self, value, status=200):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed_request(self, require_auth=False):
        host = urlparse("http://" + self.headers.get("Host", "")).hostname
        origin = self.headers.get("Origin")
        if host not in ("localhost", "127.0.0.1", "::1") or (origin and origin not in ("http://" + self.headers.get("Host", ""),)):
            return False
        if not require_auth:
            return True
        received = self.headers.get("X-Creator-Owner-Token", "")
        if not received:
            cookie = SimpleCookie()
            cookie.load(self.headers.get("Cookie", ""))
            received = cookie.get("creator_owner").value if cookie.get("creator_owner") else ""
        return owner_token_valid(received, self.studio.owner_token)

    def do_GET(self):
        is_api = self.path.startswith("/api/")
        if not self.allowed_request(require_auth=is_api):
            self.send_error(401 if is_api else 403)
            return
        if self.path == "/api/studio/status":
            self.json_response(self.studio.snapshot())
            return
        if self.path == "/api/studio/generation":
            self.json_response(self.generation.snapshot())
            return
            return
        if self.path == "/api/studio/generation":
            self.json_response(self.generation.snapshot())
            return
        if self.path == "/api/studio/pipeline":
            value = self.pipeline.snapshot()
            value["credentials"]["youtube"] = self.social.status()["youtubeUploadReady"]
            self.json_response(value)
            return
        if self.path == "/api/studio/cinematic40":
            from .cinematic_full import status
            self.json_response(status())
            return
        if self.path == "/api/studio/social/status":
            self.json_response(self.social.status())
            return
        if self.path.startswith("/api/studio/social/callback/"):
            target = urlparse(self.path)
            provider = target.path.rsplit("/", 1)[-1]
            try:
                self.social.callback(provider, target.query)
                self.send_response(303)
                self.send_header("Location", "/creator-studio/?connected=" + provider)
                self.end_headers()
            except (ValueError, KeyError):
                self.send_response(303)
                self.send_header("Location", "/creator-studio/?connection=failed")
                self.end_headers()
            return
        parts = Path(unquote(urlparse(self.path).path)).parts
        if any(part.startswith(".") for part in parts):
            self.send_error(404)
            return
        if self.path.startswith("/api/"):
            self.json_response({"error": "Unknown API route"}, 404)
            return
        self.bootstrap_cookie = True
        super().do_GET()

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://" + self.headers.get("Host", ""),):
            self.json_response({"error": "Cross-origin requests are not allowed"}, 403)
            return
        if not self.allowed_request(require_auth=True):
            self.json_response({"error": "Owner authentication required"}, 401)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 72 * 1024 * 1024:
                raise ValueError("Request must be under 72 MB")
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Send JSON")
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/studio/generation/config":
                self.json_response(self.generation.configure(body))
            elif self.path == "/api/studio/generation/queue":
                self.generation.tick(series_id=body.get("seriesId"))
                self.json_response(self.generation.snapshot())
            elif self.path == "/api/studio/generation/resume":
                self.json_response(self.generation.resume(body["jobId"]))
            elif self.path == "/api/studio/jobs":
                job = self.studio.enqueue(body.get("topic"), body.get("uploads"))
                self.json_response(job, 202)
            elif self.path == "/api/studio/pipeline/queue":
                self.pipeline.queue(immediate=True)
                self.json_response(self.pipeline.snapshot())
            elif self.path == "/api/studio/pipeline/enable":
                if type(body.get("enabled")) is not bool:
                    raise ValueError("Provide enabled state")
                with self.pipeline.lock:
                    self.pipeline.state["enabled"] = body["enabled"]
                    self.pipeline.save()
                self.json_response(self.pipeline.snapshot())
            elif self.path == "/api/studio/pipeline/config":
                self.json_response(self.pipeline.configure(body))
            elif self.path == "/api/studio/pipeline/search":
                self.json_response(self.pipeline.search(body["jobId"], body["index"]))
            elif self.path == "/api/studio/pipeline/candidate":
                self.json_response(self.pipeline.use_candidate(body["jobId"], body["index"], body["candidateId"], body.get("start", 0), body.get("end")))
            elif self.path == "/api/studio/pipeline/import":
                token = body.get("token", "")
                if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{32}\.(mp4|mov|webm)", token):
                    raise ValueError("Upload a video clip first")
                source = self.studio.runtime / "uploads" / token
                if not source.is_file():
                    raise ValueError("Upload the clip again")
                self.json_response(self.pipeline.import_shot(body["jobId"], body["index"], source, body["metadata"]))
            elif self.path == "/api/studio/pipeline/retry":
                self.json_response(self.pipeline.retry(body["jobId"]))
            elif self.path == "/api/studio/pipeline/approve":
                self.json_response(self.pipeline.approve(body["jobId"], body.get("hostedUrl"), body.get("publishNow") is True))
            elif self.path == "/api/studio/pipeline/publication":
                self.json_response(self.pipeline.record_publication(body["jobId"], body["url"]))
            elif self.path == "/api/studio/schedule":
                self.studio.update_schedule(body)
                self.json_response(self.studio.snapshot())
            elif self.path == "/api/studio/uploads":
                kind = body.get("kind")
                suffix = Path(str(body.get("filename", ""))).suffix.lower()
                allowed = {"image": {".jpg", ".jpeg", ".png", ".webp"},
                           "video": {".mp4", ".mov", ".webm"}, "audio": {".wav", ".mp3", ".m4a", ".aiff"}}
                if suffix not in allowed.get(kind, set()):
                    raise ValueError("Unsupported media format")
                data = base64.b64decode(body.get("data", ""), validate=True)
                if not data or len(data) > 50 * 1024 * 1024:
                    raise ValueError("Use media under 50 MB")
                token = uuid.uuid4().hex + suffix
                path = self.studio.runtime / "uploads" / token
                path.write_bytes(data)
                path.with_suffix(suffix + ".json").write_text(json.dumps({"originalFilename": Path(str(body["filename"])).name,
                    "kind": kind, "uploadedAt": utcnow(), "source": "Creator uploaded media. Permission is creator supplied."}))
                self.json_response({"token": token}, 201)
            elif self.path == "/api/studio/social/config":
                self.json_response(self.social.configure(body))
            elif self.path == "/api/studio/cinematic40/import":
                from .cinematic_full import import_clip
                token = body.get("token", "")
                if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{32}\.[a-z0-9]{1,5}", token):
                    raise ValueError("Upload the source clip first")
                source = self.studio.runtime / "uploads" / token
                if not source.is_file():
                    raise ValueError("Upload the source clip again")
                self.json_response(import_clip(body.get("clip"), source))
            elif self.path == "/api/studio/social/connect":
                self.json_response(self.social.start(body.get("provider"), publish=body.get("publish") is True))
            elif self.path == "/api/studio/social/verify":
                provider = body.get("provider")
                if provider not in ("youtube", "meta"):
                    raise ValueError("Choose YouTube or Meta")
                self.json_response(self.social.verify(provider))
            elif self.path == "/api/studio/social/token":
                self.json_response(self.social.connect_token(body.get("token")))
            else:
                self.json_response({"error": "Unknown API route"}, 404)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RuntimeError) as error:
            self.json_response({"error": str(error)}, 400)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.bootstrap_cookie:
            self.send_header("Set-Cookie", f"creator_owner={self.studio.owner_token}; HttpOnly; SameSite=Strict; Path=/")
        if self.path.endswith((".html", ".js", ".css")) or self.path.endswith("/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler, bind_and_activate=False)
    # Claim the port before touching durable state. A second launch must not
    # interrupt jobs owned by the already-running server.
    server.server_bind()
    studio = Studio()
    social = SocialAccounts(studio.runtime, args.port)
    pipeline = Pipeline(studio.runtime, studio.outputs, social=social)
    generation = Generation(studio.runtime, studio.outputs)
    if not studio.state.get("actionPipelineMigration"):
        studio.state["schedule"]["enabled"] = False
        studio.state["actionPipelineMigration"] = True
        studio.save()
    server.RequestHandlerClass = partial(Handler, studio=studio, social=social, pipeline=pipeline, generation=generation)
    server.server_activate()
    threading.Thread(target=studio.scheduler, daemon=True).start()
    threading.Thread(target=pipeline.scheduler, daemon=True).start()
    threading.Thread(target=generation.scheduler, daemon=True).start()
    print(f"Creator Studio running at http://localhost:{args.port}/creator-studio/", flush=True)
    print("Daily generation runs while this process is running. Schedule and jobs are saved on disk.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        studio.stop.set()
        pipeline.stop.set()
        generation.stop.set()
        server.server_close()
        studio.executor.shutdown(wait=True)
        pipeline.executor.shutdown(wait=True)
        generation.executor.shutdown(wait=True)


if __name__ == "__main__":
    main()
