"""Explicit paid adapters. Task creation is never retried after an unknown result."""
import base64
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class ProviderError(RuntimeError):
    pass


def request_json(url, key, body=None, runway=False):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if runway:
        headers["X-Runway-Version"] = "2024-11-06"
    try:
        with urlopen(Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers), timeout=60) as response:
            return json.load(response)
    except HTTPError as error:
        # Provider bodies may echo submitted text or credentials. Keep logs minimal.
        raise ProviderError(f"Provider HTTP {error.code}; check account permissions, balance and request settings.") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise ProviderError("Provider response unavailable; submission may have succeeded. Reconcile before retrying.") from None


def download(url, target):
    host = urlparse(url).hostname or ""
    # These are task outputs returned by Runway, never arbitrary user URLs.
    if urlparse(url).scheme != "https" or not any(host == d or host.endswith('.' + d) for d in (
            "runwayml.com", "runway.com", "cloudfront.net", "amazonaws.com")):
        raise ProviderError("Unexpected provider output host; task retained for review.")
    temporary = target.with_suffix(target.suffix + '.download')
    try:
        with urlopen(url, timeout=90) as response, temporary.open('wb') as file:
            redirected = urlparse(response.geturl()).hostname or ""
            if redirected != host:
                raise ProviderError("Unexpected output redirect; task retained for review.")
            count = 0
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                count += len(block)
                if count > 100 * 1024 * 1024:
                    raise ProviderError("Provider output exceeds 100 MB limit.")
                file.write(block)
        if not count:
            raise ProviderError("Provider returned an empty output.")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


class Runway:
    """One persisted task per operation. Billing estimates are recorded by the caller."""
    def __init__(self, task, save, stop, key=None, poll_seconds=5, timeout=1200):
        self.task, self.save, self.stop = task, save, stop
        self.key = key or os.environ.get('RUNWAYML_API_SECRET', '')
        self.poll_seconds, self.timeout = poll_seconds, timeout
        if not self.key:
            raise ProviderError('Set RUNWAYML_API_SECRET on the worker.')

    def output(self, operation, endpoint, body, target, estimated_paise, reserve):
        record = self.task.setdefault('providerTasks', {}).get(operation)
        if not record:
            self.stop()
            reserve(operation, estimated_paise)
            record = {'status': 'submitting', 'model': body['model']}
            self.task['providerTasks'][operation] = record
            self.save()  # Crash after this point must never silently create another paid task.
            result = request_json('https://api.dev.runwayml.com/v1/' + endpoint, self.key, body, runway=True)
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', str(result.get('id', ''))):
                raise ProviderError('Task submission returned no usable ID; reconcile in the provider dashboard.')
            record.update(id=result['id'], status='submitted')
            self.save()
        if not record.get('id'):
            raise ProviderError('Previous submission has an unknown result. Check the provider dashboard before replacing this job.')
        if record.get('status') in ('FAILED', 'CANCELLED'):
            raise ProviderError('Provider task failed or was cancelled. Review before spending on another attempt.')
        if target.is_file() and record.get('status') == 'downloaded':
            return
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            self.stop()
            result = request_json('https://api.dev.runwayml.com/v1/tasks/' + record['id'], self.key, runway=True)
            record['status'] = result.get('status', 'UNKNOWN')
            self.save()
            if record['status'] == 'SUCCEEDED':
                urls = result.get('output', [])
                if not urls:
                    raise ProviderError('Task completed without output.')
                download(urls[0], target)
                record['status'] = 'downloaded'
                self.save()
                return
            if record['status'] in ('FAILED', 'CANCELLED'):
                raise ProviderError('Generation failed; inspect the saved task ID. No automatic paid retry was made.')
            time.sleep(self.poll_seconds)
        raise ProviderError('Generation is still pending; resume this job to poll the same task.')

    def narrate(self, plan, out, progress, reserve):
        for i, shot in enumerate(plan['shots']):
            if progress:
                progress('voice', f"Generating narration {i + 1}/{len(plan['shots'])}")
            audio = out / f'provider-voice-{i:02}.mp3'
            body = {'model': 'eleven_multilingual_v2', 'promptText': shot['text'],
                    'voice': {'type': 'runway-preset', 'presetId': plan.get('providerVoice', 'Maya')}}
            self.output(f'voice-{i}', 'text_to_speech', body, audio,
                        max(1, (len(shot['text']) + 49) // 50) * plan['creditPaise'], reserve)
            from .studio_production import run
            run(['ffmpeg', '-v', 'error', '-y', '-i', str(audio), '-ar', '24000', '-ac', '1',
                 str(out / f'voice-{i:02}.wav')])
        return {'label': 'Runway / Eleven Multilingual v2 / ' + plan.get('providerVoice', 'Maya'),
                'license': 'https://runway.com/terms-of-use', 'provider': 'runway'}

    def moving_shot(self, shot, index, out, style, credit_paise, reserve):
        image = out / f'keyframe-{index:02}.png'
        prompt = (style + '. ' + shot['action'] + '. Vertical cinematic composition. No captions or text.')[:1000]
        self.output(f'image-{index}', 'text_to_image', {'model': 'gen4_image', 'promptText': prompt,
                    'ratio': '720:1280'}, image, 5 * credit_paise, reserve)
        data = 'data:image/png;base64,' + base64.b64encode(image.read_bytes()).decode()
        target = out / f'motion-{index:02}.mp4'
        self.output(f'motion-{index}', 'image_to_video', {'model': 'gen4_turbo', 'promptImage': data,
                    'promptText': prompt, 'ratio': '720:1280', 'duration': 10}, target, 50 * credit_paise, reserve)
        return target


def draft_fiction(series, previous_titles, key=None):
    """Fresh fiction only. Factual videos use a supplied, sourced script backlog."""
    key = key or os.environ.get('OPENROUTER_API_KEY', '')
    if not key:
        raise ProviderError('Set OPENROUTER_API_KEY or add a complete script to the backlog.')
    instruction = ('Write one ORIGINAL fictional vertical short. Return a JSON object with title, postCaption, '
        'fiction=true, shots containing exactly three objects with name, text, action and query. '
        'Each scene is 10 seconds. Each narration is 12-20 words and must fit natural speech. '
        'A strong opening, clear escalation and a complete ending. Include detailed visible actions and consistent '
        'character descriptions. Never present this fictional story as a true event. No copied characters or stories. '
        'Do not repeat prior titles or premises. No markdown. All text in English.')
    result = request_json('https://openrouter.ai/api/v1/chat/completions', key, {
        'model': os.environ.get('STUDIO_DRAFT_MODEL', 'openai/gpt-4o-mini'),
        'messages': [{'role': 'system', 'content': instruction}, {'role': 'user', 'content': json.dumps({
            'niche': series['niche'], 'brief': series['brief'], 'visualStyle': series['visualStyle'],
            'previousTitles': previous_titles[-30:]})}], 'max_tokens': 1600,
        'response_format': {'type': 'json_object'}})
    try:
        value = json.loads(result['choices'][0]['message']['content'])
        if value.get('fiction') is not True:
            raise ValueError()
        return value
    except (KeyError, ValueError, TypeError):
        raise ProviderError('Draft provider returned an invalid story; job held for review.') from None
