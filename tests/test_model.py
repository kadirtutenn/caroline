import json
import sys
import types

import pytest

from caroline import model


def test_custom_command_gets_the_prompt_on_stdin(monkeypatch):
    monkeypatch.setenv("CAROLINE_MODEL_CMD", f"{sys.executable} -c \"import sys; print(sys.stdin.read().upper())\"")
    assert model.engine() == "custom" and model.ask("hello").strip() == "HELLO" and not model.reads_media()


def test_a_failing_or_missing_engine_raises_instead_of_returning_garbage(monkeypatch):
    monkeypatch.setenv("CAROLINE_MODEL_CMD", f"{sys.executable} -c \"import sys; sys.exit('not signed in')\"")
    with pytest.raises(model.ModelError, match="not signed in"):
        model.ask("x")
    monkeypatch.delenv("CAROLINE_MODEL_CMD")
    monkeypatch.setattr(model, "which", lambda name: None)
    with pytest.raises(model.ModelError, match="no AI engine"):
        model.ask("x")


def test_claude_runs_without_tools_because_captured_pages_are_untrusted(monkeypatch):
    seen = {}

    def fake_run(args, **kw):
        seen.update(args=args, stdin=kw["input"])
        return types.SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"result": "answer", "usage": {"input_tokens": 3}}))

    monkeypatch.delenv("CAROLINE_MODEL_CMD", raising=False)
    monkeypatch.setattr(model, "which", lambda name: "/bin/claude" if name == "claude" else None)
    monkeypatch.setattr(model.subprocess, "run", fake_run)
    assert model.ask("prompt") == "answer" and seen["stdin"] == "prompt"
    assert seen["args"][seen["args"].index("--tools") + 1] == ""
