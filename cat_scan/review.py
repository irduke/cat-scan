"""Which pictures the owner is asked about, and the answers.

Only the answers are saved. A week has so many places for each kind, less those answered in it, and
they are filled at random, the same way all week. What waits can shift as pictures arrive.

The pictures that the detectors disagree about are what the owner is needed for. Those that they
were sure of, with a cat and without one, measure how often they are wrong.
"""

import collections
import datetime
import hashlib

from .store import picture_time, read_json, write_json

ANSWERS = ("cat", "no_cat", "unsure", "wrong_box")
KINDS = ("sure_cat", "sure_empty", "doubtful")
# The share of a week's places for pictures that the detectors were sure of.
SURE_SHARE = 0.25
# Pictures closer in time than this, in seconds, are nearly the same.
APART = 30


class Refused(Exception):
    pass


def _rank(seed, name):
    """Random, but the same each time for the same seed."""
    return hashlib.sha256(f"{seed} {name}".encode()).digest()


def sample(pictures, asked, most, apart, seed):
    """Up to `most` pictures at random, one a visit.

    `pictures` are pairs of name and time. Those less than `apart` after one another are one visit,
    which is as likely to be picked as any other. A visit with a picture in `asked` had its turn.
    """
    visits, last = [], float("-inf")
    for name, at in sorted(pictures, key=lambda p: p[1]):
        if at - last >= apart:
            visits.append([])
        visits[-1].append(name)
        last = at
    free = sorted((v for v in visits if not asked.intersection(v)), key=lambda v: _rank(seed, v[0]))
    return [min(visit, key=lambda n: _rank(seed, n)) for visit in free[: max(most, 0)]]


def _week(now):
    year, week, _ = datetime.date.fromtimestamp(now).isocalendar()
    return f"{year}-W{week:02}"


def kind_of(record):
    """The kind of a label or answer. None if it says nothing."""
    if "sure" not in record:
        return None
    if not record["sure"]:
        return "doubtful"
    return "sure_cat" if record.get("boxes") else "sure_empty"


def _answers(store):
    return {f"{p.stem}.jpg": read_json(p, {}) for p in store.answers.glob("*.json")}


def _this_week(answers, now):
    week = _week(now)
    return {n: a for n, a in answers.items() if "answered" in a and _week(a["answered"]) == week}


def done(store, now):
    """How many were answered this week."""
    return len(_this_week(_answers(store), now))


def waiting(store, settings, now):
    """The pictures to check, in the order in which to show them."""
    answers = _answers(store)
    given = collections.Counter(map(kind_of, _this_week(answers, now).values()))
    found = {kind: [] for kind in KINDS}
    for name in store.names():
        kind = kind_of(read_json(store.label_path(name), {}))
        if kind:
            found[kind].append((name, picture_time(name)))

    sure = round(settings.weekly * SURE_SHARE)
    places = (sure - sure // 2, sure // 2, settings.weekly - sure)
    chosen = []
    for kind, most in zip(KINDS, places, strict=True):
        free = most - given[kind]
        chosen += sample(found[kind], set(answers), free, APART * 1000, _week(now))
    # In an order that does not tell the sure ones from the doubtful.
    return sorted(chosen, key=lambda n: _rank("", n))


def answer(store, now, name, choice):
    # The name is from the browser, and becomes part of a path.
    record = read_json(store.label_path(name), {}) if picture_time(name) is not None else {}
    if choice not in ANSWERS or kind_of(record) is None or store.answer_path(name).exists():
        raise Refused
    boxes = record.get("boxes", [])
    # "There is a cat" without a box to agree with means that the box is wrong.
    if choice == "cat" and not boxes:
        choice = "wrong_box"
    write_json(
        store.answer_path(name),
        {"answer": choice, "boxes": boxes, "sure": record["sure"], "answered": now},
    )


def undo(store, now):
    """Takes back this week's last answer, and returns its picture, or None."""
    given = _this_week(_answers(store), now)
    if not given:
        return None
    name = max(given, key=lambda n: given[n]["answered"])
    store.answer_path(name).unlink()
    return name
