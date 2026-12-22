"""Edit cinematic artwork and Telugu narration into a short film."""
import argparse
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path

from .alien_film import ambience
from .render import ROOT, run, timestamp

FPS = 24
RATE = 24000


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voices", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    data = json.loads((ROOT / "alien_story.json").read_text())
    shots = [1, 2, 3, 4, 5, 1]
    args.out.mkdir(parents=True, exist_ok=False)
    durations, voice_data = [], []
    for i in range(len(shots)):
        path = args.voices / f"{i+1:02d}.wav"
        with wave.open(str(path)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                raise ValueError(f"Expected mono 24 kHz 16 bit PCM: {path}")
            raw = w.readframes(w.getnframes())
        voice_data.append(raw)
        durations.append(math.ceil((len(raw)/2/RATE + .7)*FPS)/FPS)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        clips = []
        for i, (shot, duration) in enumerate(zip(shots, durations)):
            frames = round(duration*FPS)
            image = ROOT / "cinematic_assets" / f"scene{shot}.png"
            # Slow camera moves alternate between pushes and pulls.
            zoom = (f"1.02+0.10*on/{frames}" if i % 2 == 0
                    else f"1.12-0.10*on/{frames}")
            vf = (f"scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,"
                  f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':"
                  f"d={frames}:s=1280x720:fps={FPS},format=yuv420p")
            if i == 0:
                vf += ",fade=t=in:st=0:d=0.35"
            if i == len(shots)-1:
                vf += f",fade=t=out:st={duration-.65}:d=0.65"
            clip = temp / f"shot{i}.mp4"
            run("ffmpeg","-loglevel","error","-y","-i",image,"-vf",vf,
                "-frames:v",frames,"-an","-c:v","libx264","-preset","fast","-crf","20",clip)
            clips.append(clip)
        listing = temp / "clips.txt"
        listing.write_text("".join(f"file '{c}'\n" for c in clips))
        picture = temp / "picture.mp4"
        run("ffmpeg","-loglevel","error","-y","-f","concat","-safe","0","-i",listing,
            "-c","copy",picture)
        narration = temp / "narration.wav"
        with wave.open(str(narration),"wb") as w:
            w.setparams((1,2,RATE,0,"NONE","not compressed"))
            for raw, duration in zip(voice_data,durations):
                lead = int(.25*RATE)
                remaining = round(duration*RATE)-lead-len(raw)//2
                w.writeframesraw(b"\0\0"*lead + raw + b"\0\0"*max(0,remaining))
        score = temp / "score.wav"
        ambience(score,durations)
        run("ffmpeg","-loglevel","error","-y","-i",picture,"-i",narration,"-i",score,
            "-filter_complex","[1:a]volume=0.92[v];[2:a]volume=0.6[m];[v][m]amix=inputs=2:normalize=0[a]",
            "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k",
            "-movflags","+faststart","-shortest",args.out/"video.mp4")
    cursor, captions = 0, []
    for i, (scene, duration) in enumerate(zip(data["scenes"],durations),1):
        captions.append(f"{i}\n{timestamp(round((cursor+.25)*1000))} --> {timestamp(round((cursor+duration)*1000))}\n{scene['narration']}\n")
        cursor += duration
    (args.out/"captions.srt").write_text("\n".join(captions))
    (args.out/"script.txt").write_text("\n\n".join(s["narration"] for s in data["scenes"]))
    (args.out/"sources.json").write_text(json.dumps({
        "story":"Original fictional adaptation of user premise",
        "art":"OpenAI built-in image generation, original scene artwork in cinematic_assets",
        "voice":"Oomni/mithi-v1-flash, Charvi, Telugu; model card lists Apache-2.0",
        "voice_source":"https://huggingface.co/Oomni/mithi-v1-flash",
        "score":"Original synthesized ambience from alien_film.py",
        "motion":"Camera zooms on generated still artwork"
    },indent=2))
    print(args.out/"video.mp4")


if __name__ == "__main__":
    main()
