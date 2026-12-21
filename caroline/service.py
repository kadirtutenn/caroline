"""Keep the watcher running in the background with a macOS LaunchAgent."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = "io.github.caroline.watcher"


def plist_path() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def payload(store: Path, args: list[str]) -> dict:
    logs = Path.home() / "Library/Logs/Caroline"
    # launchd starts with a bare PATH: without this the AI command, yt-dlp and ffmpeg would not be found
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONUNBUFFERED": "1", **{k: v for k, v in os.environ.items() if k.startswith("CAROLINE_")}}
    return {
        "Label": LABEL,
        # caffeinate -is: no sleep while on AC power. A sleeping Mac syncs iCloud rarely, so links would wait for hours.
        "ProgramArguments": ["/usr/bin/caffeinate", "-is", sys.executable, "-m", "caroline", "--store", str(store), "watch", *args],
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": str(logs / "watcher.out.log"),
        "StandardErrorPath": str(logs / "watcher.err.log"),
        "WorkingDirectory": str(Path.home()),
        "EnvironmentVariables": env,
    }


def install(store: Path, args: list[str]) -> dict:
    if sys.platform != "darwin":
        return {"ok": False, "error": "background service is macOS only; run `caroline watch` instead"}
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    (Path.home() / "Library/Logs/Caroline").mkdir(parents=True, exist_ok=True)
    subprocess.run(["launchctl", "unload", str(path)], capture_output=True)
    path.write_bytes(plistlib.dumps(payload(store, args)))
    path.chmod(0o600)  # CAROLINE_MODEL_CMD may carry something private
    proc = subprocess.run(["launchctl", "load", "-w", str(path)], capture_output=True, text=True)
    return {"ok": proc.returncode == 0, "plist": str(path), "error": proc.stderr.strip()}


def uninstall() -> dict:
    path = plist_path()
    if path.is_file():
        subprocess.run(["launchctl", "unload", "-w", str(path)], capture_output=True)
        path.unlink()
        return {"ok": True, "removed": str(path)}
    return {"ok": True, "removed": None}
