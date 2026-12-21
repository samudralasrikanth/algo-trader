"""Create a reviewable MP4 and sidecars using local tools and owned assets."""
import json
import hashlib
import math
import os
import re
import shutil
import subprocess
import textwrap
import wave
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

STUDIO = Path(__file__).resolve().parents[2] / "web_app" / "creator-studio"
FONT = next((p for p in ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
             if Path(p).exists()), None)


def run(command, timeout=240):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr[-1800:] or "Local media command failed")
    return result.stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", str(path)]))


def voice_setup():
    tools = STUDIO / ".runtime/tools"
    local_model = tools / "alien-mithi"
    local_python = tools / "alien-tts-env/bin/python"
    model = Path(os.environ.get("STUDIO_MITHI_MODEL") or (local_model if local_model.is_dir() else "/tmp/alien-mithi"))
    python = Path(os.environ.get("STUDIO_TTS_PYTHON") or (local_python if local_python.is_file() else "/tmp/alien-tts-env/bin/python"))
    available = (model / "voices.safetensors").is_file() and python.is_file()
    return model, python, available


def blender_path():
    options = [os.environ.get("STUDIO_BLENDER", ""), shutil.which("blender"),
               str(STUDIO / ".runtime/tools/Blender.app/Contents/MacOS/Blender"),
               "/tmp/alien-blender-mount/Blender.app/Contents/MacOS/Blender",
               "/Applications/Blender.app/Contents/MacOS/Blender"]
    return next((str(p) for p in options if p and Path(p).is_file()), None)


def capabilities():
    _, _, mithi = voice_setup()
    return {"ffmpeg": bool(shutil.which("ffmpeg")), "ffprobe": bool(shutil.which("ffprobe")),
            "voice": "Charvi · English female · local Mithi" if mithi else
                     "Samantha · English female · macOS preview" if shutil.which("say") else
                     "Upload a licensed voice recording",
            "mithi": mithi, "say": bool(shutil.which("say")), "blender": bool(blender_path()), "apiKeysRequired": [],
            "serviceCost": "$0 per local render", "visualMode": "Existing AI concept or your uploaded footage"}


def narration(sentences, out, progress):
    model, python, available = voice_setup()
    (out / "sentences.json").write_text(json.dumps(sentences))
    warning = None
    if available:
        try:
            run([str(python), str(Path(__file__).with_name("studio_voice.py")),
                 "--model", str(model), "--segments", str(out / "sentences.json"),
                 "--out", str(out)], timeout=600)
            return "Mithi v1 Flash / Charvi / English", warning
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            warning = "Mithi unavailable for this job. Used macOS Samantha preview voice. " + str(error)[-250:]
    if not shutil.which("say"):
        raise RuntimeError("No local voice engine is available. Upload narration or configure STUDIO_MITHI_MODEL and STUDIO_TTS_PYTHON.")
    for index, sentence in enumerate(sentences):
        progress("narration", 12 + int(index / len(sentences) * 28), f"Recording sentence {index + 1} of {len(sentences)}")
        text_file = out / f"sentence-{index:02}.txt"
        text_file.write_text(sentence)
        aiff = out / f"voice-{index:02}.aiff"
        run(["say", "-v", "Samantha", "-r", "160", "-f", str(text_file), "-o", str(aiff)])
        run(["ffmpeg", "-v", "error", "-y", "-i", str(aiff), "-ar", "24000", "-ac", "1",
             str(out / f"voice-{index:02}.wav")])
    return "macOS Samantha / English / local preview", warning


def timestamp(seconds):
    millis = round(seconds * 1000)
    return f"{millis // 3600000:02}:{millis // 60000 % 60:02}:{millis // 1000 % 60:02},{millis % 1000:03}"


def write_narration(sentences, out, uploaded=None):
    timeline, cursor = [], 0.0
    if uploaded:
        run(["ffmpeg", "-v", "error", "-y", "-i", str(uploaded), "-ar", "24000", "-ac", "1",
             str(out / "narration.wav")])
        duration = float(probe(out / "narration.wav")["format"]["duration"])
        if duration > 150:
            raise ValueError("Narration must be shorter than 150 seconds")
        weights = [len(s.split()) for s in sentences]
        for sentence, weight in zip(sentences, weights):
            end = cursor + duration * weight / sum(weights)
            timeline.append({"start": cursor, "end": end, "text": sentence})
            cursor = end
        return timeline, duration, "Estimated from word counts for uploaded audio. Review timing."
    with wave.open(str(out / "narration.wav"), "wb") as dest:
        dest.setnchannels(1)
        dest.setsampwidth(2)
        dest.setframerate(24000)
        for index, sentence in enumerate(sentences):
            with wave.open(str(out / f"voice-{index:02}.wav"), "rb") as source:
                if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 24000):
                    raise ValueError("Voice engine returned an unexpected audio format")
                duration = source.getnframes() / 24000
                dest.writeframes(source.readframes(source.getnframes()))
            timeline.append({"start": cursor, "end": cursor + duration, "text": sentence})
            dest.writeframes(b"\0\0" * 6000)
            cursor += duration + .25
    return timeline, cursor, "Sentence boundaries measured from separate speech clips. Phrase timing interpolated within each sentence."


