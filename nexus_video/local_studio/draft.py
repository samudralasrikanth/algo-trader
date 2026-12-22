"""Turn a topic and editor supplied, sourced points into an editable scene script."""
import argparse
import json
from pathlib import Path


def draft(topic, points):
    if not topic.strip() or not points:
        raise ValueError("Provide a topic and at least one sourced point")
    scenes = [{"heading": "The topic", "labels": ["A short guide"],
               "narration": f"Here is a short guide to {topic}. Let's walk through the steps.",
               "source": "Editorial introduction"}]
    for point in points:
        for key in ("heading", "label", "text", "source"):
            if not str(point.get(key, "")).strip():
                raise ValueError(f"Missing point field: {key}")
        scenes.append({"heading": point["heading"], "labels": [point["label"]],
                       "narration": point["text"], "source": point["source"]})
    scenes.append({"heading": "Review the steps", "labels": ["Review"],
                   "narration": "Review the steps and decide which one to try first.",
                   "source": "Editorial closing"})
    return {"topic": topic, "scenes": scenes}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--topic", required=True)
    p.add_argument("--points", type=Path, required=True, help="JSON array of heading, label, text, source")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = draft(args.topic, json.loads(args.points.read_text()))
    with args.out.open("x") as f:
        json.dump(result, f, indent=2)
    print(args.out)


if __name__ == "__main__":
    main()
