"""Asks every detector about every new picture."""

import bisect
import io
import logging
import time

from PIL import Image

from .detectors import Box, overlap, thin
from .store import picture_time, write_json

log = logging.getLogger(__name__)
# Boxes that cover this much of each other are the same cat.
SAME_CAT = 0.5
# A cat seen only upside down has to be this much clearer.
UPSIDE_DOWN_EXTRA = 0.2
# A small file can name a huge size, which would take gigabytes to decode.
MOST_PIXELS = 40_000_000


def _pair_off(boxes, others):
    """Whether each box has one of the others for itself, and none is left over."""
    left = list(others)
    for box in boxes:
        best = max(left, key=lambda other: overlap(box, other), default=None)
        if best is None or overlap(box, best) < SAME_CAT:
            return False
        left.remove(best)
    return not left


def agree(found):
    """Whether all found the same cats, or all none."""
    return all(_pair_off(found[0], others) for others in found[1:])


def _look(detector, image):
    boxes = [b for b in detector.detect(image) if b.score >= detector.threshold]
    # Cats lie on their backs, which detectors have rarely seen.
    turned = detector.detect(image.transpose(Image.Transpose.ROTATE_180))
    needed = min(detector.threshold + UPSIDE_DOWN_EXTRA, 0.95)
    boxes += [
        Box(1 - b.x - b.width, 1 - b.y - b.height, b.width, b.height, b.score)
        for b in turned
        if b.score >= needed
    ]
    return thin(boxes, SAME_CAT)


def _decode(data):
    with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
        if image.width * image.height > MOST_PIXELS:
            raise ValueError(f"{image.width}x{image.height} is too large")
        return image.convert("RGB")


def _record(name, image, detectors):
    found = [_look(d, image) for d in detectors]
    return {
        "picture": name,
        "detectors": [
            {
                "name": detector.name,
                "threshold": detector.threshold,
                "boxes": [box._asdict() for box in boxes],
            }
            for detector, boxes in zip(detectors, found, strict=True)
        ],
        "sure": agree(found),
        # What the page proposes.
        "boxes": [b._asdict() for b in thin([b for boxes in found for b in boxes], SAME_CAT)],
    }


def due(store, settings):
    """The pictures to label now, the newest first, and how many are left out.

    Of pictures that follow one another within `label_gap_seconds` only one is labelled. Random
    pictures always are.
    """
    gap = settings.label_gap_seconds * 1000
    names = store.names()
    todo = {n for n in names if not store.label_path(n).exists()}
    taken = sorted(picture_time(n) for n in names if n not in todo)
    chosen = []
    # The random ones first, so that they are counted when the others are chosen.
    for name in sorted(todo, key=lambda n: (n.endswith("-random.jpg"), picture_time(n)))[::-1]:
        at = picture_time(name)
        here = bisect.bisect_left(taken, at)
        near = taken[max(here - 1, 0) : here + 1]
        if name.endswith("-random.jpg") or all(abs(at - t) >= gap for t in near):
            bisect.insort(taken, at)
            chosen.append(name)
    return sorted(chosen, key=picture_time, reverse=True), len(todo) - len(chosen)


def label(store, settings, detectors, deadline=None, clock=time.time):
    """Labels the pictures that are due, and returns how many.

    `detectors` is a list, or loads one: models take seconds and much memory to load.
    """
    waiting, _ = due(store, settings)
    if not waiting:
        return 0
    if callable(detectors):
        detectors = detectors()
    done, failed = 0, {}
    for name in waiting:
        if deadline is not None and clock() >= deadline:
            log.info("%d pictures are left for the next run", len(waiting) - done)
            break
        data = None
        try:
            data = (store.pictures / name).read_bytes()
            record = _record(name, _decode(data), detectors)
        except FileNotFoundError:
            continue  # pruned in the meantime
        except Exception as error:  # a damaged or odd picture can fail in many ways
            log.warning("cannot label %s: %s", name, error)
            # Not noted if the file could not be read: that may pass.
            failed[name] = None if data is None else str(error)
            continue
        write_json(store.label_path(name), record)
        done += 1
    # If nothing worked, the detectors are more likely at fault than the pictures.
    if failed and not done:
        raise RuntimeError("no picture could be labelled")
    for name, error in failed.items():
        if error is not None:
            write_json(store.label_path(name), {"picture": name, "error": error})
    return done
