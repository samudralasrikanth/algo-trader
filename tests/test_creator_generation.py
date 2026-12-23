"""Channel isolation, scheduling, costs, task recovery and real media assembly."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from nexus_video.local_studio.generation import Generation, validate_config, validate_plan
from nexus_video.local_studio.generation_providers import Runway, ProviderError
from nexus_video.local_studio.persistence import CreatorPersistence
from nexus_video.local_studio.studio_production import probe, run

ROOT = Path(__file__).resolve().parents[1]


class DailyGenerationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.g = Generation(self.root / 'runtime', self.root / 'outputs', start_worker=False)
        self.config = json.loads((ROOT / 'nexus_video/local_studio/generation.example.json').read_text())
        self.config.update(enabled=True, allowPaid=True)
        s = self.config['series'][0]
        s.update(enabled=True, startDate='2026-01-01', timezone='Asia/Kolkata', generationTime='09:00')
        s['destinations'][0]['accountId'] = 'UC-channel-a'
        self.now = datetime.now(timezone.utc).replace(hour=16)
        self.g.configure(self.config)

    def tearDown(self):
        self.g.stop.set()
        self.tmp.cleanup()

    def queue(self, series_id=None):
        return self.g.tick(self.now, series_id=series_id)

    def test_each_channel_requires_one_platform_and_account(self):
        c = deepcopy(self.config)
        c['series'][0]['destinations'].append({'platform': 'facebook', 'accountId': '123', 'label': 'Other'})
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            self.g.configure(c)
        c['series'][0]['destinations'] = []
        with self.assertRaises(ValueError):
            validate_config(c)

    def test_account_must_not_belong_to_multiple_series(self):
        c = deepcopy(self.config)
        other = deepcopy(c['series'][0])
        other['id'] = 'duplicate'
        c['series'].append(other)
        with self.assertRaisesRegex(ValueError, 'destination cannot'):
            self.g.configure(c)

    def test_channel_jobs_and_scripts_are_isolated_across_platforms(self):
        c = deepcopy(self.config)
        for i, platform in enumerate(('instagram', 'facebook'), 1):
            s = deepcopy(c['series'][0])
            s['id'] = platform + '-channel'
            s['name'] = platform + ' channel'
            s['destinations'] = [{'platform': platform, 'accountId': str(i), 'label': platform}]
            s['backlog'][0]['shots'][0]['text'] = 'A different original opening for ' + platform + '. Nobody expected the final photograph.'
            c['series'].append(s)
        self.g.configure(c)
        self.assertEqual(len(self.queue()), 3)
        jobs = self.g.state['jobs']
        self.assertEqual(len({j['scriptHash'] for j in jobs}), 3)
        self.assertTrue(all(len(j['series']['destinations']) == 1 for j in jobs))
        self.assertEqual(self.queue(), [])
        self.config['series'][0]['backlog'][0]['title'] = 'Edited later'
        self.assertNotEqual(jobs[0]['plan']['title'], 'Edited later')

    def test_same_script_is_not_reused_for_another_channel(self):
        c = deepcopy(self.config)
        other = deepcopy(c['series'][0])
        other['id'] = 'different-channel'
        other['destinations'] = [{'platform': 'facebook', 'accountId': '123', 'label': 'Facebook'}]
        other['backlog'][0]['title'] = 'Renamed title'
        c['series'].append(other)
        self.g.configure(c)
        self.queue()
        self.assertEqual(self.g.state['jobs'][1]['status'], 'blocked')
        self.assertIsNone(self.g.state['jobs'][1]['plan'])

    def test_no_repeat_after_restart_or_next_day(self):
        jid = self.queue()[0]
        restored = Generation(self.g.runtime, self.g.outputs, start_worker=False)
        self.assertEqual(restored.state['jobs'][0]['status'], 'interrupted')
        self.assertEqual(restored.tick(self.now), [])
        restored.tick(self.now + timedelta(days=1))
        self.assertIsNone(restored.state['jobs'][1]['plan'])
        self.assertEqual(restored.state['jobs'][1]['status'], 'blocked')
        self.assertEqual(self.g.path.stat().st_mode & 0o777, 0o600)

    def test_timezone_schedule_and_pauses(self):
        early = datetime.fromisoformat('2026-12-22T03:29:00+00:00')
        self.assertEqual(self.g.tick(early), [])
        self.assertEqual(len(self.g.tick(early + timedelta(minutes=1))), 1)
        c = deepcopy(self.config)
        c['enabled'] = False
        self.g.configure(c)
        self.assertEqual(self.g.tick(early + timedelta(days=1)), [])
        c['enabled'] = True
        c['series'][0]['enabled'] = False
        self.g.configure(c)
        self.assertEqual(self.g.tick(early + timedelta(days=1)), [])

    def test_generation_uses_shared_series_destination_job_and_lease_adapter(self):
        class RecordingPersistence:
            worker_id = 'test-worker'
            def __init__(self):
                self.jobs, self.events, self.claims, self.heartbeats = [], [], [], []
            def ensure_worker_record(self, owner_id):
                self.owner_id = owner_id
            def upsert_generation_job(self, job, owner_id):
                self.jobs.append(deepcopy(job))
            def worker_event(self, job, event, status, owner_id, details):
                self.events.append((job['id'], event, status))
            def claim(self, job, owner_id):
                self.claims.append(job['id'])
                return True
            def heartbeat(self, job, owner_id):
                self.heartbeats.append(job['id'])
        persistence = RecordingPersistence()
        g = Generation(self.root / 'shared-runtime', self.root / 'shared-output', start_worker=False,
                       persistence=persistence)
        g.configure(self.config)
        ids = g.tick(self.now)
        self.assertEqual(len(ids), 1)
        job = next(j for j in persistence.jobs if j['id'] == ids[0])
        self.assertEqual(job['series']['destinations'][0]['accountId'], 'UC-channel-a')
        self.assertTrue(job['seriesId'] and job['projectId'] and job['versionId'])
        g.produce(ids[0])
        self.assertEqual(persistence.claims, ids)
        self.assertTrue(persistence.heartbeats)
        self.assertTrue(any(event[1] == 'held' for event in persistence.events))

    def test_remote_generation_assets_remain_mac_only(self):
        class RecordingPersistence(CreatorPersistence):
            def __init__(self):
                self.enabled = True
                self.rows = []
            def _upsert(self, table, row, conflict='id'):
                self.rows.append((table, row))
                return True
        persistence = RecordingPersistence()
        jid = self.queue()[0]
        job = self.g._find(jid)
        job['status'] = 'ready'
        job['plan']['assets']['shot-00']['source'] = 'https://example.test/owned'
        persistence.upsert_generation_job(job, '00000000-0000-4000-8000-000000000001')
        assets = [row for table, row in persistence.rows if table == 'creator_assets']
        self.assertEqual(len(assets), 3)
        self.assertTrue(all(a['availability'] == 'mac_only' and a['storage_path'] is None for a in assets))

    def test_concurrent_queue_claims_one_slot(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: self.queue(), range(10)))
        self.assertEqual(sum(map(len, results)), 1)
        self.assertEqual(len(self.g.state['jobs']), 1)

    def test_budget_reservations_prevent_overspending(self):
        jid = self.queue()[0]
        job = self.g._find(jid)
        self.g.reserve(job)
        self.assertEqual(job['reservationPaise'], 19200)
        self.g.reserve(job)
        self.assertEqual(self.g.committed(job['budgetMonth']), 19200)
        self.g.state['config']['monthlyLimitPaise'] = 30000
        second = deepcopy(job)
        second.update(id='another-job', reservationPaise=0)
        self.g.state['jobs'].append(second)
        with self.assertRaisesRegex(ProviderError, 'Monthly'):
            self.g.reserve(second)
        self.assertEqual(second['reservationPaise'], 0)
        self.assertEqual(self.g.committed(job['budgetMonth']), 19200)

    def test_per_video_cap_blocks_without_provider_calls(self):
        self.g.state['config']['perVideoLimitPaise'] = 5000
        jid = self.queue()[0]
        with patch.dict(os.environ, {'RUNWAYML_API_SECRET': 'test'}, clear=True), patch('nexus_video.local_studio.generation_providers.request_json') as request:
            self.g.produce(jid)
        request.assert_not_called()
        self.assertEqual(self.g._find(jid)['reservationPaise'], 0)
        self.assertIn('per-video', self.g._find(jid)['message'])

    def test_paid_disabled_makes_no_requests(self):
        self.g.state['config']['allowPaid'] = False
        jid = self.queue()[0]
        with patch('nexus_video.local_studio.generation_providers.request_json') as request:
            self.g.produce(jid)
        request.assert_not_called()
        self.assertEqual(self.g._find(jid)['status'], 'blocked')
        self.assertEqual(self.g._find(jid)['reservationPaise'], 0)

    def test_missing_credentials_are_reported_without_reserving(self):
        jid = self.queue()[0]
        with patch.dict(os.environ, {}, clear=True):
            self.g.produce(jid)
        self.assertIn('RUNWAYML_API_SECRET', self.g._find(jid)['message'])
        self.assertEqual(self.g._find(jid)['reservationPaise'], 0)

    def test_errors_and_snapshots_do_not_expose_keys_or_task_outputs(self):
        jid = self.queue()[0]
        job = self.g._find(jid)
        job['providerTasks'] = {'test': {'id': 'secret-id', 'url': 'https://signed-url.example'}}
        with patch.dict(os.environ, {'RUNWAYML_API_SECRET': 'private-key'}):
            result = json.dumps(self.g.snapshot())
        self.assertNotIn('private-key', result)
        self.assertNotIn('signed-url', result)
        self.assertNotIn('secret-id', result)
        self.assertFalse(self.g.snapshot()['capabilities']['publishingEnabled'])

    def test_factual_scripts_require_sources_and_ai_fiction_only(self):
        c = deepcopy(self.config)
        c['series'][0]['fiction'] = False
        with self.assertRaisesRegex(ValueError, 'source links'):
            self.g.configure(c)
        c['series'][0]['backlog'][0]['sources'] = ['https://example.org/research']
        self.g.configure(c)
        c['series'][0]['scriptMode'] = 'fiction_ai'
        with self.assertRaisesRegex(ValueError, 'fiction only'):
            self.g.configure(c)

    def test_fiction_caption_and_scene_length_limits(self):
        s = self.config['series'][0]
        plan = deepcopy(s['backlog'][0])
        plan['postCaption'] = 'A short mystery'
        result = validate_plan(plan, s)
        self.assertTrue(result['postCaption'].startswith('Original fiction.'))
        plan['shots'][0]['text'] = 'word ' * 30
        with self.assertRaisesRegex(ValueError, '22 spoken words'):
            validate_plan(plan, s)

    def test_charges_are_idempotent_and_bounded(self):
        job = self.g._find(self.queue()[0])
        self.g.reserve(job)
        self.g.charge(job, 'image-0', 500)
        self.g.charge(job, 'image-0', 500)
        self.assertEqual(sum(job['charges'].values()), 500)
        with self.assertRaisesRegex(ProviderError, 'reserved'):
            self.g.charge(job, 'too-much', 20000)
        self.assertNotIn('too-much', job['charges'])

    def test_ambiguous_submission_does_not_resubmit(self):
        task = {}
        provider = Runway(task, lambda: None, lambda: None, key='test', poll_seconds=0)
        with patch('nexus_video.local_studio.generation_providers.request_json', side_effect=ProviderError('unknown')) as request:
            with self.assertRaises(ProviderError):
                provider.output('test', 'text_to_image', {'model': 'gen4_image'}, self.root / 'image.png', 500, lambda *a: None)
            with self.assertRaisesRegex(ProviderError, 'unknown result'):
                provider.output('test', 'text_to_image', {'model': 'gen4_image'}, self.root / 'image.png', 500, lambda *a: None)
        self.assertEqual(request.call_count, 1)

    def test_resume_polls_existing_task_and_reuses_download(self):
        task = {'providerTasks': {'test': {'id': 'provider-id', 'status': 'RUNNING'}}}
        provider = Runway(task, lambda: None, lambda: None, key='test', poll_seconds=0)
        target = self.root / 'image.png'
        with patch('nexus_video.local_studio.generation_providers.request_json', return_value={'status': 'SUCCEEDED', 'output': ['https://example.test/image.png']}) as request, patch('nexus_video.local_studio.generation_providers.download', side_effect=lambda _, path: path.write_bytes(b'test')):
            provider.output('test', 'text_to_image', {'model': 'gen4_image'}, target, 500, lambda *a: self.fail('must not charge again'))
            provider.output('test', 'text_to_image', {'model': 'gen4_image'}, target, 500, lambda *a: self.fail('must not charge again'))
        self.assertEqual(request.call_count, 1)
        self.assertIn('tasks/provider-id', request.call_args.args[0])
        self.assertEqual(task['providerTasks']['test']['status'], 'downloaded')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_real_30_second_render_with_test_pattern_and_audio_fixture(self):
        # A portable signal proves the audio path; it is not a narration or film sample.
        class FixtureProvider:
            def __init__(self, task, save, stop):
                self.task = task
            def narrate(self, plan, out, progress, reserve):
                for i, shot in enumerate(plan['shots']):
                    run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'sine=frequency={440 + i * 110}:sample_rate=24000:duration=4',
                        '-ac', '1', '-c:a', 'pcm_s16le', str(out / f'voice-{i:02}.wav')])
                return {'label': 'Synthetic tone test fixture; no speech', 'license': 'Fixture only', 'provider': 'fixture'}
            def moving_shot(self, shot, index, out, style, credit, reserve):
                target = out / f'fixture-motion-{index}.mp4'
                run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                    'testsrc2=s=180x320:r=24:d=10', '-an', '-c:v', 'libx264', '-threads', '2', '-preset', 'ultrafast', str(target)])
                return target
        self.g.provider_factory = FixtureProvider
        jid = self.queue()[0]
        self.g.produce(jid)
        job = self.g._find(jid)
        self.assertEqual(job['status'], 'ready', job['message'])
        video = self.g.outputs / jid / 'video.mp4'
        info = probe(video)
        self.assertAlmostEqual(float(info['format']['duration']), 30, places=1)
        self.assertEqual({s['codec_type'] for s in info['streams']}, {'video', 'audio'})
        manifest = json.loads((video.parent / 'sources.json').read_text())
        self.assertTrue(manifest['verification']['decoded'])
        self.assertEqual(manifest['verification']['dimensions'], [720,1280])
        self.assertFalse(manifest['captionsEmbedded'])
        self.assertIn('test fixture', manifest['voice'])
        self.assertIsNone(manifest['serviceCostUSD'])
        self.assertTrue(manifest['fiction'])
        releases = json.loads((video.parent / 'releases.json').read_text())
        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0]['accountId'], 'UC-channel-a')
        self.assertFalse(releases[0]['published'])
        self.assertEqual(releases[0]['status'], 'awaiting_review')
        self.assertTrue(self.g.snapshot()['jobs'][0]['files']['video'].endswith('/video.mp4'))


class GenerationApiTests(unittest.TestCase):
    def setUp(self):
        from functools import partial
        from http.server import ThreadingHTTPServer
        import threading
        from nexus_video.local_studio.server import Handler
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.g = Generation(root / 'runtime', root / 'outputs', start_worker=False)
        self.studio = type('StudioFixture', (), {'owner_token': 'test-owner-token'})()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler,
            studio=self.studio, social=None, pipeline=None, generation=self.g))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def request(self, path, body=None, headers=None):
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        request = Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type': 'application/json', 'X-Creator-Owner-Token': self.studio.owner_token, **(headers or {})})
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()

    def test_generation_api_returns_paused_defaults_and_accepts_config(self):
        status, body = self.request('/api/studio/generation')
        self.assertEqual(status, 200)
        config = json.loads(body)['config']
        self.assertFalse(config['enabled'])
        self.assertFalse(config['allowPaid'])
        config['monthlyLimitPaise'] = 50000
        status, body = self.request('/api/studio/generation/config', config)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['config']['monthlyLimitPaise'], 50000)
        self.assertEqual(self.request('/api/studio/generation/queue', {})[0], 200)
        self.assertEqual(self.g.state['jobs'], [])

    def test_invalid_config_and_unknown_job_are_errors(self):
        self.assertEqual(self.request('/api/studio/generation/config', {})[0], 400)
        self.assertEqual(self.request('/api/studio/generation/resume', {'jobId': 'missing'})[0], 400)

    def test_cross_origin_mutation_and_runtime_files_are_rejected(self):
        self.assertEqual(self.request('/api/studio/generation/config', {}, {'Origin': 'https://untrusted.example'})[0], 403)
        self.assertEqual(self.request('/creator-studio/.runtime/generation.json')[0], 404)

    def test_generation_page_and_assets_are_served(self):
        for path in ('index.html', 'generation.js', 'generation.css'):
            with self.subTest(path=path):
                status, body = self.request('/creator-studio/generation/' + path)
                self.assertEqual(status, 200)
                self.assertGreater(len(body), 100)


if __name__ == '__main__':
    unittest.main()
