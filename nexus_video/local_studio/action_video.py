"""Assemble short real-motion videos from a script and a time-coded shot list.

The editor uses local Mithi and FFmpeg. Footage may be licensed, creator-shot,
or generated in a free service. Each shot requires video and provenance.
"""
import argparse
import hashlib
import json
import textwrap
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .studio_production import FONT, caption_cues, probe, run, timestamp, voice_setup

FPS = 24


def font(size):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


def voice_for(plan):
    choice = plan.get("voice", "auto")
    if choice == "auto":
        choice = "satvik" if plan.get("tone") == "direct" else "charvi"
    if choice not in ("charvi", "satvik"):
        raise ValueError("Voice must be auto, charvi or satvik")
    return choice


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def validate(plan):
    shots = plan.get("shots", [])
    if not 3 <= len(shots) <= 10:
        raise ValueError("Provide 3–10 spoken action shots")
    for shot in shots:
        if not all(str(shot.get(key, "")).strip() for key in ("name", "text", "action", "asset")):
            raise ValueError("Each shot needs its dialogue, visible action, label and asset")
        if shot["asset"] not in plan["assets"]:
            raise ValueError("Each action must have a declared source")
    if not plan.get("title") or not plan.get("brand"):
        raise ValueError("Provide a title and channel brand")
    voice_for(plan)


