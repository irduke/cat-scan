"""The data directory: what is in it, and how it is written.

pictures/<name>.jpg   as the source named them
labels/<name>.json    what the detectors found
answers/<name>.json   what the owner said
"""

import contextlib
import fcntl
import json
import logging
import os
import re
import tempfile
from pathlib import Path

NAME = re.compile(r"(\d{1,15})-(cat|random)\.jpg", re.ASCII)
log = logging.getLogger(__name__)
# Says that a folder is ours.
MARKER = ".cat-scan"
TEMPORARY = ".cat-scan-"


def picture_time(name):
    """When the picture was taken, in milliseconds since 1970. None for any other name."""
    match = NAME.fullmatch(name)
    return int(match[1]) if match else None


def write_json(path, value):
    """Writes the whole file or nothing. `prune` deletes what a failed write leaves behind."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=TEMPORARY, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(value, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def read_json(path, default=None):
    """What is in the file, or `default` if there is none or it is damaged."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except ValueError:
        log.warning("skipping %s, which is damaged", path)
        return default


class Unsafe(Exception):
    """A data folder that we must not touch."""


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.pictures = self.root / "pictures"
        self.labels = self.root / "labels"
        self.answers = self.root / "answers"
        # The pictures show a home, so nobody else may read what we make. The mode of a folder
        # that is there already is its owner's business.
        os.umask(0o077)
        self.root.mkdir(parents=True, exist_ok=True)
        entries = os.listdir(self.root)
        # Never take over a folder with other things in it: pruning deletes files.
        if entries and MARKER not in entries:
            raise Unsafe(
                f"{self.root} has other things in it, and cat-scan did not make it. "
                "Set `data` to an empty or new folder."
            )
        (self.root / MARKER).touch()
        for directory in (self.pictures, self.labels, self.answers):
            directory.mkdir(exist_ok=True)

    def label_path(self, name):
        return self.labels / f"{name.removesuffix('.jpg')}.json"

    def answer_path(self, name):
        return self.answers / f"{name.removesuffix('.jpg')}.json"

    def names(self):
        """The pictures that are here."""
        return [n for n in os.listdir(self.pictures) if picture_time(n) is not None]

    @contextlib.contextmanager
    def lock(self, what):
        """Yields whether the lock is ours. It ends with the process, however that ends."""
        with open(self.root / f"{what}.lock", "w") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True
