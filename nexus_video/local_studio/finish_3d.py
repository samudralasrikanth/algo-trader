"""Mix dialogue and original effects into a Blender frame render."""
import argparse
import json
import math
import shutil
import wave
from pathlib import Path

import numpy as np
from .render import ROOT, run, timestamp

FPS, RATE = 16, 24000


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--render",type=Path,required=True)
    p.add_argument("--voices",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    import ast
    starts=ast.literal_eval((a.render/"timing.txt").read_text().splitlines()[0])
    duration=(starts[-1]-1)/FPS
    t=np.arange(round(duration*RATE))/RATE
    mix=.035*(np.sin(2*np.pi*55*t)+.45*np.sin(2*np.pi*82.4*t)+.25*np.sin(2*np.pi*110*t))
    mix *= np.minimum(1,np.minimum(t/.5,(duration-t)/.7))
    lines=json.loads((ROOT/"alien_dialogue.json").read_text())
    caps=[]
    for i,shot in enumerate((0,1,3)):
        with wave.open(str(a.voices/f"{i+1:02d}.wav")) as w:
            if w.getframerate()!=RATE or w.getnchannels()!=1 or w.getsampwidth()!=2:
                raise ValueError("Expected 24 kHz mono PCM")
            voice=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(float)/32768
        start=(starts[shot]-1)/FPS+.35
        pos=round(start*RATE)
        end=min(len(mix),pos+len(voice))
        mix[pos:end]+=voice[:end-pos]*.85
        caps.append(f"{i+1}\n{timestamp(round(start*1000))} --> {timestamp(round((start+len(voice)/RATE)*1000))}\n{lines[i]}\n")
    # A console confirmation tone and a descending landing shimmer.
    for when,seconds,freq,sweep in [((starts[1]-1)/FPS+.5,.25,800,250),
                                    ((starts[2]-1)/FPS,2.1,420,-260)]:
        n=round(seconds*RATE); q=np.arange(n)/RATE
        tone=.055*np.sin(2*np.pi*(freq*q+.5*sweep*q*q))*np.sin(np.pi*q/seconds)**2
        pos=round(when*RATE); count=min(n,len(mix)-pos)
        mix[pos:pos+count]+=tone[:count]
    peak=np.max(np.abs(mix))
    if peak>.96: mix *= .96/peak
    a.out.mkdir(parents=True,exist_ok=False)
    wav=a.out/"mix.wav"
    with wave.open(str(wav),"wb") as w:
        w.setparams((1,2,RATE,0,"NONE","not compressed"))
        w.writeframes((mix*32767).astype("<i2").tobytes())
    run("ffmpeg","-loglevel","error","-y","-framerate",str(FPS),"-start_number","1",
        "-i",a.render/"frame_%04d.png","-i",wav,"-c:v","libx264","-preset","fast","-crf","19",
        "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart","-shortest",a.out/"video.mp4")
    wav.unlink()
    shutil.copy2(a.render/"alien_scene.blend",a.out/"alien_scene.blend")
    (a.out/"dialogue.srt").write_text("\n".join(caps))
    (a.out/"dialogue.json").write_text(json.dumps(lines,ensure_ascii=False,indent=2))
    (a.out/"sources.json").write_text(json.dumps({
        "scene":"Original procedural 3D geometry, lighting and animation in alien_3d.py",
        "dialogue":"Original Telugu adaptation of user premise",
        "voice":"Mithi v1 Flash Charvi, synthesized locally",
        "voice_source":"https://huggingface.co/Oomni/mithi-v1-flash",
        "voice_license":"Apache-2.0 per model card",
        "score_and_effects":"Original synthesized tones in finish_3d.py",
        "mouth":"Mouth opening driven by audio energy, approximate lip sync"
    },indent=2))
    print(a.out/"video.mp4")


if __name__=="__main__":
    main()
