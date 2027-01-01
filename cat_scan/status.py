"""What there is, in numbers."""

import collections

from . import review
from .label import due
from .store import read_json


def status(store, settings, now):
    counts = collections.Counter()
    names = store.names()
    labelled = [path for path in map(store.label_path, names) if path.exists()]
    for path in labelled:
        kind = review.kind_of(read_json(path, {}))
        counts["unreadable" if kind is None else "doubtful" if kind == "doubtful" else "sure"] += 1
    counts["pictures"] = len(names)
    counts["unlabelled"] = len(due(store, settings))
    counts["skipped"] = len(names) - len(labelled) - counts["unlabelled"]
    counts["waiting"] = len(review.waiting(store, settings, now))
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
