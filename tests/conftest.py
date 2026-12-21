"""Keep every test away from the real vault and the real iCloud Drive.

Several modules resolve ``Path.home()`` or ``BRAIN_STORE_PATH`` at call time
(iCloud ledgers, default store). Without this fixture a test run could write
into the real vault or iCloud Drive.
"""

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate_home(tmp_path_factory, monkeypatch):
    # Playwright finds its browsers under ~/Library/Caches; keep the real cache visible.
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / "Library/Caches/ms-playwright")
    if Path(browsers).is_dir():
        monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", browsers)
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("BRAIN_STORE_PATH", str(home / "Brain"))
    return home

