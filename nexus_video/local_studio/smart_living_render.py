"""Render the seven Smart Living concept drafts from local artwork and voice tracks."""
import argparse
import json
import math
import subprocess
import tempfile
import textwrap
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2] / "web_app" / "creator-studio"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def overlay(path, title, shot, day):
    im = Image.new("RGBA", (720, 1280))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((32,40,420,94),radius=18,fill=(15,34,31,225))
    d.text((51,55),f"SMART LIVING  /  DAY {day:02}",font=ImageFont.truetype(BOLD,22),fill="#c6f3a8")
    d.rounded_rectangle((30,940,690,1218),radius=26,fill=(13,31,28,230))
    face=ImageFont.truetype(BOLD,43)
    lines=textwrap.wrap(title,24)
    for i,line in enumerate(lines[:3]):
        d.text((56,964+i*49),line,font=face,fill="white")
    d.text((56,1156),shot[:43],font=ImageFont.truetype(FONT,24),fill="#c6f3a8")
    d.text((36,1238),"AI VISUAL CONCEPT",font=ImageFont.truetype(BOLD,17),fill="white",
           stroke_width=2,stroke_fill="#162c25")
    im.save(path)


def render(item):
    day=item["day"]
    voice=ROOT/"voices"/f"{day:02}.wav"
    with wave.open(str(voice)) as w:
        seconds=w.getnframes()/w.getframerate()+.6
    frames=math.ceil(seconds*24)
    dest=ROOT/"videos"/f"day{day}.mp4"
    with tempfile.TemporaryDirectory() as td:
        paths=[]
        for i,shot in enumerate(item["shots"]):
            p=Path(td)/f"overlay{i}.png"
            overlay(p,item["title"],shot,day)
            paths.append(p)
        cmd=["ffmpeg","-loglevel","error","-y","-i",str(ROOT/"assets"/f"day{day}.jpg"),"-i",str(voice)]
        for p in paths:
            cmd += ["-i",str(p)]
        a,b=frames//3,2*frames//3
        graph=(f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
               f"zoompan=z='1.025+0.065*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':"
               f"d={frames}:s=720x1280:fps=24,format=yuv420p[base];"
               f"[base][2:v]overlay=enable='lt(t,{a/24})'[v1];"
               f"[v1][3:v]overlay=enable='between(t,{a/24},{b/24})'[v2];"
               f"[v2][4:v]overlay=enable='gte(t,{b/24})',format=yuv420p[out]")
        subprocess.run(cmd+["-filter_complex_threads","1","-filter_complex",graph,"-map","[out]",
            "-map","1:a","-af","apad=pad_dur=0.6","-t",str(frames/24),"-c:v","libx264",
            "-threads","3","-preset","veryfast","-crf","23","-c:a","aac","-b:a","128k",
            "-movflags","+faststart",str(dest)],check=True)
    print(dest,flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=2)
    args=p.parse_args()
    (ROOT/"videos").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(render,json.loads((ROOT/"plan.json").read_text())))


if __name__=="__main__":
    main()
