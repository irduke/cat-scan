"""Which pictures the owner is asked about, and the answers.

Each week has its list in week.json. It grows up to the limit as pictures arrive, and what is in it
stays, so that the limit holds.
"""

import bisect
import datetime
import functools
import hashlib
import os
import time

from .store import picture_time, read_json, write_json

ANSWERS = ("cat", "no_cat", "unsure", "wrong_box")


class Refused(Exception):
    pass


def pick(candidates, taken, most, apart):
    """Up to `most` of the candidates, as far in time from each other and from `taken` as can be.

    `candidates` are pairs of name and time. Pictures closer than `apart` are nearly the same.
    """
    chosen = []
    taken = sorted(taken)

    def distance(at):
        # Only the taken ones just before and after can be the nearest.
        here = bisect.bisect_left(taken, at)
        return min((abs(at - t) for t in taken[max(here - 1, 0) : here + 1]), default=float("inf"))

    times = dict(candidates)
    nearest = {name: distance(at) for name, at in times.items()}
    while len(chosen) < most and nearest:
        # The newest first among equals.
        name = max(nearest, key=lambda n: (nearest[n], times[n]))
        if nearest.pop(name) < apart:
            break
        chosen.append(name)
        for other in nearest:
            nearest[other] = min(nearest[other], abs(times[other] - times[name]))
    return chosen


def _week(now):
    year, week, _ = datetime.date.fromtimestamp(now).isocalendar()
    return f"{year}-W{week:02}"


def _answered(store):
    return {f"{p.stem}.jpg" for p in store.answers.glob("*.json")}


def labels(store):
    """The label of each picture that has one."""
    for name in store.names():
        record = read_json(store.label_path(name))
        if record is not None:
            yield name, record


@functools.cache
def _sure(path, written):
    """Whether the detectors agreed. None for a picture that could not be read.

    Kept in memory, as the page asks again after every answer. `written` is when the file was.
    """
    return (read_json(path) or {}).get("sure")


def _plan(store, settings, now):
    """This week's list, with what can be added to it. Saves nothing."""
    plan = read_json(store.state / "week.json")
    if not plan or plan["week"] != _week(now):
        plan = {"week": _week(now), "sure": [], "doubtful": []}
    answered = _answered(store)
    here = set(store.names())
    for kind in ("sure", "doubtful"):
        plan[kind] = [n for n in plan[kind] if n in answered or n in here]

    sure = round(settings.weekly * settings.sure_share)
    most = {"sure": sure, "doubtful": settings.weekly - sure}
    if all(len(plan[kind]) >= most[kind] for kind in most):
        return plan
    asked = answered | set(plan["sure"]) | set(plan["doubtful"])
    candidates = {"sure": [], "doubtful": []}
    for name in here - asked:
        path = store.label_path(name)
        try:
            sure = _sure(path, os.stat(path).st_mtime_ns)
        except FileNotFoundError:
            continue  # not labelled yet
        if sure is not None:
            candidates["sure" if sure else "doubtful"].append((name, picture_time(name)))
    taken = [picture_time(n) for n in asked]
    for kind in ("doubtful", "sure"):
        added = pick(
            candidates[kind],
            taken,
            most[kind] - len(plan[kind]),
            settings.apart_seconds * 1000,
        )
        plan[kind] += added
        taken += [picture_time(n) for n in added]
    return plan


def _pending(store, plan):
    # In an order that does not tell the sure ones from the doubtful.
    names = sorted(
        plan["sure"] + plan["doubtful"], key=lambda n: hashlib.sha256(n.encode()).digest()
    )
    return [n for n in names if not store.answer_path(n).exists()]


def count_waiting(store, settings, now):
    """How many there would be to check, without choosing them yet."""
    return len(_pending(store, _plan(store, settings, now)))


def _update(store, settings, now):
    plan = _plan(store, settings, now)
    write_json(store.state / "week.json", plan)
    return plan


def waiting(store, settings, now):
    """The pictures still to check, in the order in which to show them."""
    with store.lock("answers", wait=True):
        return _pending(store, _update(store, settings, now))


def progress(store, settings, now):
    """The pictures still to check, how many are done, and whether undo is possible."""
    with store.lock("answers", wait=True):
        plan = _update(store, settings, now)
        pending = _pending(store, plan)
        return pending, len(plan["sure"]) + len(plan["doubtful"]) - len(pending)


def answer(store, settings, now, name, choice):
    if choice not in ANSWERS:
        raise Refused("there is no such answer")
    with store.lock("answers", wait=True):
        if name not in _pending(store, _update(store, settings, now)):
            raise Refused("this picture is not being asked about")
        boxes = (read_json(store.label_path(name)) or {}).get("boxes", [])
        # "There is a cat" without a box to agree with means that the box is wrong.
        if choice == "cat" and not boxes:
            choice = "wrong_box"
        write_json(
            store.answer_path(name),
            {"picture": name, "answer": choice, "boxes": boxes, "answered": time.time_ns()},
        )


def undo(store, settings, now):
    """Takes back this week's last answer, and returns its picture, or None."""
    with store.lock("answers", wait=True):
        plan = _update(store, settings, now)
        given = [
            (record["answered"], name)
            for name in plan["sure"] + plan["doubtful"]
            if (record := read_json(store.answer_path(name)))
        ]
        if not given:
            return None
        name = max(given)[1]
        store.answer_path(name).unlink()
        return name
