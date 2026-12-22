"""Render an original illustrated Telugu science fiction short."""
import argparse
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from .render import ROOT, azure_telugu, run

W, H, FPS = 1280, 720, 24


def planet_texture():
    y, x = np.mgrid[-1:1:420j, -1:1:420j]
    z = np.sqrt(np.maximum(0, 1-x*x-y*y))
    lon = np.arctan2(x, z)
    lat = np.arcsin(np.clip(y, -1, 1))
    terrain = (np.sin(3*lon+1.7*np.cos(3*lat)) + .55*np.sin(7*lon-4*lat)
               + .29*np.cos(13*lon+9*lat) + .16*np.sin(25*lon-19*lat))
    clouds = np.clip((np.sin(15*lat+4*np.sin(4*lon)) +
                      .5*np.cos(22*lon-12*lat)-.85)*.55, 0, .75)
    ocean = np.array([20, 83, 146])
    land = np.array([63, 146, 109])
    rgb = np.where((terrain > .45)[...,None], land, ocean).astype(float)
    rgb = rgb*(1-clouds[...,None]) + 230*clouds[...,None]
    light = np.clip(.24 + .76*(z*.8-x*.55-y*.25), .13, 1.2)
    rgb = np.clip(rgb*light[...,None], 0, 255).astype("uint8")
    alpha = ((x*x+y*y) <= 1).astype("uint8")*255
    return Image.fromarray(np.dstack((rgb, alpha)), "RGBA")


def background():
    rng = np.random.default_rng(38)
    im = Image.new("RGB", (W, H), "#080c20")
    d = ImageDraw.Draw(im)
    for _ in range(1500):
        x, y = int(rng.integers(W)), int(rng.integers(H))
        b = int(rng.integers(70, 225))
        r = 1 if rng.random() < .93 else 2
        d.ellipse((x-r,y-r,x+r,y+r), fill=(int(b*.76),int(b*.86),b))
    return im


def alien(d, x, y, s, glow):
    def box(a,b,c,e):
        return (x+a*s,y+b*s,x+c*s,y+e*s)
    d.ellipse(box(-62,65,62,176), fill="#162740", outline="#63889a", width=3)
    d.ellipse(box(-58,-67,58,79), fill="#273e51", outline="#6e9fa8", width=3)
    for side in (-1,1):
        cx = x+side*24*s
        d.ellipse((cx-16*s,y-15*s,cx+16*s,y+22*s), fill="#081225")
        d.ellipse((cx-5*s,y-5*s,cx+5*s,y+9*s), fill=glow)


