"""Tells the owner that pictures wait, by running the command from the settings."""

import logging
import os
import signal
import subprocess
import tempfile

from . import review
from .store import read_json, write_json

log = logging.getLogger(__name__)
WEEK = 7 * 86_400


def _run(command, timeout):
    # Its output goes to a file: a pipe would be waited on while any child of it lives.
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=errors,
            start_new_session=True,
        )
        try:
            code = process.wait(timeout)
        finally:
            if process.returncode is None:
                # Also what it started.
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        if code:
            errors.seek(0)
            said = errors.read(2000).decode(errors="replace").strip()
            raise RuntimeError(f"the notify command ended with {code}: {said}")


def notify(store, settings, now):
    """Returns whether it told. A command that failed is tried again next time."""
    if not settings.notify:
        return False
    last = read_json(store.state / "notified.json")
    if last and now - last["time"] < WEEK:
        return False
    count = review.count_waiting(store, settings, now)
    # A week never has more than `weekly`, so a higher number would never be reached.
    if count < max(1, min(settings.notify_at, settings.weekly)):
        return False
    pictures = "picture waits" if count == 1 else "pictures wait"
    text = f"{count} {pictures} to be checked."
    _run([*settings.notify, "cat-scan", text], settings.notify_timeout)
    write_json(store.state / "notified.json", {"time": now})
    return True
