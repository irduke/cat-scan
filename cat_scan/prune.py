"""Deletes old pictures that got no answer."""

import logging
import os
import re

from .store import TEMPORARY, picture_time

log = logging.getLogger(__name__)
DAY = 86_400
# The names that rsync and `write_json` give to what they have not finished.
RSYNC_LEFTOVER = re.compile(r"\.\d{1,15}-(cat|random)\.jpg\.\w{6}", re.ASCII)
OUR_LEFTOVER = re.compile(re.escape(TEMPORARY) + r".*\.tmp")


def _clock_seems_wrong(store, settings, now):
    """Whether the newest picture is from long ago or from the future."""
    times = [picture_time(name) / 1000 for name in store.names()]
    if not times:
        return False
    age = now - max(times)
    if -DAY <= age <= 2 * settings.keep_days * DAY:
        return False
    log.warning(
        "nothing is pruned: the newest picture is from %.0f days %s. Is the clock right, "
        "and do pictures still arrive?",
        abs(age) / DAY,
        "ago" if age > 0 else "in the future",
    )
    return True


def prune(store, settings, now):
    """Returns how many pictures went."""
    oldest = (now - settings.keep_days * DAY) * 1000

    def old(name):
        taken = picture_time(name)
        return taken is not None and taken < oldest and not store.answer_path(name).exists()

    # Deleting cannot be undone, so rather too late than too early.
    if _clock_seems_wrong(store, settings, now):
        return 0
    gone = 0
    with store.lock("answers", wait=True):
        # Also labels whose picture is gone already.
        labelled = {f"{p.stem}.jpg" for p in store.labels.glob("*.json")}
        for name in labelled | set(store.names()):
            if old(name):
                gone += (store.pictures / name).exists()
                (store.pictures / name).unlink(missing_ok=True)
                store.label_path(name).unlink(missing_ok=True)
    _clean(store, now)
    return gone


def _clean(store, now):
    """Deletes what an interrupted write left behind: our own files, in our own folders."""
    for directory, leftover in (
        (store.pictures, RSYNC_LEFTOVER),
        (store.labels, OUR_LEFTOVER),
        (store.answers, OUR_LEFTOVER),
        (store.state, OUR_LEFTOVER),
    ):
        with os.scandir(directory) as entries:
            for entry in entries:
                if (
                    leftover.fullmatch(entry.name)
                    and entry.is_file(follow_symlinks=False)
                    and entry.stat(follow_symlinks=False).st_mtime < now - DAY
                ):
                    os.unlink(entry)
