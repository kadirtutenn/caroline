"""The whole automatic chain, in order. Each stage is independent: one failing never blocks the next.

    curate    dedupe, enrich, route, learn                (curate.py)
    reading   a teaching note for every source worth reading   (reading.py)
    phone     PDFs, read marks, the status page             (phone.py)
    questions answers to what was asked from the phone      (questions.py)
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from caroline import curate, media, model, phone, questions, reading


def run(store: Path, ask: curate.Ask = model.ask, dry: bool = False, folder: Path | None = None, render: phone.Render = phone.default_render,
        ask_media: media.AskMedia = model.ask_media, collector=media.collect) -> dict:
    store = store.expanduser().resolve()
    media_report = None
    if not dry and ask_media is model.ask_media and not model.reads_media():
        media_report = {"skipped": f"engine '{model.engine()}' cannot read images or audio"}
    elif not dry:  # media first: a post whose substance is a picture must be read before it is judged
        try:
            media_report = media.recover(store, ask=ask_media, collector=collector)
        except Exception as exc:  # noqa: BLE001 - never blocks the rest
            media_report = {"error": f"{type(exc).__name__}: {exc}"}
    report = curate.run(store, ask=ask, dry=dry)
    if media_report is not None:
        report["media"] = media_report
    if not report.get("ok") or dry:
        return report
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = folder or phone.out_dir()
    for name, stage in (
        ("reading", lambda: {**reading.generate(store, ask, run_id), "tidied": reading.repair(store)}),
        ("questions", lambda: questions.process(store, ask, folder)),
        ("phone", lambda: phone.sync(store, folder, render, report)),
    ):
        try:
            report[name] = stage()
        except Exception as exc:  # noqa: BLE001 - a broken stage must not stop the others or the import
            report[name] = {"error": f"{type(exc).__name__}: {exc}"}
    # a question answered this run belongs on this run's status page
    if report.get("questions", {}).get("answered") or report.get("questions", {}).get("read_marked"):
        try:
            report["phone"] = phone.sync(store, folder, render, report)
        except Exception as exc:  # noqa: BLE001
            report["phone"] = {"error": f"{type(exc).__name__}: {exc}"}
    report["model_tokens"] = dict(model.USAGE)
    curate.log(store, event="pipeline", **{k: v for k, v in report.items() if k in ("run", "enriched", "reading", "questions", "phone", "model_tokens")})
    return report
