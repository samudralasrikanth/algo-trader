"""Exercise schedule semantics without running TTS or FFmpeg."""
from datetime import datetime
from email.message import Message
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nexus_video.local_studio.server import Handler, STUDIO, Studio, owner_token_valid, validate_topic
from nexus_video.local_studio.studio_production import caption_cues, timestamp
from nexus_video.local_studio.social import SocialAccounts
from nexus_video.local_studio.pipeline import Pipeline, public_snapshot, check_public_url
from nexus_video.local_studio.persistence import CreatorPersistence


class CreatorStudioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.studio = Studio(root / "runtime", root / "outputs", start_worker=False)
        self.plan = json.loads((STUDIO / "plan.json").read_text())

    def tearDown(self):
        self.temp.cleanup()

    def schedule(self, **changes):
        value = {"enabled": True, "time": "17:00", "timezone": "America/New_York",
                 "startDate": "2026-12-20", "topics": self.plan}
        value.update(changes)
        self.studio.update_schedule(value)

    def test_runs_due_topic_once_and_persists_claim(self):
        self.schedule()
        self.studio.tick(datetime.fromisoformat("2026-12-20T21:59:00+00:00"))
        self.assertEqual(len(self.studio.state["jobs"]), 0)
        self.studio.tick(datetime.fromisoformat("2026-12-20T22:00:00+00:00"))
        self.studio.tick(datetime.fromisoformat("2026-12-20T22:01:00+00:00"))
        self.assertEqual(len(self.studio.state["jobs"]), 1)
        self.assertEqual(self.studio.state["jobs"][0]["topic"]["title"], self.plan[0]["title"])
        restored = Studio(self.studio.runtime, self.studio.outputs, start_worker=False)
        restored.tick(datetime.fromisoformat("2026-12-20T22:05:00+00:00"))
        self.assertEqual(len(restored.state["jobs"]), 1)
        self.assertEqual(restored.state["jobs"][0]["status"], "failed")

    def test_paused_schedule_and_missed_dates(self):
        self.schedule(enabled=False)
        self.studio.tick(datetime.fromisoformat("2026-12-20T23:00:00+00:00"))
        self.assertFalse(self.studio.state["jobs"])
        self.schedule()
        self.studio.tick(datetime.fromisoformat("2026-12-22T23:00:00+00:00"))
        self.assertEqual(len(self.studio.state["jobs"]), 1)
        self.assertEqual(self.studio.state["jobs"][0]["topic"]["day"], 3)

    def test_timezone_adjusts_for_daylight_saving(self):
        self.schedule(startDate="2027-03-13")
        slots = self.studio.slots()
        self.assertTrue(slots[0]["at"].endswith("-05:00"))
        self.assertTrue(slots[1]["at"].endswith("-04:00"))

    def test_edited_scripts_are_snapshotted_and_upload_tokens_restricted(self):
        topic = dict(self.plan[0], script="An edited opening. A useful step. Save this idea.")
        self.studio.enqueue(topic)
        topic["script"] = "Changed again"
        self.assertNotEqual(self.studio.state["jobs"][0]["topic"]["script"], topic["script"])
        with self.assertRaises(ValueError):
            self.studio.enqueue(self.plan[0], {"video": "../../secret.mp4"})
        with self.assertRaises(ValueError):
            validate_topic(dict(self.plan[0], script=""))

    def test_captions_preserve_text_and_measured_boundaries(self):
        sentence = "One two three four five six seven eight nine ten eleven twelve."
        cues = caption_cues([{"start": 1, "end": 7, "text": sentence}])
        self.assertEqual(" ".join(c["text"] for c in cues), sentence)
        self.assertEqual(cues[0]["start"], 1)
        self.assertEqual(cues[-1]["end"], 7)
        self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:])))
        self.assertEqual(timestamp(61.25), "00:01:01,250")

    def test_cinematic_mode_accepts_local_render_without_api_credentials(self):
        value = validate_topic(dict(self.plan[0], visualMode="cinematic"))
        self.assertEqual(value["visualMode"], "cinematic")
        from nexus_video.local_studio.cinematic_sample import finish
        # The generated reference directory is intentionally excluded from Git.
        reference = self.studio.outputs / "reference"
        reference.mkdir()
        (reference / "script.json").write_text(json.dumps({"script": self.plan[0]["script"]}))
        with patch("nexus_video.local_studio.cinematic_sample.REFERENCE", reference):
            with self.assertRaisesRegex(ValueError, "original kitchen script"):
                finish(dict(value, script="An unrelated script."), self.studio.outputs / "invalid", lambda *args: None)
        self.assertFalse((self.studio.outputs / "invalid").exists())

    def test_full_film_cannot_silently_fall_back_to_short_preview(self):
        from nexus_video.local_studio.cinematic_full import finish, status
        current = status()
        item = dict(self.plan[0], visualMode="cinematic40", script=current["script"])
        with patch("nexus_video.local_studio.cinematic_full.status", return_value={**current, "missing":["02-sort.mp4","03-measure.mp4"]}):
            with self.assertRaisesRegex(ValueError, "40-second film needs"):
                finish(item, self.studio.outputs / "full", lambda *args: None)
        self.assertFalse((self.studio.outputs / "full").exists())

    def test_social_status_never_returns_secrets_and_oauth_state_is_required(self):
        social = SocialAccounts(self.studio.runtime, 8000)
        social.configure({"YOUTUBE_CLIENT_ID": "test-client", "YOUTUBE_CLIENT_SECRET": "private-test-secret"})
        self.assertNotIn("private-test-secret", json.dumps(social.status()))
        authorization = social.start("youtube")
        self.assertIn("youtube.readonly", authorization["url"])
        self.assertNotIn("youtube.upload", authorization["url"])
        with self.assertRaises(ValueError):
            social.callback("youtube", "state=forged&code=test")
        self.assertEqual(social.path.stat().st_mode & 0o777, 0o600)

    def test_meta_connect_records_only_verified_account_identity(self):
        social = SocialAccounts(self.studio.runtime, 8000)
        with patch("nexus_video.local_studio.social.request_json", return_value={"data": [
            {"id": "123", "name": "Test page", "instagram_business_account": {"id": "456", "username": "teststudio"}}]}):
            result = social.connect_token("private-meta-test-token")
        self.assertTrue(result["accounts"]["facebook"]["connected"])
        self.assertTrue(result["accounts"]["instagram"]["connected"])
        self.assertNotIn("private-meta-test-token", json.dumps(result))
        self.assertFalse(result["publishingEnabled"])

    def test_action_pipeline_claims_each_platform_once_and_redacts_local_data(self):
        pipeline = Pipeline(self.studio.runtime, self.studio.outputs, start_worker=False)
        date = json.loads((STUDIO / "daily-plans.json").read_text())["researchDate"]
        now = datetime.fromisoformat(date + "T22:00:00-05:00")
        self.assertEqual(len(pipeline.queue(now, immediate=True)), 3)
        self.assertEqual(pipeline.queue(now, immediate=True), [])
        job = pipeline.state["jobs"][0]
        job["internalError"] = "private-error-test"
        pipeline.configure({"PEXELS_API_KEY": "private-key-test"})
        public = public_snapshot(pipeline.state)
        self.assertTrue(9 <= len(public["research"]["topics"]) <= 15)
        self.assertEqual(len(public["jobs"]), 3)
        self.assertNotIn("private-error-test", json.dumps(public))
        self.assertNotIn("private-key-test", json.dumps(pipeline.snapshot()))
        self.assertNotIn("plan", public["jobs"][0])
        with self.assertRaises(ValueError):
            pipeline.approve(job["id"])

    def test_manual_publication_link_preserves_youtube_video_id(self):
        self.assertEqual(check_public_url("https://www.youtube.com/watch?v=rByX0qNJk8Y&tracking=123", "youtube"),
                         "https://www.youtube.com/watch?v=rByX0qNJk8Y")
        with self.assertRaises(ValueError):
            check_public_url("https://evil.example/shorts/abc", "youtube")

    def test_owner_token_and_worker_identity_are_private(self):
        self.assertFalse(owner_token_valid("wrong", self.studio.owner_token))
        self.assertTrue(owner_token_valid(self.studio.owner_token, self.studio.owner_token))
        persistence = CreatorPersistence(self.studio.runtime)
        self.assertEqual(persistence.mode, "local-fallback")
        self.assertEqual(persistence.worker_id, persistence.worker_id.strip())
        self.assertEqual(persistence.worker_token, persistence.worker_token.strip())
        self.assertEqual(persistence.runtime.joinpath("worker-token").stat().st_mode & 0o777, 0o600)

    def test_http_project_operations_reject_missing_owner_cookie(self):
        handler = object.__new__(Handler)
        handler.headers = Message()
        handler.headers["Host"] = "localhost:8000"
        handler.headers["Origin"] = "http://localhost:8000"
        handler.path = "/api/studio/pipeline"
        handler.studio = self.studio
        self.assertFalse(handler.allowed_request(require_auth=True))
        handler.headers["Cookie"] = f"creator_owner={self.studio.owner_token}"
        self.assertTrue(handler.allowed_request(require_auth=True))

    def test_material_edit_clears_approval(self):
        pipeline = Pipeline(self.studio.runtime, self.studio.outputs, start_worker=False)
        job = {"id": "edit-test", "status": "waiting_footage", "events": [], "plan": {"shots": [{"asset": "shot-00", "seconds": 2}]},
               "assets": {"shot-00": {"source": "", "license": "", "type": "pending"}}, "approval": {"status": "approved"}}
        pipeline.state["jobs"].append(job)
        pipeline.invalidate_approval(pipeline._find("edit-test"), "Changed action clip")
        self.assertEqual(pipeline._find("edit-test")["approval"]["status"], "invalidated")


if __name__ == "__main__":
    unittest.main()
