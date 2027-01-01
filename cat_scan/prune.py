"""Deletes old pictures that got no answer."""

import re

from .store import TEMPORARY, picture_time

DAY = 86_400
# What `write_json` and rsync leave behind when they are stopped.
LEFTOVER = re.compile(rf"{re.escape(TEMPORARY)}.*\.tmp|\.\d+-(cat|random)\.jpg\.\w{{6}}")


def prune(store, settings, now):
    """Returns how many pictures went."""
    oldest = (now - settings.keep_days * DAY) * 1000
    gone = 0
    for name in store.names():
        if picture_time(name) < oldest and not store.answer_path(name).exists():
            store.label_path(name).unlink(missing_ok=True)
            (store.pictures / name).unlink()
            gone += 1
    for folder in (store.pictures, store.labels, store.answers):
        for path in folder.iterdir():
            if LEFTOVER.fullmatch(path.name) and path.lstat().st_mtime < now - DAY:
                path.unlink()
    return gone