def caption_cues(timeline):
    cues = []
    for sentence in timeline:
        words = sentence["text"].split()
        chunks = [words[i:i + 9] for i in range(0, len(words), 9)]
        offset = 0
        for chunk in chunks:
            start = sentence["start"] + (sentence["end"] - sentence["start"]) * offset / len(words)
            offset += len(chunk)
            end = sentence["start"] + (sentence["end"] - sentence["start"]) * offset / len(words)
            cues.append({"start": start, "end": end, "text": " ".join(chunk)})
    return cues


def overlay(path, title, caption, visual_label, affiliate):
    image = Image.new("RGBA", (720, 1280))
    draw = ImageDraw.Draw(image)
    font = lambda size: ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()
    draw.rounded_rectangle((28, 40, 692, 170), radius=20, fill=(12, 28, 23, 220))
    draw.text((48, 56), "SMART LIVING STUDIO", font=font(21), fill="#b9ef9c")
    for index, line in enumerate(textwrap.wrap(title, 35)[:2]):
        draw.text((48, 90 + index * 32), line, font=font(28), fill="white")
    draw.rounded_rectangle((28, 908, 692, 1155), radius=20, fill=(12, 28, 23, 235))
    lines = textwrap.wrap(caption, 27)
    for index, line in enumerate(lines[:4]):
        draw.text((49, 930 + index * 47), line, font=font(37), fill="white")
    draw.text((32, 1180), visual_label, font=font(19), fill="white", stroke_width=2, stroke_fill="#10271d")
    if affiliate:
        draw.text((32, 1220), "Affiliate links. I may earn a commission.", font=font(19), fill="white",
                  stroke_width=2, stroke_fill="#10271d")
    image.save(path)


