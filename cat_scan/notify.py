"""Tells the owner that pictures wait, by running the command from the settings."""

import os
import signal
import subprocess

from . import review
from .store import read_json, write_json

WEEK = 7 * 86_400
TIMEOUT = 60


def _run(command):
    """Errors name neither the arguments nor the output: either may hold a password."""
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        code = process.wait(TIMEOUT)
    except subprocess.TimeoutExpired:
        # Also what it started.
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise RuntimeError(f"the notify command took more than {TIMEOUT} s") from None
    if code:
        raise RuntimeError(f"the notify command ended with {code}; run it by hand to see why")


def notify(store, settings, now):
    """Returns whether it told."""
    if not settings.notify:
        return False
    noted = store.root / "notified.json"
    # A time in the future is from a clock that was wrong.
    if now - WEEK < read_json(noted, {}).get("time", 0) <= now:
        return False
    count = review.count_waiting(store, settings, now)
    # A week never has more than `weekly`, so a higher number would never be reached.
    if count < max(1, min(settings.notify_at, settings.weekly)):
        return False
    # Noted before the command runs, so that one which sends and then fails does not send again.
    write_json(noted, {"time": now})
    pictures = "picture waits" if count == 1 else "pictures wait"
    _run([*settings.notify, "cat-scan", f"{count} {pictures} to be checked."])
    return True
