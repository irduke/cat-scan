"""What there is, in numbers."""

import collections

from . import review
from .label import due
from .store import read_json


def status(store, settings, now):
    counts = collections.Counter()
    names = store.names()
    counts["pictures"] = len(names)
    for path in map(store.label_path, names):
        if not path.exists():
            continue
        kind = review.kind_of(read_json(path, {}))
        counts["unreadable" if kind is None else "doubtful" if kind == "doubtful" else "sure"] += 1
    waiting, counts["skipped"] = due(store, settings)
    counts["unlabelled"] = len(waiting)
    counts["waiting"] = review.count_waiting(store, settings, now)
    for path in store.answers.glob("*.json"):
        record = read_json(path, {})
        answer = record.get("answer")
        if answer is None:
            continue
        counts["answered"] += 1
        counts["unsure"] += answer == "unsure"
        kind = review.kind_of(record)
        if kind == "doubtful" or kind is None:
            continue
        if answer == "unsure":
            counts[f"{kind}_unsure"] += 1
        else:
            counts[f"{kind}_checked"] += 1
            counts[f"{kind}_wrong"] += answer != ("cat" if kind == "sure_cat" else "no_cat")
    return counts
