"""Durable, scheduled action-video production with public progress snapshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
import json
import os
from pathlib import Path
import re
import threading
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from . import action_video
from .persistence import CreatorPersistence, material_hash, setting as persistence_setting
from .studio_production import STUDIO, probe, run

ET = ZoneInfo("America/New_York")
SLOTS = {"youtube": ("09:00", "12:00"), "instagram": ("12:00", "16:00"), "facebook": ("15:00", "19:00")}
PLATFORMS = tuple(SLOTS)
ACTIVE = {"queued", "preparing", "rendering", "publishing"}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def json_write(path, value, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with os.fdopen(os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600 if private else 0o644), "w") as file:
        json.dump(value, file, indent=2)
    temporary.replace(path)


def check_public_url(url, platform):
    parsed = urlparse(str(url))
    allowed = {"youtube": {"www.youtube.com", "youtube.com", "youtu.be"},
               "facebook": {"www.facebook.com", "facebook.com"},
               "instagram": {"www.instagram.com", "instagram.com"}}
    if parsed.scheme != "https" or parsed.hostname not in allowed[platform] or parsed.username or parsed.password or not parsed.path.strip("/"):
        raise ValueError("Enter a public video link from the selected platform")
    if platform == "youtube" and parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("Enter a valid YouTube video link")
        return f"https://www.youtube.com/watch?v={video_id}"
    return parsed._replace(query="", fragment="").geturl()


def public_snapshot(state):
    """Only explicit operational fields leave the local machine."""
    research = json.loads((STUDIO / "research.json").read_text())
    return {"updatedAt": state.get("updatedAt"), "heartbeatAt": state.get("heartbeatAt"), "research": research,
            "researchDate": research.get("asOf"), "enabled": state.get("enabled", True),
            "timezone": "America/New_York", "schedule": [{"platform": k, "prepare": v[0], "publish": v[1]} for k, v in SLOTS.items()],
            "jobs": [{"id": j["id"], "platform": j["platform"], "title": j["title"], "topicId": j["topicId"],
                      "date": j["date"], "scheduledAt": j["scheduledAt"], "publishAt": j["publishAt"],
                      "status": j["status"], "stage": j["stage"], "duration": j.get("duration"),
                      "footageReady": j.get("footageReady", 0), "shotCount": len(j["plan"]["shots"]),
                      "url": j.get("url"), "events": [{"at": e["at"], "stage": e["stage"], "message": e["message"]} for e in j["events"][-30:]]}
                     for j in reversed(state["jobs"][-30:])]}


class Pipeline:
    def __init__(self, runtime=None, outputs=None, start_worker=True, social=None):
        self.runtime = runtime or STUDIO / ".runtime"
        self.outputs = outputs or STUDIO / "generated"
        self.path = self.runtime / "pipeline.json"
        self.creds_path = self.runtime / "pipeline-credentials.json"
        self.sync_path = self.runtime / "status-sync.json"
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.executor = ThreadPoolExecutor(max_workers=1) if start_worker else None
        self.social = social
        self.persistence = CreatorPersistence(self.runtime)
        self.owner_id = persistence_setting("CREATOR_OWNER_ID") or None
        self.last_publication_check = None
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {"enabled": True, "jobs": []}
        self.sync_signature = None
        self.last_sync = None
        self.sync_error = None
        self.candidates = {}
        self.stock_checked = set()
        for job in self.state["jobs"]:
            if job["status"] in ACTIVE:
                job["status"] = "needs_review" if job["status"] == "publishing" else "interrupted"
                self._event(job, "interrupted", "Previous run stopped; review its saved files before retrying.")
        self.save()

    def save(self):
        self.state["updatedAt"] = stamp()
        json_write(self.path, self.state, private=True)

    def _event(self, job, stage, message):
        job["stage"] = stage
        job["events"].append({"at": stamp(), "stage": stage, "message": message})

    def event(self, job, stage, message, status=None, **values):
        with self.lock:
            if status:
                job["status"] = status
            job.update(values)
            self._event(job, stage, message)
            self.save()
            self.persistence.upsert_job(job, self.owner_id)
            self.persistence.worker_event(job, stage, job.get("status"), self.owner_id,
                                          {"message": message})
            self.persistence.heartbeat(job, self.owner_id)

    def credentials(self):
        return json.loads(self.creds_path.read_text()) if self.creds_path.exists() else {}

    def configure(self, values):
        allowed = ("PEXELS_API_KEY", "STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN", "STUDIO_INSTAGRAM_ACCESS_TOKEN", "STUDIO_INSTAGRAM_ACCOUNT_ID")
        with self.lock:
            config = self.credentials()
            for key in allowed:
                value = values.get(key)
                if value:
                    if not isinstance(value, str) or len(value) > 4000:
                        raise ValueError("Invalid credential")
                    config[key] = value.strip()
            json_write(self.creds_path, config, private=True)
        return self.snapshot()

    def setting(self, key):
        return self.credentials().get(key) or os.environ.get(key, "")

    def snapshot(self):
        with self.lock:
            result = public_snapshot(self.state)
            result["jobs"] = json.loads(json.dumps(list(reversed(self.state["jobs"][-30:]))))
            for job in result["jobs"]:
                job.pop("internalError", None)
                folder = self.outputs / job["id"]
                job["narrationAvailable"] = (folder / "narration.wav").is_file()
                job["videoAvailable"] = (folder / "video.mp4").is_file() and job["status"] in ("ready", "approved", "publishing", "submitted", "published", "needs_review")
                job["stockCandidates"] = {str(i): self.candidate_summary(self.candidates[(job["id"], i)])
                                          for i in range(len(job["plan"]["shots"])) if (job["id"], i) in self.candidates}
            result["sync"] = {"configured": self.sync_path.exists(), "lastSyncedAt": self.last_sync, "error": self.sync_error}
            result["credentials"] = {"pexels": bool(self.setting("PEXELS_API_KEY")), "facebook": bool(self.setting("STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN")),
                                     "instagram": bool(self.setting("STUDIO_INSTAGRAM_ACCESS_TOKEN") and self.setting("STUDIO_INSTAGRAM_ACCOUNT_ID"))}
            return result

    def _find(self, job_id):
        job = next((j for j in self.state["jobs"] if j["id"] == job_id), None)
        if not job:
            raise ValueError("Unknown production job")
        return job

    def invalidate_approval(self, job, reason="Material project edit"):
        if (job.get("approval") or {}).get("status") == "approved" or job.get("approvedVersionHash"):
            job["approval"] = {"status": "invalidated", "reason": reason, "invalidatedAt": stamp()}
            job["approvedVersionHash"] = None
            self._event(job, "approval", f"Approval invalidated: {reason}")

    def queue(self, now=None, immediate=False):
        """Claim a daily platform slot once using the current research plan."""
        now = (now or datetime.now(ET)).astimezone(ET)
        day = now.date().isoformat()
        daily = json.loads((STUDIO / "daily-plans.json").read_text())
        research = json.loads((STUDIO / "research.json").read_text())
        research_date = daily["researchDate"]
        self.state["researchDate"] = research_date
        if research_date != research["asOf"] or research_date != day:
            if immediate:
                raise ValueError("Refresh today's research and script plans before queueing.")
            return []
        topics = {t["id"]: t for t in research["topics"]}
        created = []
        with self.lock:
            for draft in daily["plans"]:
                platform = draft["platform"]
                if platform not in PLATFORMS or draft["topicId"] not in topics or topics[draft["topicId"]]["platform"] != platform:
                    raise ValueError("Daily plan must match a researched platform topic")
                start_time, post_time = SLOTS[platform]
                scheduled = datetime.combine(now.date(), time.fromisoformat(start_time), ET)
                if now < scheduled and not immediate:
                    continue
                job_id = f"action-{day}-{platform}"
                if any(j["id"] == job_id for j in self.state["jobs"]):
                    continue
                plan = {**draft, "assets": {}, "shots": []}
                for index, shot in enumerate(draft["shots"]):
                    asset = f"shot-{index:02}"
                    plan["assets"][asset] = {"file": asset + ".mp4", "source": "", "license": "", "type": "pending"}
                    plan["shots"].append({**shot, "asset": asset, "sourceStart": 0, "sourceEnd": shot.get("seconds", 8)})
                action_video.validate(plan)
                job = {"id": job_id, "date": day, "platform": platform, "topicId": draft["topicId"], "title": draft["title"],
                       "scheduledAt": scheduled.isoformat(), "publishAt": datetime.combine(now.date(), time.fromisoformat(post_time), ET).isoformat(),
                       "status": "queued", "stage": "research", "events": [], "plan": plan, "footageReady": 0,
                       "attempts": 0, "leaseOwner": None, "leaseUntil": None, "approval": None, "createdAt": stamp()}
                self._event(job, "research", "Selected a dated, sourced research topic and original action plan.")
                self._event(job, "queued", "Waiting for the local production worker.")
                self.state["jobs"].append(job)
                self.persistence.upsert_job(job, self.owner_id)
                created.append(job_id)
            if created:
                self.save()
        for job_id in created:
            if self.executor:
                self.executor.submit(self.prepare_job, job_id)
        return created

    def prepare_job(self, job_id):
        with self.lock:
            job = self._find(job_id)
            if job["status"] not in ("queued", "interrupted"):
                return
            if not self.persistence.claim(job, self.owner_id):
                self._event(job, "lease", "Another worker owns this production lease.")
                self.save()
                return
            job["attempts"] = int(job.get("attempts", 0)) + 1
            job["leaseOwner"] = self.persistence.worker_id
            job["leaseUntil"] = stamp()
        self.event(job, "script", "Original English dialogue and action prompts prepared.", status="preparing")
        folder = self.outputs / job_id
        try:
            _, _, duration, voice = action_video.prepare(job["plan"], folder,
                lambda stage, message: self.event(job, stage, message))
            self.event(job, "footage", "Narration and captions ready. Import matching licensed or generated moving footage for each shot.",
                       status="waiting_footage", duration=duration, voice=voice)
        except Exception as error:
            self.event(job, "failed", "Speech preparation failed. Check the local renderer and retry.", status="failed", internalError=str(error)[:500])

    def search(self, job_id, index):
        with self.lock:
            shots = self._find(job_id)["plan"]["shots"]
            if type(index) is not int or not 0 <= index < len(shots):
                raise ValueError("Invalid shot index")
            shot = shots[index]
        key = self.setting("PEXELS_API_KEY")
        if not key:
            raise ValueError("Add a free Pexels API key first, or import your own footage.")
        url = "https://api.pexels.com/v1/videos/search?" + urlencode({"query": shot["query"], "orientation": "portrait", "per_page": 6})
        try:
            with urlopen(Request(url, headers={"Authorization": key, "Accept": "application/json"}), timeout=20) as response:
                payload = json.load(response)
        except OSError:
            raise ValueError("Pexels could not return candidates. Check your free API key and connection.") from None
        with self.lock:
            self.candidates[(job_id, index)] = payload.get("videos", [])
        return self.candidate_summary(payload.get("videos", []))

    @staticmethod
    def candidate_summary(items):
        return [{"id": item["id"], "duration": item["duration"], "url": item["url"], "image": item.get("image"),
                 "author": item["user"]["name"], "source": item["user"]["url"]} for item in items]

    def find_stock(self, job_id):
        job = self._find(job_id)
        if job["status"] != "waiting_footage":
            return
        try:
            count = 0
            for index, shot in enumerate(job["plan"]["shots"]):
                if not job["plan"]["assets"][shot["asset"]]["source"]:
                    count += len(self.search(job_id, index))
            message = f"Free stock search returned {count} candidates. Review their actions before import."
        except Exception:
            message = "Automatic stock search could not finish. Check the key or search per shot."
        with self.lock:
            if job["status"] == "waiting_footage":
                self.event(job, "footage", message)

    def use_candidate(self, job_id, index, candidate_id, start, end=None):
        with self.lock:
            item = next((x for x in self.candidates.get((job_id, index), []) if x["id"] == candidate_id), None)
        if not item:
            raise ValueError("Search for the footage again, then review and select a candidate")
        variants = [x for x in item.get("video_files", []) if x.get("file_type") == "video/mp4" and x.get("width") and x.get("height")]
        if not variants:
            raise ValueError("No MP4 rendition is available")
        variant = min(variants, key=lambda x: abs(min(x["width"], x["height"]) - 720))
        url = urlparse(variant["link"])
        if url.scheme != "https" or url.hostname not in ("videos.pexels.com", "images.pexels.com"):
            raise ValueError("Unexpected stock footage host")
        temporary = self.runtime / "uploads" / f"pexels-{job_id}-{index}-{candidate_id}.mp4"
        temporary.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urlopen(variant["link"], timeout=60) as response, temporary.open("wb") as file:
                if urlparse(response.geturl()).hostname not in ("videos.pexels.com", "images.pexels.com"):
                    raise ValueError("Unexpected stock footage download host")
                count = 0
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    count += len(block)
                    if count > 50 * 1024 * 1024:
                        raise ValueError("Choose a smaller stock video rendition")
                    file.write(block)
            return self.import_shot(job_id, index, temporary, {"source": item["url"], "license": "https://www.pexels.com/license/",
                "author": item["user"]["name"], "type": "licensed", "start": start, "end": end})
        finally:
            temporary.unlink(missing_ok=True)

    def import_shot(self, job_id, index, source, metadata):
        with self.lock:
            job = self._find(job_id)
            if job["status"] not in ("waiting_footage", "render_failed"):
                raise ValueError("This job is not awaiting footage")
            if type(index) is not int or not 0 <= index < len(job["plan"]["shots"]):
                raise ValueError("Invalid shot index")
            shot = job["plan"]["shots"][index]
            source_url, license_value = str(metadata.get("source", "")).strip(), str(metadata.get("license", "")).strip()
            if not source_url or not license_value or len(source_url) > 400 or len(license_value) > 300:
                raise ValueError("Record the footage source and license")
            info = probe(source)
            if not any(s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic") for s in info["streams"]):
                raise ValueError("Upload a moving video file")
            duration = float(info["format"]["duration"])
            start = float(metadata.get("start", 0))
            end = float(metadata.get("end") or min(duration, start + shot.get("seconds", 8)))
            slot = float(shot.get("seconds", 8))
            if start < 0 or end > duration + .03 or end <= start or not .55 <= slot / (end-start) <= 1.55:
                raise ValueError("Choose a valid source range close to the spoken shot duration")
            if metadata.get("type") not in ("ai", "licensed", "creator"):
                raise ValueError("Choose the source type")
            folder = self.outputs / job_id / "media"
            folder.mkdir(parents=True, exist_ok=True)
            asset = job["plan"]["assets"][shot["asset"]]
            # Use the original dimensions and retain provider markings. Normalise container for the editor.
            target = folder / asset["file"]
            run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:v:0", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(target)], timeout=240)
            asset.update(source=source_url, license=license_value, type=metadata["type"], author=str(metadata.get("author", ""))[:100])
            shot.update(sourceStart=start, sourceEnd=end)
            self.invalidate_approval(job, "Imported or replaced action footage")
            ready = sum(bool(a["source"]) for a in job["plan"]["assets"].values())
            self.event(job, "footage", f"Shot {index + 1} imported with source details ({ready}/{len(job['plan']['shots'])}).", footageReady=ready)
            if ready == len(job["plan"]["shots"]):
                self.event(job, "render", "All action clips available; queued automatic assembly.", status="rendering")
                if self.executor:
                    self.executor.submit(self.render_job, job_id)
        return self.snapshot()

    def render_job(self, job_id):
        job = self._find(job_id)
        folder = self.outputs / job_id
        try:
            action_video.render(job["plan"], folder / "media", folder, reuse_voice=True,
                                progress=lambda stage, message: self.event(job, stage, message))
            job["versionHash"] = material_hash({"plan": job["plan"], "files": job.get("files", {})})
            self.event(job, "ready", "MP4 decoded successfully. Review action continuity and captions before approval.", status="ready")
        except Exception as error:
            self.event(job, "failed", "Assembly failed. Review the source clips and retry.", status="render_failed", internalError=str(error)[:500])

    def record_publication(self, job_id, url):
        job = self._find(job_id)
        if job["status"] not in ("ready", "approved", "submitted", "needs_review"):
            raise ValueError("Only a finished production can be marked published")
        url = check_public_url(url, job["platform"])
        self.event(job, "published", "Public video link recorded by the creator.", status="published", url=url)
        return self.snapshot()

    def approve(self, job_id, hosted_url=None, publish_now=False):
        job = self._find(job_id)
        if job["status"] != "ready":
            raise ValueError("Finish and review the video before approving publication")
        platform = job["platform"]
        if platform == "youtube" and (not self.social or not self.social.status()["youtubeUploadReady"]):
            raise ValueError("Connect the brand YouTube account with upload permission first")
        if platform == "facebook" and not self.setting("STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN"):
            raise ValueError("Configure the Smart Living Crafts Page publishing token first")
        if platform == "instagram" and (not self.setting("STUDIO_INSTAGRAM_ACCESS_TOKEN") or not self.setting("STUDIO_INSTAGRAM_ACCOUNT_ID") or not hosted_url):
            raise ValueError("Configure Instagram publishing credentials and the final hosted MP4 URL, or publish manually")
        version_hash = job.get("versionHash") or material_hash({"plan": job["plan"], "files": job.get("files", {})})
        job["approval"] = {"status": "approved", "versionHash": version_hash, "approvedAt": stamp(),
                           "destinations": [platform], "schedule": {"publishAt": job.get("publishAt")}}
        self.event(job, "approved", "Creator approved the final video for scheduled public publishing.", status="approved",
                   hostedUrl=hosted_url, approvedVersionHash=version_hash)
        if publish_now:
            self.start_publish(job)
        return self.snapshot()

    def start_publish(self, job):
        with self.lock:
            if job["status"] != "approved":
                return
            self.event(job, "publishing", "Starting official platform upload for the approved film.", status="publishing")
            if self.executor:
                self.executor.submit(self.publish_job, job["id"])

    def publish_job(self, job_id):
        from . import publishing
        job = self._find(job_id)
        video = self.outputs / job_id / "video.mp4"
        try:
            manifest = json.loads((video.parent / "sources.json").read_text())
            if not manifest["verification"]["decoded"] or not video.is_file():
                raise ValueError("The final video has not completed verification")
            progress = lambda stage, message: self.event(job, stage, message)
            if job["platform"] == "youtube":
                result = publishing.youtube(video, job["plan"], self.social, progress)
            elif job["platform"] == "facebook":
                result = publishing.facebook(video, job["plan"], self.setting, progress)
            else:
                result = publishing.instagram(video, job["plan"], self.setting, progress, job.get("hostedUrl"))
            external = result.get("url")
            self.event(job, "published" if result["published"] else "submitted", "Platform confirmed public publication." if result["published"] else "Upload submitted; awaiting platform processing confirmation.",
                       status="published" if result["published"] else "submitted", url=external if result["published"] else None, pendingUrl=external,
                       externalId=result["externalId"])
        except Exception as error:
            # An ambiguous network failure may already have created a post. Never retry automatically.
            self.event(job, "needs_review", "Publishing did not confirm completion. Check the correct platform before retrying.",
                       status="needs_review", internalError=str(error)[:300])

    def check_submitted(self):
        from . import publishing
        for job in self.state["jobs"]:
            if job["status"] == "submitted" and job.get("externalId"):
                try:
                    confirmed = publishing.check_published(job["platform"], job["externalId"], self.social, self.setting)
                    if confirmed:
                        url = confirmed if isinstance(confirmed, str) else job.get("pendingUrl")
                        self.event(job, "published", "Platform processing completed and public status verified.", status="published", url=url)
                except Exception:
                    pass

    def retry(self, job_id):
        job = self._find(job_id)
        if job["status"] in ("failed", "interrupted"):
            if job.get("footageReady") == len(job["plan"]["shots"]):
                self.event(job, "render", "Retrying local assembly.", status="rendering")
                if self.executor:
                    self.executor.submit(self.render_job, job_id)
            else:
                self.event(job, "queued", "Retrying local speech preparation.", status="queued")
                if self.executor:
                    self.executor.submit(self.prepare_job, job_id)
        elif job["status"] == "render_failed":
            self.event(job, "render", "Retrying local assembly.", status="rendering")
            if self.executor:
                self.executor.submit(self.render_job, job_id)
        else:
            raise ValueError("This production does not need a retry")
        return self.snapshot()

    def sync(self, heartbeat=False):
        if not self.sync_path.exists():
            return
        with self.lock:
            if heartbeat or not self.state.get("heartbeatAt"):
                self.state["heartbeatAt"] = stamp()
                self.save()
            payload = public_snapshot(self.state)
        signature = json.dumps(payload, sort_keys=True)
        if self.sync_signature == signature:
            return
        settings = json.loads(self.sync_path.read_text())
        url = settings["url"]
        if url != "https://nifty50-event-agent.netlify.app/api/creator/status":
            self.sync_error = "Invalid status endpoint configuration"
            return
        try:
            with urlopen(Request(url, data=signature.encode(), headers={"Content-Type": "application/json", "X-Creator-Status-Token": settings["token"]}), timeout=12) as response:
                if response.status != 200:
                    raise RuntimeError("Status sync rejected")
            self.sync_signature = signature
            self.last_sync = stamp()
            self.sync_error = None
        except Exception:
            self.sync_error = "Could not synchronize the hosted monitor; local history is saved."

    def scheduler(self):
        last_heartbeat = None
        while not self.stop.is_set():
            try:
                if self.state["enabled"]:
                    self.queue()
                    for job in list(self.state["jobs"]):
                        if job["status"] == "approved" and datetime.now(ET) >= datetime.fromisoformat(job["publishAt"]):
                            self.start_publish(job)
                    if self.executor and self.setting("PEXELS_API_KEY"):
                        waiting = [j for j in self.state["jobs"] if j["status"] == "waiting_footage"][-3:]
                        for job in waiting:
                            if job["id"] not in self.stock_checked:
                                self.stock_checked.add(job["id"])
                                self.executor.submit(self.find_stock, job["id"])
                current = datetime.now(timezone.utc)
                if self.last_publication_check is None or (current-self.last_publication_check).total_seconds() >= 120:
                    self.check_submitted()
                    self.last_publication_check = current
                heartbeat = last_heartbeat is None or (current - last_heartbeat).total_seconds() >= 900
                self.sync(heartbeat=heartbeat)
                if heartbeat:
                    last_heartbeat = current
            except Exception as error:
                print("Action pipeline scheduler:", str(error)[:250], flush=True)
            self.stop.wait(30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    if args.snapshot:
        path = STUDIO / ".runtime/pipeline.json"
        if path.exists():
            state = json.loads(path.read_text())
        else:
            state = {"enabled": True, "jobs": []}
        json_write(args.snapshot, public_snapshot(state))


if __name__ == "__main__":
    main()
