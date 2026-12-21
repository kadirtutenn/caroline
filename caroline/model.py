"""The one place that talks to an AI. Prompt in, plain text out.

Pick the engine with CAROLINE_MODEL_CMD: any command that reads the prompt on stdin and prints the answer, for example
"ollama run <model>". Without it Caroline uses the first CLI it finds: `agy` (Antigravity), then `claude` (Claude Code).

Captured pages are untrusted text, so the model gets an empty working folder and, for Claude Code, no tools at all.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

USAGE: Counter = Counter()  # model tokens spent in this process, reported by every run
TIMEOUT = 900


class ModelError(RuntimeError):
    """No engine, or the engine failed. Notes stay where they are and are retried on the next run."""


def language() -> str:
    return os.environ.get("CAROLINE_LANG", "Turkish")


def which(name: str) -> str | None:
    local = Path.home() / ".local/bin" / name
    return shutil.which(name) or (str(local) if local.is_file() else None)


def engine() -> str:
    if os.environ.get("CAROLINE_MODEL_CMD"):
        return "custom"
    return next((name for name in ("agy", "claude") if which(name)), "none")


def _run(args: list[str], cwd: str | Path, stdin: str | None = None, timeout: int = TIMEOUT) -> str:
    proc = subprocess.run(args, input=stdin, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    if proc.returncode or not proc.stdout.strip():
        raise ModelError(f"{Path(args[0]).name} exited with {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-200:] or 'no output'}")
    return proc.stdout


def _unwrap(stdout: str, key: str) -> str:
    """Both CLIs wrap the answer in a JSON envelope that also carries the token usage."""
    try:
        env = json.loads(stdout)
    except json.JSONDecodeError:
        return stdout
    if not isinstance(env, dict) or key not in env:
        return stdout
    usage = env.get("usage") or {}
    USAGE.update(calls=1, input=usage.get("input_tokens", 0), output=usage.get("output_tokens", 0))
    if env.get("is_error"):
        raise ModelError(str(env[key])[:200])
    if not env[key] and env.get("denied_actions"):
        raise ModelError(f"model needed a denied action: {env['denied_actions']}")
    return env[key]


def ask(prompt: str) -> str:
    kind = engine()
    with tempfile.TemporaryDirectory() as empty:  # empty cwd: the model never sees the vault
        if kind == "custom":
            return _run(shlex.split(os.environ["CAROLINE_MODEL_CMD"]), empty, stdin=prompt)
        if kind == "agy":
            return _unwrap(_run([which("agy"), "-p", prompt, "--output-format", "json", "--effort", "low"], empty), "response")
        if kind == "claude":
            return _unwrap(_run([which("claude"), "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--no-session-persistence"], empty, stdin=prompt), "result")
    raise ModelError("no AI engine found: install agy or claude, or set CAROLINE_MODEL_CMD")


def reads_media() -> bool:
    """Reading images and audio needs an engine that opens files; only agy is wired up for that."""
    return engine() == "agy"


def ask_media(prompt: str, folder: Path) -> str:
    """The files are named explicitly in the prompt and live in `folder`."""
    return _unwrap(_run([which("agy"), "-p", prompt, "--output-format", "json", "--effort", "low", "--add-dir", str(folder)], folder, timeout=1200), "response")
