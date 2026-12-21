"""Assemble free browser-generated human footage with the saved female voice.

This module makes no network requests and has no paid service integration.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import textwrap

from PIL import Image, ImageDraw, ImageFont

from .studio_production import STUDIO, FONT, caption_cues, probe, run, timestamp

REFERENCE = STUDIO / "generated/cce696cb126a4314bf8000002fedec04"
PLAN = STUDIO / "cinematic-shot-plan.json"
RAW = STUDIO / "cinematic/raw"


def cinematic_overlay(path, caption):
    image = Image.new("RGBA", (720, 1280))
    draw = ImageDraw.Draw(image)
    font = lambda size: ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()
    draw.text((33, 46), "SMART LIVING STUDIO", font=font(22), fill="white",
              stroke_width=1, stroke_fill=(0, 0, 0, 140))
    draw.text((34, 79), "AI-GENERATED FOOTAGE", font=font(13), fill="#f4ead8",
              stroke_width=1, stroke_fill=(0, 0, 0, 120))
    lines = textwrap.wrap(caption, 29)
    top = 990
    draw.rounded_rectangle((28, top - 16, 692, top + len(lines) * 43 + 10), radius=12, fill=(12, 16, 15, 178))
    for index, line in enumerate(lines):
        draw.text((47, top + index * 43), line, font=font(34), fill="white")
    # The bottom 150 pixels stay clear so the provider's watermark remains visible.
    image.save(path)


def finish(item, out, progress, clips=None):
    plan = json.loads(PLAN.read_text())
    original = json.loads((REFERENCE / "script.json").read_text())
    if item["script"] != original["script"]:
        raise ValueError("This saved cinematic sample matches the original kitchen script. Use its script to rebuild, or prepare matching footage and narration for a new topic.")
    clips = clips or [RAW / "01-empty.mp4", RAW / "02-sort.mp4", RAW / "03-measure.mp4"]
    if len(clips) == 3 and Path(clips[0]).is_file() and not all(Path(p).is_file() for p in clips):
        return finish_preview(item, out, progress, Path(clips[0]), plan)
    if len(clips) != 3 or not all(Path(p).is_file() for p in clips):
        raise ValueError("Generate and download the three free cinematic clips first. See the free cinematic workflow in the page.")
    for clip in clips:
        info = probe(clip)
        video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
        if not video or float(video.get("duration", info["format"]["duration"])) < 7.9:
            raise ValueError("Each cinematic source clip must contain at least eight seconds of video")
    out.mkdir(parents=True, exist_ok=False)
    progress("editing", 10, "Matching realistic human actions to the existing female voice")
    for name in ("narration.wav", "script.txt", "script.json", "sentence-timeline.json", "captions.srt", "timeline.json"):
        shutil.copyfile(REFERENCE / name, out / name)
    (out / "shot-plan.json").write_text(json.dumps(plan, indent=2))
    parts = []
    for index, segment in enumerate(plan["editSegments"]):
        duration = (round(segment["end"] * 24) - round(segment["start"] * 24)) / 24
        rate = duration / (segment["sourceEnd"] - segment["sourceStart"])
        path = out / f"part-{index:02}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(clips[segment["clip"] - 1]), "-an", "-vf",
            f"trim=start={segment['sourceStart']}:end={segment['sourceEnd']},setpts=(PTS-STARTPTS)*{rate},"
            "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,"
            "setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=0.2,format=yuv420p",
            "-frames:v", str(round(duration * 24)), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(path)])
        parts.append(path)
        progress("editing", 15 + index * 8, f"Edited action {index + 1} of six to the speech timing")
    concat = out / "parts.txt"
    concat.write_text("\n".join("file '" + path.name + "'" for path in parts) + "\n")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
         "-c", "copy", "-movflags", "+faststart", str(out / "footage.mp4")])
    timeline = json.loads((out / "sentence-timeline.json").read_text())
    cues = caption_cues(timeline)
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(out / "footage.mp4"), "-i", str(out / "narration.wav")]
    for index, cue in enumerate(cues):
        image_path = out / f"caption-{index:02}.png"
        cinematic_overlay(image_path, cue["text"])
        command += ["-i", str(image_path)]
    filters = []
    previous = "0:v"
    for index, cue in enumerate(cues):
        output = f"v{index}"
        filters.append(f"[{previous}][{index + 2}:v]overlay=enable='gte(t,{cue['start']:.4f})*lt(t,{cue['end']:.4f})'[{output}]")
        previous = output
    progress("rendering", 72, "Adding the original female narration and synchronized captions")
    run(command + ["-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
        "-map", "[" + previous + "]", "-map", "1:a", "-t", "20.25",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=9,apad=pad_dur=0.3", "-ar", "48000",
        "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out / "video.mp4")])
    progress("verifying", 90, "Checking every frame, the voice track and export timing")
    run(["ffmpeg", "-v", "error", "-i", str(out / "video.mp4"), "-f", "null", "-"])
    info = probe(out / "video.mp4")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    if abs(float(video["duration"]) - float(audio["duration"])) > .15:
        raise ValueError("Audio and video durations differ")
    run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(out / "video.mp4"), "-frames:v", "1", str(out / "poster.jpg")])
    voice_hash = hashlib.sha256((REFERENCE / "narration.wav").read_bytes()).hexdigest()
    assert hashlib.sha256((out / "narration.wav").read_bytes()).hexdigest() == voice_hash
    verification = {"decodedAllFrames": True, "videoSeconds": float(video["duration"]),
        "audioSeconds": float(audio["duration"]), "width": video["width"], "height": video["height"],
        "originalVoicePreserved": True, "narrationSHA256": voice_hash}
    sources = {"visualType": "REALISTIC AI VIDEO", "provider": plan["provider"], "model": plan["model"],
        "projectUrl": plan["projectUrl"], "generatedOn": "2026-12-20", "serviceCostUSD": 0,
        "billing": "30 of the account's 50 free daily Flow credits used for three eight-second clips. No purchase or billable API request.",
        "sourceClips": [{"file": Path(clip).name, "sha256": hashlib.sha256(Path(clip).read_bytes()).hexdigest()} for clip in clips],
        "terms": "https://policies.google.com/terms", "providerCredits": "https://support.google.com/flow/answer/16526234",
        "watermark": "Required visible Flow watermark retained. No crop or watermark removal applied.",
        "character": "AI-generated fictional adult woman. No real-person likeness or third-party stock footage supplied.",
        "voice": "Existing Mithi v1 Flash / Charvi / English female recording, unchanged source WAV",
        "voiceSource": "https://huggingface.co/Oomni/mithi-v1-flash", "voiceLicense": "Apache-2.0 per saved provenance",
        "audioProcessing": "Original recording, loudness normalized in final mix. Native generator audio discarded.",
        "music": "None", "captionTiming": "Existing measured sentence boundaries. Phrase timing interpolated within sentences.",
        "humanReview": "Review hand and object continuity, motion accuracy and provider terms before commercial publication.",
        "verification": verification}
    (out / "sources.json").write_text(json.dumps(sources, indent=2))
    for path in parts + list(out.glob("caption-*.png")) + [concat]:
        path.unlink()
    return {"duration": float(video["duration"]), "voice": sources["voice"], "warning": None,
            "visualMode": "REALISTIC AI VIDEO", "verification": verification}


def finish_preview(item, out, progress, clip, plan):
    """Produce a self-contained short from the successfully exported clip.

    The other two exports are blocked by browser media security. No attempt is
    made to fetch those media through another route.
    """
    import wave
    source_timeline = json.loads((REFERENCE / "sentence-timeline.json").read_text())
    selected = [source_timeline[i] for i in (0, 1, 5)]
    out.mkdir(parents=True, exist_ok=False)
    progress("editing", 12, "Editing the available realistic footage with the original female voice")
    timeline = []
    cursor = 0.0
    expected_pcm = []
    with wave.open(str(REFERENCE / "narration.wav"), "rb") as source:
        with wave.open(str(out / "narration.wav"), "wb") as target:
            target.setparams(source.getparams())
            rate = source.getframerate()
            for sentence in selected:
                start, end = round(sentence["start"] * rate), round(sentence["end"] * rate)
                source.setpos(start)
                pcm = source.readframes(end - start)
                expected_pcm.append(pcm)
                target.writeframes(pcm)
                seconds = (end - start) / rate
                timeline.append({"start": cursor, "end": cursor + seconds, "text": sentence["text"]})
                silence = b"\0" * round(rate * .25) * source.getnchannels() * source.getsampwidth()
                expected_pcm.append(silence)
                target.writeframes(silence)
                cursor += seconds + .25
    with wave.open(str(out / "narration.wav"), "rb") as check:
        if check.readframes(check.getnframes()) != b"".join(expected_pcm):
            raise ValueError("The original voice excerpts changed during editing")
    duration = round((cursor + .3) * 24) / 24
    script = " ".join(s["text"] for s in selected)
    (out / "script.txt").write_text(script + "\n")
    (out / "script.json").write_text(json.dumps({**item, "script": script, "scope": "Short cinematic style review"}, indent=2))
    (out / "sentence-timeline.json").write_text(json.dumps(timeline, indent=2))
    (out / "shot-plan.json").write_text(json.dumps(plan, indent=2))
    cues = caption_cues(timeline)
    (out / "timeline.json").write_text(json.dumps(cues, indent=2))
    (out / "captions.srt").write_text("\n\n".join(f"{i+1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}" for i,c in enumerate(cues)) + "\n")
    # Retiming keeps the visible action beneath the matching speech. A short
    # final hold allows the existing closing line to finish without a new shot.
    run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-an", "-vf",
         f"setpts=(PTS-STARTPTS)*{duration / 8},fps=24,scale=720:1280,setsar=1,tpad=stop_mode=clone:stop_duration=0.3",
         "-t", str(duration), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out / "footage.mp4")])
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(out / "footage.mp4"), "-i", str(out / "narration.wav")]
    filters = []
    previous = "0:v"
    for index, cue in enumerate(cues):
        overlay_path = out / f"caption-{index:02}.png"
        cinematic_overlay(overlay_path, cue["text"])
        command += ["-i", str(overlay_path)]
        output = f"v{index}"
        filters.append(f"[{previous}][{index+2}:v]overlay=enable='gte(t,{cue['start']:.4f})*lt(t,{cue['end']:.4f})'[{output}]")
        previous = output
    progress("rendering", 65, "Rendering cinematic footage and the same female voice")
    run(command + ["-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
        "-map", f"[{previous}]", "-map", "1:a", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9,apad=pad_dur=0.3",
        "-t", str(duration), "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out / "video.mp4")])
    progress("verifying", 90, "Checking audio, caption timing and every video frame")
    run(["ffmpeg", "-v", "error", "-i", str(out / "video.mp4"), "-f", "null", "-"])
    info = probe(out / "video.mp4")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    if abs(float(video["duration"]) - float(audio["duration"])) > .15:
        raise ValueError("Audio/video timing check failed")
    run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(out / "video.mp4"), "-frames:v", "1", str(out / "poster.jpg")])
    verification = {"decodedAllFrames": True, "videoSeconds": float(video["duration"]),
        "audioSeconds": float(audio["duration"]), "width":video["width"], "height":video["height"],
        "sameVoiceRecording": True, "sourceNarrationSHA256":hashlib.sha256((REFERENCE / "narration.wav").read_bytes()).hexdigest()}
    warning = "Short style review. Two additional generated clips could not be exported because browser security blocked the media host. The full three-shot edit remains unfinished."
    sources = {"visualType":"REALISTIC AI VIDEO", "provider":plan["provider"], "model":plan["model"],
        "projectUrl":plan["projectUrl"], "sourceClip":clip.name,
        "sourceClipSHA256":hashlib.sha256(clip.read_bytes()).hexdigest(), "serviceCostUSD":0,
        "freeCreditsUsed":30, "freeCreditsRemainingAfterGeneration":20,
        "generationScope":"Three eight-second clips generated, first clip successfully exported and used in this sample",
        "watermark":"Original Flow watermark retained. Full source frame preserved.",
        "voice":"Excerpts from the existing Mithi Charvi English female recording. No replacement voice generated.",
        "voiceSource":"https://huggingface.co/Oomni/mithi-v1-flash", "voiceLicense":"Apache-2.0 per saved model provenance",
        "audioProcessing":"Original speech segments, concatenated with short pauses and loudness normalized in the final mix",
        "captionTiming":"Measured boundaries from the original speech clips. Phrase timing estimated within sentences.",
        "music":"None", "terms":"https://policies.google.com/terms", "providerCredits":"https://support.google.com/flow/answer/16526234",
        "warning":warning, "verification":verification}
    (out / "sources.json").write_text(json.dumps(sources, indent=2))
    for path in out.glob("caption-*.png"):
        path.unlink()
    return {"duration":float(video["duration"]), "voice":"Original Charvi female voice · edited excerpts", "warning":warning,
        "visualMode":"REALISTIC AI VIDEO", "verification":verification}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    item = json.loads((REFERENCE / "script.json").read_text())
    result = finish(item, args.out, lambda *values: print(*values, flush=True))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
