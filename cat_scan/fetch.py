"""Copies new pictures from the source, with rsync. Nothing there is changed."""

import os
import subprocess
from pathlib import Path

from .store import picture_time

DAY_MS = 86_400_000


def _rsync(arguments, names=None):
    done = subprocess.run(
        ["rsync", "--timeout=120", *arguments],
        input=None if names is None else "".join(f"{n}\0" for n in names),
        stdin=subprocess.DEVNULL if names is None else None,
        capture_output=True,
        text=True,
        errors="replace",
    )
    # 24: a file was gone before it could be copied, as the source deletes old ones.
    if done.returncode not in (0, 24):
        raise RuntimeError(f"rsync: {done.stderr.strip() or done.returncode}")
    return done.stdout


def _source(store, source):
    if not source:
        raise RuntimeError("no source is set")
    # As rsync does, take it for a local folder if no colon comes before the first slash.
    if ":" not in source.split("/")[0]:
        folder = Path(source).expanduser().resolve()
        if folder.is_relative_to(store.root.resolve()):
            raise RuntimeError("the source cannot be in the data directory")
        source = str(folder)
    # "host:" is the home directory there, and "host:/" would be something else.
    return source if source.endswith((":", "/")) else f"{source}/"


def fetch(store, settings, now):
    """Returns how many pictures came."""
    source = _source(store, settings.source)
    # What is older than this is not kept, and so was pruned, or would be at once.
    oldest = now * 1000 - settings.keep_days * DAY_MS
    wanted = []
    for line in _rsync(["--list-only", "--", source]).splitlines():
        # Permissions, size, date, time, name. Only plain files.
        fields = line.split(maxsplit=4)
        if len(fields) != 5 or not fields[0].startswith("-"):
            continue
        name = fields[4]
        taken = picture_time(name)
        if taken is None or taken < oldest:
            continue
        if any(
            path.exists()
            for path in (store.pictures / name, store.label_path(name), store.answer_path(name))
        ):
            continue
        wanted.append(name)
    if wanted:
        before = len(os.listdir(store.pictures))
        _rsync(
            [
                "--from0",
                "--files-from=-",
                "--no-links",
                "--ignore-missing-args",
                "--chmod=F600",
                "--",
                source,
                f"{store.pictures}/",
            ],
            wanted,
        )
        return len(os.listdir(store.pictures)) - before
    return 0
