"""Small subprocess entry point for optional local Mithi narration."""
import argparse
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--voice", choices=("charvi", "satvik"), default="charvi")
    args = parser.parse_args()
    sys.path.insert(0, args.model)
    import torch
    torch.set_num_threads(4)
    from mithi_tts import Mithi
    model = Mithi(args.model, device="cpu")
    for index, text in enumerate(json.loads(args.segments.read_text())):
        model.save(model.synthesize(text, lang="en", voice=args.voice),
                   str(args.out / f"voice-{index:02}.wav"))
        print(f"Narrated sentence {index + 1}", flush=True)


if __name__ == "__main__":
    main()
