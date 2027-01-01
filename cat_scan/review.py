"""Which pictures the owner is asked about, and the answers.

Each week has its list in week.json. It grows up to the limit as pictures arrive, and what is in it
stays, so that the limit holds.

The pictures that the detectors disagree about are what the owner is needed for. Those that they
were sure of, with a cat and without one, measure how often they are wrong, so each of the two is a
random sample of its own.
"""

import bisect
import datetime
import functools
import hashlib
import os
import time

from .store import picture_time, read_json, write_json

ANSWERS = ("cat", "no_cat", "unsure", "wrong_box")
KINDS = ("sure_cat", "sure_empty", "doubtful")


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


def sample(pictures, asked, most, apart, seed):
    """Up to `most` pictures at random, one a visit.

    `pictures` are pairs of name and time. Those less than `apart` after one another are one visit,
    which is as likely to be picked as any other. A visit with a picture in `asked` had its turn.
    """

    def rank(name):
        # Random, but the same each time for the same seed.
        return hashlib.sha256(f"{seed} {name}".encode()).digest()

    visits, last = [], float("-inf")
    for name, at in sorted(pictures, key=lambda p: p[1]):
        if at - last >= apart:
            visits.append([])
        visits[-1].append(name)
        last = at
    free = sorted((v for v in visits if not asked.intersection(v)), key=lambda v: rank(v[0]))
    return [min(visit, key=rank) for visit in free[: max(most, 0)]]


def _week(now):
    year, week, _ = datetime.date.fromtimestamp(now).isocalendar()
    return f"{year}-W{week:02}"


def _answered(store):
    return {f"{p.stem}.jpg" for p in store.answers.glob("*.json")}


def labels(store):
    """The label of each picture that has one. Empty for a damaged one."""
    for name in store.names():
        path = store.label_path(name)
        if path.exists():
            yield name, read_json(path, {})


def kind_of(record):
    """The part of the list that a label belongs to. None if it says nothing."""
    if "sure" not in record:
        return None
    if not record["sure"]:
        return "doubtful"
    return "sure_cat" if record.get("boxes") else "sure_empty"


@functools.cache
def _kind(path, written):
    # Kept in memory, as the page asks again after every answer. `written` is when the file was.
    return kind_of(read_json(path, {}))


def _listed(plan):
    return [name for kind in KINDS for name in plan.get(kind, [])]


def listed(store):
    """The pictures of the list."""
    return _listed(read_json(store.root / "week.json", {}))


def _plan(store, settings, now):
    """This week's list, with what can be added to it. Saves nothing."""
    week = _week(now)
    saved = read_json(store.root / "week.json", {})
    if saved.get("week") != week:
        saved = {}
    answered = _answered(store)
    here = set(store.names())
    plan = {kind: [n for n in saved.get(kind, []) if n in answered or n in here] for kind in KINDS}
    plan["week"] = week

    sure = round(settings.weekly * settings.sure_share)
    most = {
        "sure_cat": sure - sure // 2,
        "sure_empty": sure // 2,
        "doubtful": settings.weekly - sure,
    }
    if all(len(plan[kind]) >= most[kind] for kind in KINDS):
        return plan
    found = {kind: [] for kind in KINDS}
    for name in here:
        path = store.label_path(name)
        try:
            kind = _kind(path, os.stat(path).st_mtime_ns)
        except FileNotFoundError:
            continue  # not labelled yet
        if kind:
            found[kind].append((name, picture_time(name)))

    apart = settings.apart_seconds * 1000
    asked = answered | set(_listed(plan))
    # The samples first: nothing else may decide what gets into them.
    for kind in ("sure_cat", "sure_empty"):
        added = sample(found[kind], asked, most[kind] - len(plan[kind]), apart, week)
        plan[kind] += added
        asked |= set(added)
    plan["doubtful"] += pick(
        [p for p in found["doubtful"] if p[0] not in asked],
        [picture_time(n) for n in asked],
        most["doubtful"] - len(plan["doubtful"]),
        apart,
    )
    return plan


def _pending(store, plan):
    # In an order that does not tell the sure ones from the doubtful.
    names = sorted(_listed(plan), key=lambda n: hashlib.sha256(n.encode()).digest())
    return [n for n in names if not store.answer_path(n).exists()]


def count_waiting(store, settings, now):
    """How many there would be to check, without choosing them yet."""
    return len(_pending(store, _plan(store, settings, now)))


def _update(store, settings, now):
    plan = _plan(store, settings, now)
    write_json(store.root / "week.json", plan)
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
        return pending, len(_listed(plan)) - len(pending)


def answer(store, settings, now, name, choice):
    if choice not in ANSWERS:
        raise Refused("there is no such answer")
    with store.lock("answers", wait=True):
        if name not in _pending(store, _update(store, settings, now)):
            raise Refused("this picture is not being asked about")
        record = read_json(store.label_path(name), {})
        boxes = record.get("boxes", [])
        # "There is a cat" without a box to agree with means that the box is wrong.
        if choice == "cat" and not boxes:
            choice = "wrong_box"
        write_json(
            store.answer_path(name),
            {
                "picture": name,
                "answer": choice,
                "boxes": boxes,
                "sure": record.get("sure"),
                "answered": time.time_ns(),
            },
        )


def undo(store, settings, now):
    """Takes back this week's last answer, and returns its picture, or None."""
    with store.lock("answers", wait=True):
        plan = _update(store, settings, now)
        given = [
            (record["answered"], name)
            for name in _listed(plan)
            if "answered" in (record := read_json(store.answer_path(name), {}))
        ]
        if not given:
            return None
        name = max(given)[1]
        store.answer_path(name).unlink()
        return name