def prepare(plan, out, progress=None, narrator=None):
    """Synthesise each action separately, then derive the caption/shot timing."""
    validate(plan)
    out.mkdir(parents=True, exist_ok=True)
    voice = voice_for(plan)
    sentences = [shot["text"] for shot in plan["shots"]]
    write_json(out / "sentences.json", sentences)
    if narrator is not None:
        voice_info = narrator(plan, out, progress)
    else:
        model, python, available = voice_setup()
        if not available:
            raise RuntimeError("Install the free Mithi model and configure STUDIO_MITHI_MODEL/STUDIO_TTS_PYTHON")
        if progress:
            progress("voice", "Synthesizing local " + voice + " narration")
        run([str(python), str(Path(__file__).with_name("studio_voice.py")), "--model", str(model),
             "--segments", str(out / "sentences.json"), "--out", str(out), "--voice", voice], timeout=600)
        voice_info = {"label": f"Mithi v1 Flash / {voice} / English / local", "license": "Apache 2.0 model license"}
    write_json(out / "voice-info.json", voice_info)
    timeline, edit, chunks = [], [], []
    cursor = 0
    for index, shot in enumerate(plan["shots"]):
        src = out / f"voice-{index:02}.wav"
        with wave.open(str(src), "rb") as pcm:
            natural = pcm.getnframes() / pcm.getframerate()
        frames = round(float(shot.get("seconds", natural + .3)) * FPS)
        slot = frames / FPS
        speed = max(1, natural / (slot - .22))
        if slot < 1 or speed > 1.27:
            raise ValueError(f"Shorten the dialogue or lengthen the action: {shot['name']} ({natural:.1f}s speech, {slot:.1f}s shot)")
        target = out / f"aligned-{index:02}.wav"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af",
             f"atempo={speed:.8f},adelay=80,apad,atrim=duration={slot:.9f}",
             "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(target)])
        start = cursor / FPS
        timeline.append({"start": start + .08, "end": min(start + slot - .1, start + .08 + natural / speed), "text": shot["text"]})
        edit.append({**shot, "start": start, "end": (cursor + frames) / FPS, "frames": frames,
                     "naturalVoiceSeconds": natural, "voiceTempo": speed})
        cursor += frames
        with wave.open(str(target), "rb") as pcm:
            samples = pcm.readframes(pcm.getnframes())
        sample_count = frames * 1000
        chunks.append(samples[:sample_count * 2].ljust(sample_count * 2, b"\0"))
    duration = cursor / FPS
    if not 30 <= duration <= 60:
        raise ValueError(f"Measured video duration is {duration:.1f}s. Adjust the script to 30–60 seconds.")
    with wave.open(str(out / "narration.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"".join(chunks))
    cues = caption_cues(timeline)
    (out / "script.txt").write_text("\n\n".join(sentences) + "\n")
    write_json(out / "script.json", plan)
    write_json(out / "sentence-timeline.json", timeline)
    write_json(out / "timeline.json", cues)
    write_json(out / "action-plan.json", {"voice": voice, "duration": duration, "shots": edit})
    (out / "captions.srt").write_text("\n\n".join(
        f"{i + 1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}" for i, c in enumerate(cues)) + "\n")
    print(f"Prepared {plan['brand']} narration: {duration:.2f}s, {voice}", flush=True)
    return edit, cues, duration, voice


def artwork(path, plan, shot, text):
    img = Image.new("RGBA", (720, 1280))
    draw = ImageDraw.Draw(img)
    accent = plan.get("accent", "#b9e69c")
    draw.rounded_rectangle((34, 42, 686, 165), radius=18, fill=(16, 32, 28, 218))
    draw.text((52, 56), plan["brand"].upper(), font=font(20), fill=accent)
    draw.text((52, 88), shot["name"], font=font(36), fill="white")
    if plan["assets"][shot["asset"]].get("type") == "ai":
        draw.text((52, 135), "AI-GENERATED FOOTAGE", font=font(13), fill="#e0e8da")
    if plan.get("fiction"):
        draw.text((52, 180), "ORIGINAL FICTION", font=font(17), fill="white")
    if text:
        lines = textwrap.wrap(text, 30)
        top = 960
        draw.rounded_rectangle((34, top - 12, 686, top + 43 * len(lines) + 10), radius=14, fill=(12, 20, 18, 224))
        for i, line in enumerate(lines):
            draw.text((52, top + i * 43), line, font=font(34), fill="white")
    img.save(path)


def render(plan, media, out, reuse_voice=False, progress=None):
    validate(plan)
    if reuse_voice:
        saved = json.loads((out / "script.json").read_text())
        def spoken_identity(value):
            return (value["title"], value["brand"], voice_for(value),
                    [(s["name"], s["text"], s["action"], s.get("seconds")) for s in value["shots"]])
        if spoken_identity(saved) != spoken_identity(plan):
            raise ValueError("The saved speech is for a different plan. Prepare it again.")
        timed = json.loads((out / "action-plan.json").read_text())
        shots = [{**timed_shot, **new_shot} for timed_shot, new_shot in zip(timed["shots"], plan["shots"])]
        duration, voice = timed["duration"], timed["voice"]
        cues = json.loads((out / "timeline.json").read_text())
    else:
        shots, cues, duration, voice = prepare(plan, out, progress)
    records = {}
    for key, asset in plan["assets"].items():
        path = media / asset["file"]
        if not path.is_file():
            raise ValueError(f"Missing moving footage for {key}: {asset['file']}")
        info = probe(path)
        video = next((s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
        if not video or float(info["format"]["duration"]) < 1:
            raise ValueError(f"{key} must be a moving video file")
        if not asset.get("source") or not asset.get("license"):
            raise ValueError(f"Document the source and rights for {key}")
        records[key] = {**asset, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "duration": float(info["format"]["duration"])}
    parts = []
    for index, shot in enumerate(shots):
        asset = records[shot["asset"]]
        a, b = float(shot["sourceStart"]), float(shot["sourceEnd"])
        slot = shot["end"] - shot["start"]
        ratio = slot / (b - a) if b > a else 0
        if a < 0 or b > asset["duration"] + .03 or not .55 <= ratio <= 1.55:
            raise ValueError(f"Choose a matching action clip of suitable length: {shot['name']}")
        base = f"trim=start={a}:end={b},setpts=(PTS-STARTPTS)*{ratio:.8f}"
        if shot.get("crop") == "left-square":
            base += ",crop=ih:ih:0:0"
        base += ",scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0x142c25,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=0.12,format=yuv420p"
        args = ["ffmpeg", "-v", "error", "-y", "-i", str(media / asset["file"])]
        header = out / f"overlay-{index:02}-header.png"
        artwork(header, plan, shot, "")
        args += ["-i", str(header)]
        filters = [f"[0:v]{base}[base]", "[base][1:v]overlay[v0]"]
        previous, cue_number = "v0", 0
        for cue in cues:
            if shot["start"] <= cue["start"] < shot["end"]:
                cue_number += 1
                pic = out / f"overlay-{index:02}-{cue_number:02}.png"
                artwork(pic, plan, shot, cue["text"])
                args += ["-i", str(pic)]
                label = f"v{cue_number}"
                filters.append(f"[{previous}][{cue_number + 1}:v]overlay=enable='gte(t,{cue['start']-shot['start']:.6f})*lt(t,{cue['end']-shot['start']:.6f})'[{label}]")
                previous = label
        part = out / f"part-{index:02}.mp4"
        run(args + ["-filter_complex_threads", "1", "-filter_complex", ";".join(filters), "-map", f"[{previous}]",
                    "-frames:v", str(shot["frames"]), "-an", "-c:v", "libx264", "-threads", "3", "-preset", "veryfast",
                    "-crf", "19", "-pix_fmt", "yuv420p", str(part)], timeout=240)
        parts.append(part)
        print(f"Rendered {plan['brand']} shot {index + 1}/{len(shots)}: {shot['name']}", flush=True)
        if progress:
            progress("render", f"Edited shot {index + 1} of {len(shots)}: {shot['name']}")
    concat = out / "parts.txt"
    concat.write_text("\n".join(f"file '{p.name}'" for p in parts) + "\n")
    target = out / "video.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(out / "narration.wav"),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "48000",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", str(duration), str(target)], timeout=240)
    if progress:
        progress("verify", "Checking all frames, captions and audio/video durations")
    info = probe(target)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    if (int(video["nb_frames"]) != round(duration * FPS) or abs(float(audio["duration"]) - duration) > .1 or
            abs(float(video["duration"]) - duration) > .05):
        raise RuntimeError("Export duration or frame count is incorrect")
    run(["ffmpeg", "-v", "error", "-i", str(target), "-f", "null", "-"], timeout=240)
    run(["ffmpeg", "-v", "error", "-y", "-ss", "2", "-i", str(target), "-frames:v", "1", str(out / "poster.jpg")])
    voice_info = json.loads((out / "voice-info.json").read_text()) if (out / "voice-info.json").exists() else {
        "label": f"Mithi v1 Flash / {voice} / English / local", "license": "Apache 2.0 model license"}
    write_json(out / "sources.json", {"title": plan["title"], "platform": plan["platform"], "voice": voice_info["label"], "voiceLicense": voice_info["license"], "sources": records,
        "actionTiming": shots, "captionTiming": "Speech clip boundaries measured; phrase timings interpolated inside each line.",
        "backgroundAudio": "None; original footage audio discarded", "serviceCostUSD": 0,
        "verification": {"duration": duration, "frames": int(video["nb_frames"]), "dimensions": [video["width"], video["height"]], "audioDuration": float(audio["duration"]), "decoded": True}})
    write_json(out / "script.json", plan)
    write_json(out / "action-plan.json", {"voice": voice, "duration": duration, "shots": shots})
    for path in parts + list(out.glob("overlay-*.png")) + [concat]:
        path.unlink()
    print(f"Verified {target}: {duration:.2f}s, {video['nb_frames']} frames", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--media", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--reuse-voice", action="store_true")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.prepare_only:
        prepare(plan, args.out)
    else:
        render(plan, args.media, args.out, reuse_voice=args.reuse_voice)


if __name__ == "__main__":
    main()
