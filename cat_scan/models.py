"""The model files that are known, each pinned. models.json is also read by Nix."""

import contextlib
import hashlib
import json
import logging
import os
import tempfile
import urllib.request
from pathlib import Path

MODELS = json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8"))
DEFAULT = ["yolox-x", "rtdetr-v2-r101"]
log = logging.getLogger(__name__)


def find(entry, directory):
    """The model file: the one that came with the package, or downloaded into `directory`."""
    packaged = os.environ.get("CAT_SCAN_MODELS")
    if packaged and (Path(packaged) / entry["file"]).is_file():
        return Path(packaged) / entry["file"]
    return download(entry, directory)


def download(entry, directory):
    """Fetches a model file, and keeps it only if it is the pinned one."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / entry["file"]
    if target.exists():
        return target
    log.info("downloading %s", entry["url"])
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".", suffix=".part")
    try:
        digest = hashlib.sha256()
        with os.fdopen(handle, "wb") as file, urllib.request.urlopen(entry["url"]) as response:
            while block := response.read(1 << 20):
                digest.update(block)
                file.write(block)
        if digest.hexdigest() != entry["sha256"]:
            raise RuntimeError(f"{entry['url']} is not the file that was pinned")
        # Readable by all, as models are no secret.
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
    return target
