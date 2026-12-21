"""caroline init | run | watch | install | uninstall | rollback"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from caroline import curate, model, phone, pipeline, service, watcher


def init(store: Path, link_inbox: Path | None, file_inbox: Path | None) -> dict:
    root = watcher.default_icloud_root()
    links, files = link_inbox or root / "Brain-Link-Inbox", file_inbox or root / "Brain-File-Inbox"
    for folder in (store / "Inbox", links, files):
        folder.mkdir(parents=True, exist_ok=True)
    chromium = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, text=True)
    return {"ok": True, "vault": str(store), "link_inbox": str(links), "file_inbox": str(files), "reading_folder": str(phone.out_dir()),
            "ai_engine": model.engine(), "pdf": "ready" if chromium.returncode == 0 else f"not ready: {chromium.stderr.strip()[-200:]}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="caroline", description="Share a link from your phone; get notes, reading cards and skill drafts in your own vault.")
    parser.add_argument("--store", default=os.environ.get("BRAIN_STORE_PATH", "~/Caroline"), help="vault folder (default: $BRAIN_STORE_PATH or ~/Caroline)")
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {
        "init": "create the vault and the phone folders",
        "run": "process everything waiting, once",
        "watch": "keep processing while this window is open",
        "install": "keep processing in the background (macOS)",
        "uninstall": "remove the background service",
        "rollback": "undo the last topic Caroline added by itself",
    }
    for name, text in commands.items():
        cmd = sub.add_parser(name, help=text)
        if name in ("init", "run", "watch", "install"):
            cmd.add_argument("--link-inbox", help="folder the phone writes links into (default: iCloud Drive/Brain-Link-Inbox)")
            cmd.add_argument("--file-inbox", help="folder the phone drops files into (default: iCloud Drive/Brain-File-Inbox)")
        if name in ("watch", "install"):
            cmd.add_argument("--interval", type=float, default=15.0, help="seconds between checks")
        if name == "run":
            cmd.add_argument("--dry-run", action="store_true", help="show how many notes wait, change nothing, call no AI")
    args = parser.parse_args(argv)

    store = Path(args.store).expanduser().resolve()
    links = Path(args.link_inbox).expanduser().resolve() if getattr(args, "link_inbox", None) else None
    files = Path(args.file_inbox).expanduser().resolve() if getattr(args, "file_inbox", None) else None
    if args.command == "init":
        result = init(store, links, files)
    elif args.command == "run":
        result = pipeline.run(store, dry=True) if args.dry_run else watcher.run_once(store, links, files)
    elif args.command == "watch":
        watcher.watch(store, links, files, args.interval)
        return 0
    elif args.command == "install":
        extra = ["--interval", str(args.interval)]
        extra += ["--link-inbox", str(links)] if links else []
        extra += ["--file-inbox", str(files)] if files else []
        result = service.install(store, extra)
    elif args.command == "uninstall":
        result = service.uninstall()
    else:
        result = {"ok": True, "result": curate.rollback(store)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok", True) else 1
