"""Install the Creator Studio worker as a per-user macOS login service."""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "com.smartliving.creatorstudio"


def main():
    if sys.platform != "darwin":
        raise SystemExit("On this OS use npm run studio with your process manager.")
    runtime = ROOT / "web_app/creator-studio/.runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    plist = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    service = f"{domain}/{LABEL}"
    if subprocess.run(["launchctl", "print", service], capture_output=True).returncode == 0:
        subprocess.run(["launchctl", "bootout", service], check=True)
    # Xcode's embedded Python can be selected by `python3` on macOS but does not
    # reliably resolve this repository's package under launchd. Prefer the system
    # interpreter, which is the same interpreter used by the manual worker check.
    worker_python = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable
    launch_code = ("import sys; sys.path.insert(0, " + repr(str(ROOT)) + "); "
                   "from nexus_video.local_studio.server import main; main()")
    value = {"Label": LABEL, "ProgramArguments": [worker_python, "-c", launch_code],
             "WorkingDirectory": str(ROOT), "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30,
             "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
                                      "PYTHONPATH": str(ROOT), "PYTHONUNBUFFERED": "1"},
             "StandardOutPath": str(runtime / "worker.log"), "StandardErrorPath": str(runtime / "worker-error.log")}
    with plist.open("wb") as file:
        plistlib.dump(value, file)
    subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    print("Creator Studio login worker installed. Keep the Mac on for its daily production slots.")


if __name__ == "__main__":
    main()
