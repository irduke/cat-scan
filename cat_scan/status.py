"""What there is, in numbers."""

from . import review
from .store import read_json


def status(store, settings, now):
    counts = dict.fromkeys(
        (
            "pictures",
            "unlabelled",
            "unreadable",
            "sure",
            "doubtful",
            "waiting",
            "answered",
            "sure_checked",
            "sure_wrong",
        ),
        0,
    )
    labelled = dict(review.labels(store))
    counts["pictures"] = len(store.names())
    counts["unlabelled"] = counts["pictures"] - len(labelled)
    for record in labelled.values():
        if "sure" in record:
            counts["sure" if record["sure"] else "doubtful"] += 1
        else:
            counts["unreadable"] += 1
    counts["waiting"] = review.count_waiting(store, settings, now)
    for path in store.answers.glob("*.json"):
        answer = read_json(path)
        counts["answered"] += 1
        record = read_json(store.labels / path.name) or {}
        if record.get("sure") and answer["answer"] != "unsure":
            counts["sure_checked"] += 1
            agreed = "cat" if record["boxes"] else "no_cat"
            counts["sure_wrong"] += answer["answer"] != agreed
    return counts
