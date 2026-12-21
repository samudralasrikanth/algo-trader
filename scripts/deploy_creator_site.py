"""Stage public web files without uploading local creator credentials or raw media."""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web_app"
SITE = "f5474525-5305-4487-b0d8-e5b66d0566cb"


def stage(destination):
    def ignore(directory, names):
        excluded = [name for name in names if name.startswith(".")]
        if Path(directory) == WEB / "creator-studio":
            excluded += ["generated", "cinematic", "voices", "videos"]
        return excluded

    shutil.copytree(WEB, destination, ignore=ignore, dirs_exist_ok=True)
    for platform in ("youtube", "instagram", "facebook"):
        relative = Path("creator-studio/generated") / f"pilot-{platform}"
        source = WEB / relative
        target = destination / relative
        target.mkdir(parents=True, exist_ok=True)
        for name in ("video.mp4", "poster.jpg", "script.txt", "captions.srt", "sources.json"):
            if (source / name).is_file():
                shutil.copy2(source / name, target / name)
    snapshot = destination / "creator-studio/operations/status-snapshot.json"
    if (WEB / "creator-studio/.runtime/pipeline.json").exists() or not snapshot.is_file():
        subprocess.run([sys.executable, "-m", "nexus_video.local_studio.pipeline", "--snapshot",
                        str(snapshot)], cwd=ROOT, check=True)
    print(f"Public deployment staged ({sum(p.stat().st_size for p in destination.rglob('*') if p.is_file()) / 1e6:.1f} MB)", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage-only", type=Path)
    args = parser.parse_args()
    if args.stage_only:
        if args.stage_only.exists() and any(args.stage_only.iterdir()):
            parser.error("Staging directory must be empty")
        stage(args.stage_only.resolve())
        return
    with tempfile.TemporaryDirectory(prefix="creator-public-") as folder:
        stage(Path(folder))
        subprocess.run(["netlify", "deploy", "--dir", folder, "--functions", "netlify/functions",
                        "--site", SITE, "--prod", "--no-build"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
