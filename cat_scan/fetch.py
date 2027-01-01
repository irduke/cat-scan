"""Copies new pictures from the source, with rsync. Nothing there is changed."""

import os
import subprocess

from .store import picture_time

DAY_MS = 86_400_000


def _rsync(arguments, names=()):
    done = subprocess.run(
        ["rsync", "--timeout=120", *arguments],
        input="".join(f"{n}\n" for n in names),
        capture_output=True,
        text=True,
        errors="replace",
    )
    # 24: a file was gone before it could be copied, as the source deletes old ones.
    if done.returncode not in (0, 24):
        raise RuntimeError(f"rsync: {done.stderr.strip() or done.returncode}")
    return done.stdout


def _source(source):
    # Without this check, the source would be "/".
    if not source:
        raise RuntimeError("no source is set")
    # As rsync does, take it for a local folder if no colon comes before the first slash.
    if ":" not in source.split("/")[0]:
        source = os.path.expanduser(source)
    # "host:" is the home directory there, and "host:/" would be something else.
    return source if source.endswith((":", "/")) else f"{source}/"


def fetch(store, settings, now):
    """Returns how many pictures came."""
    source = _source(settings.source)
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
        target = f"{store.pictures}/"
        _rsync(["--files-from=-", "--ignore-missing-args", "--", source, target], wanted)
    return len(wanted)
