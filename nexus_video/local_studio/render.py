"""Local scene based video renderer. Run with python3 -m nexus_video.local_studio.render."""
import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import wave
import urllib.request
from xml.sax.saxutils import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FPS = 24
SIZE = (1280, 720)


def run(*args):
    subprocess.run([str(a) for a in args], check=True, stdout=subprocess.DEVNULL)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def wrap(draw, text, face, width):
    lines, line = [], ""
    for word in text.split():
        candidate = (line + " " + word).strip()
        if line and draw.textlength(candidate, font=face) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + ([line] if line else [])


def telugu_frame(topic, scene, index, total, path, shaper):
    im = Image.new("RGB", SIZE, "#101c30")
    d = ImageDraw.Draw(im)
    d.line((64, 73, 1216, 73), fill="#30435c", width=2)
    blocks = []
    def block(text, x, y, w, h, size, center=False):
        blocks.append(dict(text=text, x=x, y=y, w=w, h=h, size=size, center=center))
    block(topic, 64, 20, 1100, 50, 22)
    block(scene["heading"], 64, 86, 1152, 112, 44)
    labels = scene["labels"]
    if not 1 <= len(labels) <= 4:
        raise ValueError("Each scene needs 1–4 labels")
    width = (1152 - 20 * (len(labels)-1)) // len(labels)
    for i, label in enumerate(labels):
        x = 64 + i * (width + 20)
        d.rounded_rectangle((x, 220, x+width, 472), radius=22, fill="#1b3049", outline="#36516a", width=2)
        d.ellipse((x+22, 243, x+70, 291), fill="#6fe2c0")
        d.text((x+46, 267), str(i+1), font=font(22, True), fill="#101c30", anchor="mm")
        block(label, x+22, 310, width-44, 145, 30)
    d.rounded_rectangle((64, 500, 1216, 675), radius=18, fill="#080f1c")
    block(scene["narration"], 90, 513, 1100, 155, 30, True)
    d.rectangle((64, 690, 1216, 694), fill="#30435c")
    d.rectangle((64, 690, 64+int(1152*(index+1)/total), 694), fill="#6fe2c0")
    spec = path.with_suffix(".json")
    overlay = path.with_name(path.stem + "-overlay.png")
    spec.write_text(json.dumps(blocks, ensure_ascii=False))
    run(shaper, spec, overlay)
    layer = Image.open(overlay).convert("RGBA")
    im.paste(layer, mask=layer.getchannel("A"))
    im.save(path)


