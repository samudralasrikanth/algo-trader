"""Prepare and finish the 40-second free cinematic cabinet film locally."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import wave

from .cinematic_sample import cinematic_overlay, RAW
from .studio_production import STUDIO, caption_cues, probe, run, timestamp

PLAN = STUDIO / "cinematic-full-plan.json"
VOICE = STUDIO / "cinematic/full-narration"
REQUIRED = ("01-empty.mp4", "02-sort.mp4", "03-measure.mp4")


def read_plan():
    plan = json.loads(PLAN.read_text())
    cursor = 0
    for stage in plan["stages"]:
        if stage["start"] != cursor or stage["end"] <= stage["start"] or stage["clip"] not in REQUIRED:
            raise ValueError("Invalid cinematic stage timing")
        cursor = stage["end"]
    if cursor != 40 or plan["fps"] != 24:
        raise ValueError("The complete film must be exactly 40 seconds at 24 fps")
    return plan


def status():
    plan = read_plan()
    missing = [name for name in REQUIRED if not (RAW / name).is_file()]
    prepared = (VOICE / "narration.wav").is_file()
    return {"title":plan["title"], "duration":40, "script":" ".join(s["narration"] for s in plan["stages"]),
        "stages":plan["stages"], "projectUrl":plan["projectUrl"], "missing":missing,
        "ready":not missing and prepared, "narrationReady":prepared, "serviceCostUSD":0,
        "narrationUrl":"/creator-studio/cinematic/full-narration/narration.wav" if prepared else None,
        "captionsUrl":"/creator-studio/cinematic/full-narration/captions.srt" if prepared else None}


def prepare_voice():
    """Fit the same Charvi voice to six action slots, retaining pitch."""
    plan = read_plan()
    VOICE.mkdir(parents=True, exist_ok=True)
    timeline, details, chunks = [], [], []
    for index, stage in enumerate(plan["stages"]):
        source = VOICE / f"voice-{index:02}.wav"
        if not source.is_file():
            raise ValueError("Prepare all six local Charvi voice clips first")
        seconds = float(probe(source)["format"]["duration"])
        slot = stage["end"] - stage["start"]
        speed = max(1, seconds / (slot - .3))
        if speed > 1.3:
            raise ValueError(f"Shorten the narration for {stage['name']} before rendering")
        target = VOICE / f"aligned-{index:02}.wav"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-af",
            f"atempo={speed:.8f},adelay=80,apad,atrim=duration={slot}", "-ar", "24000", "-ac", "1", str(target)])
        timeline.append({"start":stage["start"] + .08,
            "end":min(stage["end"] - .12, stage["start"] + .08 + seconds / speed), "text":stage["narration"]})
        details.append({"stage":stage["name"], "sourceSeconds":seconds, "tempo":speed,
            "sourceSHA256":hashlib.sha256(source.read_bytes()).hexdigest()})
        with wave.open(str(target), "rb") as reader:
            if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, 24000):
                raise ValueError("Unexpected narration format")
            chunks.append(reader.readframes(reader.getnframes()))
    with wave.open(str(VOICE / "narration.wav"), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(24000)
        writer.writeframes(b"".join(chunks))
    with wave.open(str(VOICE / "narration.wav"), "rb") as reader:
        if reader.getnframes() != 40 * 24000:
            raise ValueError("Narration must be exactly 40 seconds")
    script = " ".join(s["narration"] for s in plan["stages"])
    (VOICE / "script.txt").write_text(script + "\n")
    (VOICE / "sentence-timeline.json").write_text(json.dumps(timeline, indent=2))
    (VOICE / "voice-details.json").write_text(json.dumps(details, indent=2))
    cues = caption_cues(timeline)
    (VOICE / "timeline.json").write_text(json.dumps(cues, indent=2))
    (VOICE / "captions.srt").write_text("\n\n".join(
        f"{i+1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}"
        for i, c in enumerate(cues)) + "\n")
    return {"duration":40, "voice":"Mithi Charvi / English", "stages":details}


def import_clip(name, source):
    if name not in REQUIRED:
        raise ValueError("Choose a requested cinematic source clip")
    try:
        info = probe(source)
    except RuntimeError as error:
        raise ValueError("The imported file is not a readable video") from error
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not video or float(video.get("duration", info["format"]["duration"])) < 7.9:
        raise ValueError("Import the original eight-second video export")
    RAW.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, RAW / name)
    return status()


def finish(item, out, progress):
    plan = read_plan()
    current = status()
    if item.get("script") != current["script"]:
        raise ValueError("The 40-second action plan requires its matching reviewed script")
    if current["missing"]:
        raise ValueError("The 40-second film needs the existing Flow exports: " + ", ".join(current["missing"]))
    if not current["narrationReady"]:
        raise ValueError("Prepare the 40-second Charvi narration first")
    out.mkdir(parents=True, exist_ok=False)
    progress("editing", 10, "Matching six human action shots to the 40-second female narration")
    for filename in ("narration.wav", "script.txt", "sentence-timeline.json", "timeline.json", "captions.srt", "voice-details.json"):
        shutil.copyfile(VOICE / filename, out / filename)
    (out / "script.json").write_text(json.dumps({**item, "script":current["script"]}, indent=2))
    (out / "shot-plan.json").write_text(json.dumps(plan, indent=2))
    parts = []
    for index, stage in enumerate(plan["stages"]):
        duration = stage["end"] - stage["start"]
        ratio = duration / (stage["sourceEnd"] - stage["sourceStart"])
        path = out / f"part-{index:02}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(RAW / stage["clip"]), "-an", "-vf",
            f"trim=start={stage['sourceStart']}:end={stage['sourceEnd']},setpts=(PTS-STARTPTS)*{ratio},"
            "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,"
            "setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=0.2,format=yuv420p",
            "-frames:v", str(duration * 24), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(path)])
        parts.append(path)
        progress("editing", 15 + index * 8, stage["name"] + " matched to its spoken step")
    concat = out / "parts.txt"
    concat.write_text("\n".join("file '" + p.name + "'" for p in parts) + "\n")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-c", "copy", "-movflags", "+faststart", str(out / "footage.mp4")])
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(out / "footage.mp4"), "-i", str(out / "narration.wav")]
    cues = json.loads((out / "timeline.json").read_text())
    previous, filters = "0:v", []
    for index, cue in enumerate(cues):
        image = out / f"caption-{index:02}.png"
        cinematic_overlay(image, cue["text"])
        command += ["-i", str(image)]
        label = f"v{index}"
        filters.append(f"[{previous}][{index+2}:v]overlay=enable='gte(t,{cue['start']})*lt(t,{cue['end']})'[{label}]")
        previous = label
    progress("rendering", 75, "Exporting the complete 40-second cinematic video")
    run(command + ["-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
        "-map", f"[{previous}]", "-map", "1:a", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "48000",
        "-t", "40", "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out / "video.mp4")])
    progress("verifying", 90, "Checking all 960 frames, audio and caption boundaries")
    run(["ffmpeg", "-v", "error", "-i", str(out / "video.mp4"), "-f", "null", "-"])
    info = probe(out / "video.mp4")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    if int(video["nb_frames"]) != 960 or abs(float(audio["duration"]) - 40) > .05:
        raise ValueError("The film did not pass its exact 40-second duration check")
    run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(out / "video.mp4"), "-frames:v", "1", str(out / "poster.jpg")])
    verification = {"decodedAllFrames":True, "frames":960, "videoSeconds":float(video["duration"]),
        "audioSeconds":float(audio["duration"]), "width":720, "height":1280}
    sources = {"visualType":"REALISTIC AI VIDEO", "provider":plan["provider"], "projectUrl":plan["projectUrl"],
        "sourceClips":[{"file":name, "sha256":hashlib.sha256((RAW / name).read_bytes()).hexdigest()} for name in REQUIRED],
        "voice":plan["voice"], "voiceSource":"https://huggingface.co/Oomni/mithi-v1-flash",
        "voiceLicense":"Apache-2.0 per saved provenance", "serviceCostUSD":0,
        "generation":"Previously generated free Flow clips, same reference woman. New narration synthesized locally with Charvi.",
        "editing":"Source video retimed to the six spoken stages. Voice pitch preserved with small tempo adjustments when needed.",
        "watermark":"Full source frame and original provider watermark preserved", "music":"None",
        "captionTiming":"Measured stage boundaries with phrase timing estimated within each stage",
        "terms":"https://policies.google.com/terms", "verification":verification}
    (out / "sources.json").write_text(json.dumps(sources, indent=2))
    for path in parts + list(out.glob("caption-*.png")) + [concat]:
        path.unlink()
    return {"duration":40, "voice":plan["voice"], "visualMode":"REALISTIC AI VIDEO", "warning":None,
        "verification":verification}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.prepare_only:
        print(json.dumps(prepare_voice(), indent=2))
    elif args.out:
        item = json.loads((STUDIO / "plan.json").read_text())[0]
        item["script"] = status()["script"]
        print(json.dumps(finish(item, args.out, lambda *values:print(*values, flush=True)), indent=2))
    else:
        print(json.dumps(status(), indent=2))


if __name__ == "__main__":
    main()
