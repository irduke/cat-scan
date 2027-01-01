"""The data directory: what is in it, and how it is written.

pictures/<name>.jpg   as the source named them
labels/<name>.json    what the detectors found
answers/<name>.json   what the owner said
state/                this week's list, and when the owner was last told
"""

import contextlib
import fcntl
import json
import os
import re
import tempfile
from pathlib import Path

NAME = re.compile(r"(\d{1,15})-(cat|random)\.jpg", re.ASCII)
# Says that a folder is ours.
MARKER = ".cat-scan"
TEMPORARY = ".cat-scan-"


def picture_time(name):
    """When the picture was taken, in milliseconds since 1970. None for any other name."""
    match = NAME.fullmatch(name)
    return int(match[1]) if match else None


def write_json(path, value):
    """Writes the whole file or nothing."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=TEMPORARY, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(value, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


class Unsafe(Exception):
    """A data folder that we must not touch."""


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.pictures = self.root / "pictures"
        self.labels = self.root / "labels"
        self.answers = self.root / "answers"
        self.state = self.root / "state"
        # The pictures show a home: nobody else may read them.
        # The mode of a folder that is there already is its owner's business. What we make in it,
        # only we can read.
        os.umask(0o077)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        entries = os.listdir(self.root)
        # Never take over a folder with other things in it: pruning deletes files.
        if entries and MARKER not in entries:
            raise Unsafe(
                f"{self.root} has other things in it, and cat-scan did not make it. "
                "Set `data` to an empty or new folder."
            )
        (self.root / MARKER).touch()
        for directory in (self.pictures, self.labels, self.answers, self.state):
            if directory.is_symlink():
                raise Unsafe(f"{directory} is a link, which cat-scan does not follow")
            directory.mkdir(mode=0o700, exist_ok=True)

    def label_path(self, name):
        return self.labels / f"{name.removesuffix('.jpg')}.json"

    def answer_path(self, name):
        return self.answers / f"{name.removesuffix('.jpg')}.json"

    def names(self):
        """The pictures that are here."""
        with os.scandir(self.pictures) as entries:
            return [
                e.name
                for e in entries
                if picture_time(e.name) is not None and e.is_file(follow_symlinks=False)
            ]

    @contextlib.contextmanager
    def lock(self, what, wait=False):
        """Yields whether the lock is ours. It ends with the process, however that ends."""
        with open(self.root / f"{what}.lock", "w") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except BlockingIOError:
                yield False
                return
            yield True