def azure_telugu(text, destination):
    key = os.environ.get("SPEECH_KEY", "")
    region = os.environ.get("SPEECH_REGION", "")
    if not key or not region or not region.isalnum():
        raise ValueError("Set SPEECH_KEY and SPEECH_REGION for Azure speech")
    ssml = ('<speak version="1.0" xml:lang="te-IN"><voice name="te-IN-ShrutiNeural">'
            + escape(text) + '</voice></speak>')
    req = urllib.request.Request(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        data=ssml.encode("utf-8"), method="POST",
        headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                 "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                 "User-Agent": "local-video-studio"})
    with urllib.request.urlopen(req, timeout=60) as response:
        destination.write_bytes(response.read())


def frame(topic, scene, index, total, path):
    im = Image.new("RGB", SIZE, "#101c30")
    d = ImageDraw.Draw(im)
    if d.textlength(topic, font=font(19, True)) > 930:
        raise ValueError("Topic too long for header")
    d.text((64, 34), topic.upper(), font=font(19, True), fill="#6fe2c0")
    d.text((1216, 34), f"{index + 1:02d} / {total:02d}", font=font(19), fill="#b8c9dc", anchor="ra")
    d.line((64, 73, 1216, 73), fill="#30435c", width=2)
    heading = wrap(d, scene["heading"], font(44, True), 1152)
    if len(heading) > 2:
        raise ValueError("Heading too long")
    for n, line in enumerate(heading):
        d.text((64, 90 + n * 50), line, font=font(44, True), fill="#ffffff")
    labels = scene["labels"]
    if not 1 <= len(labels) <= 4:
        raise ValueError("Each scene needs 1–4 labels")
    gap = 20
    width = (1152 - gap * (len(labels) - 1)) // len(labels)
    for n, label in enumerate(labels):
        x = 64 + n * (width + gap)
        d.rounded_rectangle((x, 220, x + width, 472), radius=22, fill="#1b3049", outline="#36516a", width=2)
        d.ellipse((x + 22, 243, x + 70, 291), fill="#6fe2c0")
        d.text((x + 46, 267), str(n + 1), font=font(22, True), fill="#101c30", anchor="mm")
        lines = wrap(d, label, font(30, True), width - 44)
        if len(lines) > 3:
            raise ValueError("Label too long")
        for j, line in enumerate(lines):
            d.text((x + 22, 310 + j * 35), line, font=font(30, True), fill="#e6f1ff")
        if topic == "A three folder desktop reset" and len(lines) == 1:
            d.rounded_rectangle((x+24, 376, x+64, 399), radius=5, fill="#53af9a")
            d.rounded_rectangle((x+24, 387, x+94, 429), radius=6, fill="#6fe2c0")
    d.rounded_rectangle((64, 500, 1216, 660), radius=18, fill="#080f1c")
    lines = wrap(d, scene["narration"], font(30), 1080)
    if len(lines) > 3:
        raise ValueError("Narration too long for caption; split into scenes")
    for j, line in enumerate(lines):
        d.text((640, 580 + (j - (len(lines)-1)/2)*38), line, font=font(30), fill="white", anchor="mm")
    d.rectangle((64, 686, 1216, 690), fill="#30435c")
    d.rectangle((64, 686, 64 + int(1152*(index+1)/total), 690), fill="#6fe2c0")
    im.save(path)


def timestamp(ms):
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def render(source, out, voice, audio_dir=None, audio_rights=None, tts="mac", preview=False):
    if audio_dir and not audio_rights:
        raise ValueError("Provide --audio-rights describing the recording source and permission")
    for binary in (("ffmpeg", "ffprobe") if audio_dir or tts == "azure" or preview else ("say", "ffmpeg", "ffprobe")):
        if not shutil.which(binary):
            raise SystemExit(f"Missing {binary}; see local_studio/README.md")
    data = json.loads(source.read_text())
    telugu = data.get("language") == "te-IN"
    if telugu and not audio_dir and tts != "azure" and not preview:
        raise ValueError("Telugu requires --tts azure or --audio-dir with Telugu recordings")
    if tts == "azure" and not telugu:
        raise ValueError("Azure Shruti requires a te-IN script")
    if tts == "azure" and not audio_dir and not preview and not (os.getenv("SPEECH_KEY") and os.getenv("SPEECH_REGION")):
        raise ValueError("Set SPEECH_KEY and SPEECH_REGION for Azure speech")
    if telugu and not shutil.which("swiftc"):
        raise ValueError("Telugu rendering requires macOS swiftc for text shaping")
    scenes = data["scenes"]
    if not scenes:
        raise ValueError("No scenes")
    out.mkdir(parents=True, exist_ok=False)
    (out / "script.json").write_text(json.dumps(data, indent=2))
    (out / "script.txt").write_text(data["topic"] + "\n\n" + "\n\n".join(s["narration"] for s in scenes))
    captions = []
    cursor = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shaper = tmp / "shape-text"
        if telugu:
            run("swiftc", "-module-cache-path", tmp / "swift-cache", ROOT / "shape_text.swift", "-o", shaper)
        clips = []
        for i, scene in enumerate(scenes):
            aiff, wav, png = (tmp / f"{i}.{ext}" for ext in ("aiff", "wav", "png"))
            if preview:
                aiff = tmp / f"{i}-silent.wav"
                seconds_estimate = max(4, len(scene["narration"].split()) * 0.48 + 1)
                run("ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                    "-t", str(seconds_estimate), aiff)
            elif audio_dir:
                aiff = audio_dir / f"{i+1:02d}.wav"
                if not aiff.is_file():
                    raise ValueError(f"Missing recording: {aiff}")
            elif tts == "azure":
                aiff = tmp / f"{i}-azure.wav"
                azure_telugu(scene["narration"], aiff)
            else:
                run("say", "-v", voice, "-r", "165", "-o", aiff, scene["narration"])
            run("ffmpeg", "-loglevel", "error", "-y", "-i", aiff, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", wav)
            with wave.open(str(wav)) as w:
                seconds = w.getnframes() / w.getframerate()
            frames = math.ceil(seconds * FPS) + 6
            duration = frames / FPS
            end = round((cursor + duration) * 1000)
            captions.append(f"{i+1}\n{timestamp(round(cursor*1000))} --> {timestamp(end)}\n{scene['narration']}\n")
            cursor += duration
            if telugu:
                telugu_frame(data["topic"], scene, i, len(scenes), png, shaper)
            else:
                frame(data["topic"], scene, i, len(scenes), png)
            clip = tmp / f"{i}.mp4"
            run("ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-i", png, "-i", wav,
                "-vf", f"scale=1280:720,setsar=1,format=yuv420p", "-af", "apad",
                "-t", str(duration), "-r", str(FPS), "-c:v", "libx264", "-preset", "fast",
                "-crf", "20", "-c:a", "aac", "-ar", "48000", "-ac", "2", clip)
            clips.append(clip)
        listing = tmp / "clips.txt"
        listing.write_text("".join(f"file '{p}'\n" for p in clips))
        run("ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing,
            "-c", "copy", "-movflags", "+faststart", out / "video.mp4")
    (out / "captions.srt").write_text("\n".join(captions))
    (out / "sources.json").write_text(json.dumps({
        "script": {"source": str(source.resolve()), "description": "User editable original scene text; review before use"},
        "visuals": "Original geometric graphics rendered by this repository with Pillow; Arial system font",
        "narration": ("Silent visual preview with estimated timing" if preview else
                      {"directory": str(audio_dir.resolve()), "permission": audio_rights}
                      if audio_dir else ("Microsoft Azure Speech te-IN-ShrutiNeural" if tts == "azure"
                                         else f"macOS say, voice {voice}; preview only until voice rights are verified")),
        "scene_sources": [s.get("source", "Original editorial suggestions; no external factual claims") for s in scenes],
        "music": "None",
        "external_assets": []
    }, indent=2))
    print(out / "video.mp4")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--script", type=Path, default=ROOT / "sample.json")
    p.add_argument("--out", type=Path, required=True, help="New output directory")
    p.add_argument("--voice", default="Daniel")
    p.add_argument("--tts", choices=("mac", "azure"), default="mac")
    p.add_argument("--preview", action="store_true", help="Silent visual preview with estimated timing")
    p.add_argument("--audio-dir", type=Path, help="Folder of recordings 01.wav, 02.wav, ... matching scenes")
    p.add_argument("--audio-rights", help="Recording source and permission for intended use")
    args = p.parse_args()
    render(args.script, args.out, args.voice, args.audio_dir, args.audio_rights, args.tts, args.preview)


if __name__ == "__main__":
    main()
