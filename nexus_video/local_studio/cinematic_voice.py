"""Generate Telugu narration using a locally installed Mithi model."""
import argparse
import json
import sys
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--dialogue", type=Path, help="JSON array of dialogue lines")
    args = p.parse_args()
    sys.path.insert(0, str(args.model.resolve()))
    import torch
    torch.set_num_threads(4)
    from mithi_tts import Mithi
    model = Mithi(str(args.model.resolve()), device="cpu")
    lines = (json.loads(args.dialogue.read_text()) if args.dialogue else
             [s["narration"] for s in json.loads(Path(__file__).with_name("alien_story.json").read_text())["scenes"]])
    args.out.mkdir(parents=True, exist_ok=False)
    for i, line in enumerate(lines, 1):
        audio = model.synthesize(line, lang="te", voice="charvi")
        model.save(audio, str(args.out / f"{i:02d}.wav"))
        print(f"Saved scene {i}", flush=True)


if __name__ == "__main__":
    main()