def scene_frame(base, globe, scene, t, duration, overlay):
    im = base.copy()
    d = ImageDraw.Draw(im)
    phase = t/max(duration, .01)
    # Rings and globe positions change with each story beat.
    positions = [(700,320,330),(800,325,260),(680,325,350),
                 (790,325,280),(690,325,320),(700,325,310)]
    cx,cy,diam = positions[scene]
    diam = int(diam*(.94+.06*math.sin(phase*math.pi)))
    if scene in (1,2,3):
        for k in range(3):
            rw, rh = 190+k*58, 55+k*24
            d.ellipse((cx-rw,cy-rh,cx+rw,cy+rh), outline="#225b77", width=2)
    d.ellipse((cx-diam//2-5,cy-diam//2-5,cx+diam//2+5,cy+diam//2+5), fill="#276fa0")
    ball = globe.resize((diam,diam), Image.Resampling.BICUBIC)
    im.paste(ball,(cx-diam//2,cy-diam//2),ball)
    d = ImageDraw.Draw(im)
    if scene == 1:
        alien(d, 220,245,1.35,"#85f4df")
        alien(d, 380,305,.8,"#85f4df")
        d.line((420,310,620,310), fill="#51bdbe", width=2)
    if scene in (2,3):
        for k in range(8):
            a = t*.45+k*math.tau/8
            x = cx+int((180+k*9)*math.cos(a))
            y = cy+int((90+k*5)*math.sin(a))
            d.ellipse((x-5,y-5,x+5,y+5),fill="#79f4d5")
    if scene == 4:
        x = 220 + int(phase*1050)
        d.polygon([(x,180),(x-32,155),(x-22,180),(x-32,205)], fill="#93d5d9")
    if scene == 5:
        d.ellipse((cx-200,cy-46,cx+200,cy+46),outline="#528ba0",width=2)
    # Fixed text areas keep the Telugu captions legible.
    d.rounded_rectangle((35,25,585,94),radius=14,fill="#10192c")
    d.rectangle((0,525,W,H),fill="#0a1224")
    d.rectangle((0,525,int(W*(scene+phase)/6),529),fill="#69e4d3")
    im.paste(overlay,(0,0),overlay)
    return im


def ambience(path, durations):
    rate = 48000
    total = int(sum(durations)*rate)
    t = np.arange(total,dtype=np.float64)/rate
    signal = np.zeros(total)
    for freq in (55,82.4069,110,164.8138,220):
        signal += np.sin(2*np.pi*freq*t + .35*np.sin(2*np.pi*.12*t)) / 5
    signal *= .10*(.65+.35*np.sin(2*np.pi*.18*t))
    fade = np.minimum(1,np.minimum(t/1.5,(t[-1]-t)/2))
    pcm = (signal*np.maximum(0,fade)*32767).astype("<i2")
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm.tobytes())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tts", choices=("azure",), help="Use Azure Shruti female Telugu narration")
    p.add_argument("--audio-dir", type=Path, help="Telugu recordings named 01.wav through 06.wav")
    p.add_argument("--audio-rights", help="Source and permission for supplied recordings")
    args = p.parse_args()
    data = json.loads((ROOT/"alien_story.json").read_text())
    if args.audio_dir and (not args.audio_rights or args.tts):
        p.error("Provide --audio-rights and choose only one narration source")
    if args.audio_dir:
        for i in range(len(data["scenes"])):
            if not (args.audio_dir / f"{i+1:02d}.wav").is_file():
                p.error(f"Missing recording {i+1:02d}.wav")
    if args.tts:
        import os
        if not os.getenv("SPEECH_KEY") or not os.getenv("SPEECH_REGION"):
            p.error("Set SPEECH_KEY and SPEECH_REGION for Azure narration")
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"script.json").write_text(json.dumps(data,ensure_ascii=False,indent=2))
    (args.out/"script.txt").write_text(data["topic"]+"\n\n"+"\n\n".join(s["narration"] for s in data["scenes"]))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shaper = tmp/"shaper"
        run("swiftc","-module-cache-path",tmp/"cache",ROOT/"shape_text.swift","-o",shaper)
        base, globe = background(), planet_texture()
        durations, overlays, voices = [], [], []
        for i, scene in enumerate(data["scenes"]):
            if args.audio_dir:
                voice = args.audio_dir / f"{i+1:02d}.wav"
                normalized = tmp / f"voice{i}.wav"
                run("ffmpeg","-loglevel","error","-y","-i",voice,"-ar","48000","-ac","1","-c:a","pcm_s16le",normalized)
                voice = normalized
                with wave.open(str(voice)) as w:
                    seconds = w.getnframes()/w.getframerate()
                voices.append(voice)
            elif args.tts:
                voice = tmp/f"voice{i}.wav"
                azure_telugu(scene["narration"],voice)
                with wave.open(str(voice)) as w:
                    seconds = w.getnframes()/w.getframerate()
                voices.append(voice)
            else:
                seconds = max(5.5,len(scene["narration"].split())*.58+1)
            durations.append(math.ceil((seconds+.65)*FPS)/FPS)
            blocks = [
                dict(text="ఊహాత్మక కథ  •  "+scene["heading"],x=48,y=38,w=530,h=54,size=26),
                dict(text=scene["narration"],x=64,y=550,w=1152,h=150,size=32,center=True)]
            spec, png = tmp/f"text{i}.json",tmp/f"text{i}.png"
            spec.write_text(json.dumps(blocks,ensure_ascii=False))
            run(shaper,spec,png)
            overlays.append(Image.open(png).convert("RGBA"))
        audio = tmp/"ambient.wav"
        ambience(audio,durations)
        raw = tmp/"picture.mp4"
        proc = subprocess.Popen(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
            "-s",f"{W}x{H}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-preset","fast",
            "-crf","21","-pix_fmt","yuv420p",str(raw)],stdin=subprocess.PIPE)
        try:
            for i, duration in enumerate(durations):
                for n in range(round(duration*FPS)):
                    im = scene_frame(base,globe,i,n/FPS,duration,overlays[i])
                    proc.stdin.write(im.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait(): raise RuntimeError("Video encoding failed")
        if voices:
            # Place each spoken scene at its picture boundary and mix under the score.
            filters = []
            cmd = ["ffmpeg","-loglevel","error","-y","-i",raw,"-i",audio]
            cursor = 0
            for i, voice in enumerate(voices):
                cmd += ["-i",voice]
                filters.append(f"[{i+2}:a]adelay={round(cursor*1000)}:all=1[v{i}]")
                cursor += durations[i]
            filters.append("[1:a]"+"".join(f"[v{i}]" for i in range(len(voices)))+
                           f"amix=inputs={len(voices)+1}:normalize=0[a]")
            run(*cmd,"-filter_complex",";".join(filters),"-map","0:v","-map","[a]",
                "-c:v","copy","-c:a","aac","-movflags","+faststart","-shortest",args.out/"video.mp4")
        else:
            run("ffmpeg","-loglevel","error","-y","-i",raw,"-i",audio,"-c:v","copy",
                "-c:a","aac","-movflags","+faststart","-shortest",args.out/"video.mp4")
        from .render import timestamp
        cursor, captions = 0, []
        for i, duration in enumerate(durations):
            end = cursor+duration
            captions.append(f"{i+1}\n{timestamp(round(cursor*1000))} --> {timestamp(round(end*1000))}\n{data['scenes'][i]['narration']}\n")
            cursor = end
        (args.out/"captions.srt").write_text("\n".join(captions))
        (args.out/"sources.json").write_text(json.dumps({
            "story":"Original fictional adaptation of user premise",
            "art":"Original procedural illustration generated by alien_film.py",
            "music":"Original synthesized tones generated by alien_film.py",
            "voice":({"directory":str(args.audio_dir.resolve()),"permission":args.audio_rights}
                     if args.audio_dir else "Azure te-IN-ShrutiNeural" if voices else "None; visual preview with estimated timing"),
            "font":"macOS Telugu system font; check permissions for distribution"
        },indent=2))
    print(args.out/"video.mp4")


if __name__ == "__main__":
    main()
