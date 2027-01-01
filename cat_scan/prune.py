"""Deletes pictures that got no answer, once they are old or take too much space."""

import contextlib
import re

from .store import TEMPORARY, picture_time

DAY = 86_400
# What `write_json` and rsync leave behind when they are stopped.
LEFTOVER = re.compile(rf"{re.escape(TEMPORARY)}.*\.tmp|\.\d+-(cat|random)\.jpg\.\w{{6}}")


def prune(store, settings, now):
    """Returns how many pictures went."""
    oldest = (now - settings.keep_days * DAY) * 1000
    sizes = {}
    for name in store.names():
        # One that has gone meanwhile takes no space.
        with contextlib.suppress(FileNotFoundError):
            sizes[name] = (store.pictures / name).stat().st_size
    total = sum(sizes.values())
    most = settings.keep_gigabytes * 1e9 or float("inf")
    gone = 0
    for name in sorted(sizes, key=picture_time):
        if picture_time(name) >= oldest and total <= most:
            break
        if not store.answer_path(name).exists():
            store.label_path(name).unlink(missing_ok=True)
            (store.pictures / name).unlink(missing_ok=True)
            total -= sizes[name]
            gone += 1
    for folder in (store.pictures, store.labels, store.answers):
        for path in folder.iterdir():
            if LEFTOVER.fullmatch(path.name) and path.lstat().st_mtime < now - DAY:
                path.unlink()
    return gone
