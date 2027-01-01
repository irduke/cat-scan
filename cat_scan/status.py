"""What there is, in numbers."""

import collections

from . import review
from .store import read_json


def status(store, settings, now):
    counts = collections.Counter()
    for _, record in review.labels(store):
        kind = review.kind_of(record)
        counts["unreadable" if kind is None else "doubtful" if kind == "doubtful" else "sure"] += 1
    counts["pictures"] = len(store.names())
    counts["unlabelled"] = counts["pictures"] - sum(
        counts[key] for key in ("sure", "doubtful", "unreadable")
    )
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