def produce(item, out, progress, assets=None):
    assets = assets or {}
    if item.get("visualMode") == "cinematic40":
        from .cinematic_full import finish
        return finish(item, out, progress)
    if item.get("visualMode") == "cinematic":
        from .cinematic_sample import finish
        return finish(item, out, progress)
    out.mkdir(parents=True, exist_ok=False)
    (out / "script.txt").write_text(item["script"] + "\n")
    (out / "script.json").write_text(json.dumps(item, indent=2))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", item["script"]) if s.strip()]
    progress("narration", 10, "Creating English female narration")
    voice, warning = ("Creator supplied recording", None) if assets.get("audio") else narration(sentences, out, progress)
    timeline, duration, alignment = write_narration(sentences, out, assets.get("audio"))
    (out / "sentence-timeline.json").write_text(json.dumps(timeline, indent=2))
    if duration > 150:
        raise ValueError("Script is too long. Keep narration below 150 seconds.")
    cues = caption_cues(timeline)
    (out / "captions.srt").write_text("\n\n".join(
        f"{i + 1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}"
        for i, c in enumerate(cues)) + "\n")
    (out / "timeline.json").write_text(json.dumps(cues, indent=2))
    day = item.get("assetDay", min(item["day"], 7))
    visual = assets.get("video") or assets.get("image") or STUDIO / "assets" / f"day{day}.jpg"
    is_video = bool(assets.get("video"))
    label = "CREATOR FOOTAGE" if is_video else "CREATOR VISUAL" if assets.get("image") else "AI VISUAL CONCEPT"
    action_scene = None
    if not (assets.get("image") or assets.get("video")) and item.get("visualMode", "animation") == "animation":
        blender = blender_path()
        if not blender:
            raise RuntimeError("Install Blender or set STUDIO_BLENDER to render 3D actions. You can also upload footage or explicitly choose a concept draft.")
        source_item = json.loads((STUDIO / "plan.json").read_text())[day - 1]
        if item["script"] != source_item["script"]:
            raise ValueError("The 3D actions follow the original topic's steps. Restore its script, upload footage matching your edited script, or choose Concept draft.")
        action_scene = {1:"cabinet", 2:"desk", 3:"lighting", 4:"bathroom", 5:"cables", 6:"bedside", 7:"reset"}[day]
        (out / "action-plan.json").write_text(json.dumps({"scene":action_scene, "sentences":timeline, "duration":duration + .3}, indent=2))
        progress("animating", 46, "Animating actions to the measured spoken steps in Blender")
        with (out / "animation.log").open("w") as log:
            process = subprocess.Popen([blender, "-b", "--factory-startup", "-t", "4", "-P",
                str(Path(__file__).with_name("living_actions.py")), "--", str(out)], stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True)
            watchdog = threading.Timer(1200, process.kill)
            watchdog.daemon = True
            watchdog.start()
            try:
                for line in process.stdout:
                    log.write(line)
                    match = re.search(r"Fra:(\d+)", line)
                    if match and int(match.group(1)) % 10 == 0:
                        frame = int(match.group(1))
                        total = math.ceil((duration + .3) * 20)
                        progress("animating", 46 + round(frame / total * 36), f"Animating frame {frame} of {total}")
                process.wait(timeout=1200)
            except BaseException:
                process.kill()
                process.wait()
                raise
            finally:
                watchdog.cancel()
        if process.returncode:
            raise RuntimeError("Blender failed. " + (out / "animation.log").read_text()[-1500:])
        visual = out / "actions.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-framerate", "20", "-i", str(out / "frames/frame_%04d.png"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(visual)])
        is_video = True
        label = "ORIGINAL 3D ANIMATION"
    media_info = probe(visual)
    if not any(s["codec_type"] == "video" for s in media_info["streams"]):
        raise ValueError("Visual must contain an image or video stream")
    progress("captions", 84 if action_scene else 48, "Speech measured. Captions and visuals prepared")
    affiliate = any(isinstance(p, dict) and p.get("url") for p in item.get("products", []))
    command = ["ffmpeg", "-v", "error", "-y"]
    command += ["-stream_loop", "-1"] if is_video else []
    command += ["-i", str(visual), "-i", str(out / "narration.wav")]
    for index, cue in enumerate(cues):
        path = out / f"caption-{index:02}.png"
        overlay(path, item["title"], cue["text"], label, affiliate)
        command += ["-i", str(path)]
    frames = math.ceil((duration + .3) * 24)
    base = "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,fps=24" if is_video else (
        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"zoompan=z='1.02+0.06*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s=720x1280:fps=24")
    filters = [f"[0:v]{base},format=yuv420p[base]"]
    previous = "base"
    for index, cue in enumerate(cues):
        current = f"v{index}"
        filters.append(f"[{previous}][{index + 2}:v]overlay=enable='gte(t,{cue['start']:.4f})*lt(t,{cue['end']:.4f})'[{current}]")
        previous = current
    filters.append(f"[{previous}]format=yuv420p[out]")
    progress("rendering", 87 if action_scene else 58, "Rendering 720 × 1280 MP4 with captions")
    run(command + ["-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
        "-map", "[out]", "-map", "1:a", "-af", "apad=pad_dur=0.3", "-t", str(frames / 24),
        "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out / "video.mp4")])
    progress("verifying", 90, "Checking video and audio streams")
    info = probe(out / "video.mp4")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    if abs(float(video["duration"]) - float(audio["duration"])) > .2:
        raise RuntimeError("Exported audio and video durations differ")
    run(["ffmpeg", "-v", "error", "-i", str(out / "video.mp4"), "-f", "null", "-"])
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(2, duration / 2)), "-i", str(out / "video.mp4"),
         "-frames:v", "1", str(out / "poster.jpg")])
    sources = {"visual": str(visual.relative_to(STUDIO)) if visual.is_relative_to(STUDIO) else str(visual),
        "visualSHA256": hashlib.sha256(visual.read_bytes()).hexdigest(),
        "visualType": label, "actionScene": action_scene,
        "actionSource": "Original procedural Blender geometry, keyframes and materials in living_actions.py" if action_scene else None,
        "artworkSource": json.loads((STUDIO / "assets/sources.json").read_text()) if label == "AI VISUAL CONCEPT" else None,
        "uploads": {kind: {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "details": json.loads(path.with_suffix(path.suffix + ".json").read_text()) if path.with_suffix(path.suffix + ".json").exists() else None}
            for kind, path in assets.items()},
        "uploadedMediaRights": "User must own or have permission to use uploaded media" if assets else None,
        "voice": voice, "voiceLicense": "Apache-2.0 per saved Mithi model provenance" if voice.startswith("Mithi") else
        "Review applicable voice terms before commercial distribution" if "macOS" in voice else "Creator supplied",
        "voiceSource": "https://huggingface.co/Oomni/mithi-v1-flash" if voice.startswith("Mithi") else None,
        "scriptSource": "Editable editorial draft from the Smart Living plan or creator. No product tests or earnings claims.",
        "captionTiming": alignment, "music": "None", "apiKeys": [], "serviceCostUSD": 0,
        "warning": warning, "verification": {"decodedAllFrames": True, "videoSeconds": float(video["duration"]),
        "audioSeconds": float(audio["duration"]), "width": video["width"], "height": video["height"]}}
    (out / "sources.json").write_text(json.dumps(sources, indent=2))
    for temporary in list(out.glob("caption-*.png")) + list(out.glob("voice-*")) + list(out.glob("sentence-*.txt")):
        temporary.unlink()
    if (out / "frames").exists():
        shutil.rmtree(out / "frames")
    return {"duration": round(float(video["duration"]), 2), "voice": voice, "warning": warning,
            "visualMode": label, "verification": sources["verification"]}
