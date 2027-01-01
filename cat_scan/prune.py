"""Deletes old pictures that got no answer."""

import os

from .store import picture_time

DAY = 86_400


def prune(store, settings, now):
    """Returns how many pictures went."""
    oldest = (now - settings.keep_days * DAY) * 1000

    def old(name):
        taken = picture_time(name)
        return taken is not None and taken < oldest and not store.answer_path(name).exists()

    gone = 0
    with store.lock("answers", wait=True):
        # Also labels whose picture is gone already.
        labelled = {f"{p.stem}.jpg" for p in store.labels.glob("*.json")}
        for name in labelled | set(store.names()):
            if old(name):
                gone += (store.pictures / name).exists()
                (store.pictures / name).unlink(missing_ok=True)
                store.label_path(name).unlink(missing_ok=True)
    # What an interrupted write left behind.
    for directory in (store.root, store.pictures, store.labels, store.answers):
        for entry in os.scandir(directory):
            if entry.name.startswith(".") and entry.stat().st_mtime < now - DAY:
                os.unlink(entry)
    return gone
