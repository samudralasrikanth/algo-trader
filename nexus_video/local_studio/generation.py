"""Daily originals for independently configured platform channels.

Generation is independent of publication. All outputs stop at review. Runtime data
is private and restartable; this worker uses the existing single-process server.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime, time, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import action_video
from .generation_providers import ProviderError, Runway, draft_fiction
from .persistence import CreatorPersistence, deterministic_id, setting as persistence_setting, material_hash
from .pipeline import json_write
from .studio_production import STUDIO, voice_setup

PLATFORMS = ('youtube', 'instagram', 'facebook')
LIVE = ('queued', 'running')


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def money(value, maximum=100000000):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError('Costs must be whole paise within the supported range.')
    return value


def string(value, name, limit=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'Provide {name} under {limit} characters.')
    return value.strip()


def validate_plan(value, series):
    if not isinstance(value, dict):
        raise ValueError('Provide a script object.')
    title = string(value.get('title'), 'title', 100)
    caption = string(value.get('postCaption'), 'post caption', 2000)
    shots = value.get('shots')
    if not isinstance(shots, list) or len(shots) != 3:
        raise ValueError('This generation preset requires exactly three 10-second scenes.')
    normalized = []
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            raise ValueError('Invalid scene.')
        narration = string(shot.get('text'), 'scene narration', 400)
        if len(narration.split()) > 22:
            raise ValueError('Keep each 10-second scene to 22 spoken words or fewer.')
        normalized.append({'name': string(shot.get('name'), 'scene name', 80), 'text': narration,
            'action': string(shot.get('action'), 'visible action', 850),
            'query': string(shot.get('query'), 'visual search', 200), 'seconds': 10,
            'asset': f'shot-{i:02}', 'sourceStart': 0, 'sourceEnd': 10})
    fiction = series['fiction']
    sources = value.get('sources', [])
    if not isinstance(sources, list) or any(not isinstance(s, str) or not s.startswith('https://') or len(s) > 500 for s in sources):
        raise ValueError('Sources must be HTTPS links.')
    if not fiction and not sources:
        raise ValueError('Factual scripts need source links and editorial review before queueing.')
    if fiction and 'fiction' not in caption.lower():
        caption = 'Original fiction. ' + caption
    return {'title': title, 'postCaption': caption, 'fiction': fiction, 'sources': sources,
            'brand': series['name'], 'platform': 'multi', 'tone': 'conversational',
            'voice': 'charvi', 'shots': normalized,
            'assets': {s['asset']: {'file': s['asset'] + '.mp4'} for s in normalized}}


def validate_config(value):
    if not isinstance(value, dict) or type(value.get('enabled')) is not bool or type(value.get('allowPaid')) is not bool:
        raise ValueError('Provide enabled and allowPaid booleans.')
    month = money(value.get('monthlyLimitPaise'), 10000000)
    cap = money(value.get('perVideoLimitPaise'), month)
    # An explicit conversion allowance, not a live FX feed or verified invoice.
    credit = money(value.get('creditPaise', 100), 1000)
    if credit < 1:
        raise ValueError('Provide a nonzero price allowance per Runway credit.')
    series = value.get('series')
    if not isinstance(series, list) or len(series) > 100:
        raise ValueError('Configure up to 100 series.')
    result, ids, destinations = [], set(), set()
    for s in series:
        if not isinstance(s, dict):
            raise ValueError('Invalid series.')
        sid = s.get('id', '')
        if not isinstance(sid, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,59}', sid) or sid in ids:
            raise ValueError('Series IDs must be unique lowercase slugs.')
        ids.add(sid)
        if type(s.get('enabled')) is not bool or type(s.get('fiction')) is not bool:
            raise ValueError('Provide series enabled and fiction booleans.')
        zone = s.get('timezone', 'Asia/Kolkata')
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, TypeError, ValueError):
            raise ValueError('Use a valid time zone.') from None
        when = s.get('generationTime', '09:00')
        if not isinstance(when, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', when):
            raise ValueError('Generation time must be HH:MM.')
        date.fromisoformat(s.get('startDate', ''))
        choices = s.get('destinations', [])
        if not isinstance(choices, list) or len(choices) != 1:
            raise ValueError('Each channel series must have exactly one platform account. Create a separate series for every channel; videos are never cross-posted.')
        targets = []
        for d in choices:
            if not isinstance(d, dict) or d.get('platform') not in PLATFORMS:
                raise ValueError('Choose YouTube, Instagram or Facebook.')
            account = string(d.get('accountId'), 'destination account ID', 120)
            if not re.fullmatch(r'[A-Za-z0-9_.-]+', account):
                raise ValueError('Use the account ID, not an account URL or token.')
            key = (d['platform'], account)
            if key in destinations:
                raise ValueError('A destination cannot belong to two active series. Use a distinct series or account.')
            destinations.add(key)
            targets.append({'platform': d['platform'], 'accountId': account,
                'label': string(d.get('label'), 'account label', 100)})
        mode = s.get('scriptMode', 'backlog')
        if mode not in ('backlog', 'fiction_ai') or (mode == 'fiction_ai' and not s['fiction']):
            raise ValueError('AI drafting is currently available for original fiction only.')
        out = {k: s[k] for k in ('id', 'enabled', 'fiction')}
        out.update(name=string(s.get('name'), 'series name', 80), niche=string(s.get('niche'), 'niche', 160),
            brief=string(s.get('brief'), 'creative brief', 1800), visualStyle=string(s.get('visualStyle'), 'visual style', 150),
            timezone=zone, generationTime=when, startDate=s['startDate'], destinations=targets,
            scriptMode=mode, narration=s.get('narration', 'local'), providerVoice=s.get('providerVoice', 'Maya'))
        if out['narration'] not in ('local', 'runway') or not isinstance(out['providerVoice'], str) or not re.fullmatch(r'[A-Za-z]{1,40}', out['providerVoice']):
            raise ValueError('Choose local or Runway narration with a valid preset voice name.')
        backlog = s.get('backlog', [])
        if not isinstance(backlog, list) or len(backlog) > 90:
            raise ValueError('Backlog must contain at most 90 scripts.')
        out['backlog'] = [validate_plan(p, out) for p in backlog]
        result.append(out)
    return {'enabled': value['enabled'], 'allowPaid': value['allowPaid'], 'monthlyLimitPaise': month,
            'perVideoLimitPaise': cap, 'creditPaise': credit, 'series': result}


class Generation:
    def __init__(self, runtime=None, outputs=None, start_worker=True, provider_factory=Runway, persistence=None):
        self.runtime = Path(runtime or STUDIO / '.runtime')
        self.outputs = Path(outputs or STUDIO / 'generated')
        self.path = self.runtime / 'generation.json'
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.provider_factory = provider_factory
        self.persistence = persistence or CreatorPersistence(self.runtime)
        self.owner_id = persistence_setting("CREATOR_OWNER_ID") or None
        self.persistence.ensure_worker_record(self.owner_id)
        self.executor = ThreadPoolExecutor(max_workers=1) if start_worker else None
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            'config': {'enabled': False, 'allowPaid': False, 'monthlyLimitPaise': 200000,
                'perVideoLimitPaise': 20000, 'creditPaise': 100, 'series': []}, 'jobs': []}
        for job in self.state['jobs']:
            if job['status'] in LIVE:
                job.update(status='interrupted', message='Worker restarted. Resume to recover saved provider tasks.')
        self.save()

    def save(self):
        with self.lock:
            self.state['updatedAt'] = now_iso()
            json_write(self.path, self.state, private=True)

    def configure(self, value):
        config = validate_config(value)
        with self.lock:
            self.state['config'] = config
            self.save()
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            value = deepcopy(self.state)
        value['capabilities'] = {'runwayConfigured': bool(os.environ.get('RUNWAYML_API_SECRET')),
            'draftConfigured': bool(os.environ.get('OPENROUTER_API_KEY')), 'localVoice': voice_setup()[2],
            'worker': 'local', 'publishingEnabled': False}
        value['budget'] = {'month': datetime.now(ZoneInfo('Asia/Kolkata')).strftime('%Y-%m'),
            'basis': 'Conservative estimated commitments, not verified provider invoices',
            'committedPaise': self.committed(datetime.now(ZoneInfo('Asia/Kolkata')).strftime('%Y-%m'))}
        for job in value['jobs']:
            job.pop('providerTasks', None)
            folder = self.outputs / job['id']
            if job['status'] == 'ready' and (folder / 'video.mp4').is_file():
                job['files'] = {k: '/creator-studio/generated/' + job['id'] + '/' + f for k, f in {
                    'video': 'video.mp4', 'captions': 'captions.srt', 'sources': 'sources.json',
                    'script': 'script.txt', 'narration': 'narration.wav', 'releases': 'releases.json'}.items()}
        value['jobs'] = list(reversed(value['jobs'][-100:]))
        return value

    def committed(self, month):
        with self.lock:
            return sum(j.get('reservationPaise', 0) for j in self.state['jobs'] if j.get('budgetMonth') == month)

    def _find(self, job_id):
        job = next((j for j in self.state['jobs'] if j['id'] == job_id), None)
        if not job:
            raise ValueError('Unknown generation job.')
        return job

    def event(self, job, stage, message, status=None):
        with self.lock:
            job.update(stage=stage, message=message)
            if status:
                job['status'] = status
            job['events'].append({'at': now_iso(), 'stage': stage, 'message': message})
            self.save()
            self.persistence.upsert_generation_job(job, self.owner_id)
            self.persistence.worker_event(job, stage, job.get('status'), self.owner_id, {'message': message})
            self.persistence.heartbeat(job, self.owner_id)

    def tick(self, now=None, series_id=None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('Use a time-zone-aware clock.')
        created = []
        with self.lock:
            config = self.state['config']
            if not config['enabled']:
                return []
            if series_id and not any(s['id'] == series_id for s in config['series']):
                raise ValueError('Unknown series.')
            for s in config['series']:
                if not s['enabled'] or (series_id and s['id'] != series_id):
                    continue
                local = now.astimezone(ZoneInfo(s['timezone']))
                day = local.date().isoformat()
                if day < s['startDate'] or (not series_id and local.time() < time.fromisoformat(s['generationTime'])):
                    continue
                jid = 'daily-' + s['id'] + '-' + day
                if any(j['id'] == jid for j in self.state['jobs']):
                    continue
                previous = [j for j in self.state['jobs'] if j['series']['id'] == s['id']]
                if any(j['status'] in LIVE for j in previous):
                    continue
                month = now.astimezone(ZoneInfo('Asia/Kolkata')).strftime('%Y-%m')
                consumed = {j.get('scriptHash') for j in self.state['jobs'] if j.get('scriptHash')}
                plan = next((p for p in s['backlog'] if self.script_hash(p) not in consumed), None)
                blocked = 'No unused channel-specific script remains. Add an original script that has not been used for another channel.' if s['scriptMode'] == 'backlog' and not plan else None
                job = {'id': jid, 'date': day, 'series': deepcopy(s), 'plan': deepcopy(plan),
                    'status': 'blocked' if blocked else 'queued', 'stage': 'queue', 'message': blocked or 'Waiting for generation worker.',
                    'createdAt': now_iso(), 'budgetMonth': month, 'reservationPaise': 0, 'charges': {},
                    'providerTasks': {}, 'events': [], 'attempts': 0, 'creditPaise': config['creditPaise'],
                    'seriesId': deterministic_id(f"series:{s['id']}"),
                    'projectId': deterministic_id(f"generation-project:{jid}"),
                    'versionId': deterministic_id(f"generation-version:{jid}:1"),
                    'leaseOwner': None, 'leaseUntil': None, 'approval': None}
                if plan:
                    job['scriptHash'] = self.script_hash(plan)
                self.state['jobs'].append(job)
                self.persistence.upsert_generation_job(job, self.owner_id)
                created.append(jid)
            self.save()
        if self.executor:
            for jid in created:
                if self._find(jid)['status'] == 'queued':
                    self.executor.submit(self.produce, jid)
        return created

    @staticmethod
    def script_hash(plan):
        # Compare the spoken work, not just a renamed title.
        return hashlib.sha256(json.dumps([s['text'].strip().lower() for s in plan['shots']]).encode()).hexdigest()

    def check_enabled(self, job):
        with self.lock:
            c = self.state['config']
            current = next((s for s in c['series'] if s['id'] == job['series']['id']), None)
            if self.stop.is_set() or not c['enabled'] or not current or not current['enabled']:
                raise ProviderError('Generation paused. Resume the same job after enabling its series.')
            if not c['allowPaid']:
                raise ProviderError('Paid generation is disabled. Review estimated costs before enabling it.')

    def reserve(self, job):
        with self.lock:
            c = self.state['config']
            # Three 720p keyframes + three 10s Gen-4 Turbo clips + narration.
            # Fixed script length cap keeps this voice allowance conservative.
            estimate = (165 + (27 if job['series']['narration'] == 'runway' else 0)) * job['creditPaise']
            if job['series']['scriptMode'] == 'fiction_ai':
                estimate += 1000  # ₹10 allowance; actual OpenRouter charge remains separately unverified.
            if estimate > c['perVideoLimitPaise']:
                raise ProviderError('Estimated production exceeds the per-video spending limit.')
            if not job['reservationPaise']:
                if self.committed(job['budgetMonth']) + estimate > c['monthlyLimitPaise']:
                    raise ProviderError('Monthly production budget is insufficient; no new paid tasks submitted.')
                job['reservationPaise'] = estimate
                job['estimateBasis'] = 'Gen-4 Image 5 credits/frame; Gen-4 Turbo 5 credits/sec; voice 1 credit/50 characters. Verify provider prices before enabling.'
                self.save()

    def charge(self, job, operation, paise):
        with self.lock:
            self.check_enabled(job)
            if operation in job['charges']:
                return
            if job['budgetMonth'] != datetime.now(ZoneInfo('Asia/Kolkata')).strftime('%Y-%m'):
                raise ProviderError('This job belongs to a previous budget month. Review its costs before submitting additional paid tasks.')
            if sum(job['charges'].values()) + paise > job['reservationPaise']:
                raise ProviderError('Generation would exceed this job’s reserved estimate.')
            job['charges'][operation] = paise
            self.save()

    def produce(self, job_id):
        with self.lock:
            job = self._find(job_id)
            if job['status'] not in ('queued', 'interrupted', 'blocked', 'failed'):
                return
            if not self.persistence.claim(job, self.owner_id):
                self.event(job, 'lease', 'Another worker owns this production lease.', 'blocked')
                return
            job.update(status='running', attempts=job['attempts'] + 1)
            job['leaseOwner'] = self.persistence.worker_id
            self.save()
        try:
            self.check_enabled(job)
            if not os.environ.get('RUNWAYML_API_SECRET') and self.provider_factory is Runway:
                raise ProviderError('Set RUNWAYML_API_SECRET on the worker before generating paid media.')
            if job['series']['narration'] == 'local' and not voice_setup()[2]:
                raise ProviderError('Configure the existing Mithi model or select Runway narration.')
            if not job.get('plan') and not os.environ.get('OPENROUTER_API_KEY'):
                raise ProviderError('Set OPENROUTER_API_KEY for fresh fiction drafts or supply a script backlog.')
            self.reserve(job)
            if not job.get('plan'):
                if job.get('draftSubmission'):
                    raise ProviderError('Prior script request has an unknown result. Review it before another paid draft.')
                job['draftSubmission'] = True
                self.charge(job, 'script', 1000)
                self.save()
                self.event(job, 'script', 'Drafting a new original fictional short.')
                draft = draft_fiction(job['series'], [j.get('plan', {}).get('title', '') for j in self.state['jobs'] if j.get('plan')])
                job['plan'] = validate_plan(draft, job['series'])
                job['scriptHash'] = self.script_hash(job['plan'])
                if any(j['id'] != job_id and j.get('scriptHash') == job['scriptHash'] for j in self.state['jobs']):
                    raise ProviderError('Duplicate narration detected; review the draft.')
                self.save()
            plan = job['plan']
            plan.update(creditPaise=job['creditPaise'], providerVoice=job['series']['providerVoice'])
            folder = self.outputs / job_id
            folder.mkdir(parents=True, exist_ok=True)
            provider = self.provider_factory(job, self.save, lambda: self.check_enabled(job))
            progress = lambda stage, msg: self.event(job, stage, msg)
            charge = lambda op, cost: self.charge(job, op, cost)
            if not all((folder / f).is_file() for f in ('action-plan.json', 'script.json', 'narration.wav', 'captions.srt', 'timeline.json')):
                narrator = (lambda p, out, cb: provider.narrate(p, out, cb, charge)) if job['series']['narration'] == 'runway' else None
                self.event(job, 'voice', 'Preparing narration and measured caption timing.')
                action_video.prepare(plan, folder, progress, narrator=narrator)
            media = folder / 'media'
            media.mkdir(exist_ok=True)
            for i, shot in enumerate(plan['shots']):
                self.check_enabled(job)
                asset = plan['assets'][shot['asset']]
                target = media / asset['file']
                if target.is_file() and asset.get('source'):
                    continue
                self.event(job, 'visuals', f"Generating moving scene {i + 1}/3: {shot['name']}")
                clip = provider.moving_shot(shot, i, folder, job['series']['visualStyle'], job['creditPaise'], charge)
                info = action_video.probe(clip)
                duration = float(info['format']['duration'])
                if duration < 6.46 or not any(s['codec_type'] == 'video' for s in info['streams']):
                    raise ProviderError('Generated clip does not cover the scene. Review the saved task.')
                # Reuse existing range validation; do not loop unrelated clips to fill a shot.
                import shutil
                shutil.copyfile(clip, target)
                shot['sourceEnd'] = min(10, duration)
                asset.update(source='https://dev.runway.com/', license='https://runway.com/terms-of-use',
                    type='ai', author='Runway generated from original scene direction',
                    providerTaskId=job.get('providerTasks', {}).get(f'motion-{i}', {}).get('id'))
                self.save()
            self.check_enabled(job)
            self.event(job, 'render', 'Assembling motion, narration and captions into one original.')
            action_video.render(plan, media, folder, reuse_voice=True, progress=progress)
            manifest = json.loads((folder / 'sources.json').read_text())
            job['versionHash'] = material_hash({'script': '\n'.join(s['text'] for s in plan['shots']),
                'scenes': plan['shots'], 'title': plan['title']})
            manifest.update(fiction=plan['fiction'], researchSources=plan.get('sources', []),
                serviceCostUSD=None, costBasis='Estimated commitments; provider invoice not reconciled',
                reservedPaise=job['reservationPaise'], estimatedChargesPaise=sum(job['charges'].values()),
                providerTasks={k: {'id': v.get('id'), 'model': v.get('model')} for k, v in job['providerTasks'].items()})
            json_write(folder / 'sources.json', manifest)
            releases = [{'platform': d['platform'], 'accountId': d['accountId'], 'label': d['label'],
                'title': plan['title'], 'caption': plan['postCaption'], 'video': 'video.mp4',
                'status': 'awaiting_review', 'approval': None, 'published': False} for d in job['series']['destinations']]
            json_write(folder / 'releases.json', releases)
            with self.lock:
                job.update(releases=releases, completedAt=now_iso())
                self.event(job, 'review', 'Verified MP4 ready. Review scene quality and each destination before publication.', 'ready')
        except Exception as error:
            # No provider responses, signed URLs, request bodies or credentials in UI/logs.
            message = str(error) if isinstance(error, (ValueError, ProviderError)) else 'Generation failed. Inspect saved media and worker configuration, then resume.'
            self.event(job, 'held', message[:450], 'blocked')

    def resume(self, job_id):
        with self.lock:
            job = self._find(job_id)
            if job['status'] not in ('blocked', 'interrupted', 'failed'):
                raise ValueError('Only held or interrupted jobs can be resumed.')
            if job['attempts'] >= 5:
                raise ValueError('Attempt limit reached. Review configuration and retained provider tasks.')
            if not job.get('plan') and job['series']['scriptMode'] == 'backlog':
                raise ValueError('Add a new backlog script for the next slot. This slot has no script.')
            job['status'] = 'queued'
            self.save()
        if self.executor:
            self.executor.submit(self.produce, job_id)
        return self.snapshot()

    def scheduler(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception:
                # Keep the legacy pipeline operating if configuration needs attention.
                pass
            self.stop.wait(30)
