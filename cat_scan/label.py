"""Asks every detector about every new picture."""

import logging
import time

from PIL import Image

from .detectors import Box, overlap, thin
from .store import picture_time, write_json

log = logging.getLogger(__name__)
# A cat seen only upside down has to be this much clearer.
UPSIDE_DOWN_EXTRA = 0.2


def agree(found, needed):
    """Whether all found the same: no cat, or cats that cover each other."""
    return all(
        any(overlap(box, other) >= needed for other in others)
        for boxes in found
        for box in boxes
        for others in found
    )


def _look(detector, image, upside_down):
    boxes = [b for b in detector.detect(image) if b.score >= detector.threshold]
    if upside_down:
        # Cats lie on their backs, which detectors have rarely seen.
        turned = detector.detect(image.transpose(Image.Transpose.ROTATE_180))
        needed = min(detector.threshold + UPSIDE_DOWN_EXTRA, 0.95)
        boxes += [
            Box(1 - b.x - b.width, 1 - b.y - b.height, b.width, b.height, b.score)
            for b in turned
            if b.score >= needed
        ]
    return thin(boxes, 0.5)


def _record(name, image, detectors, settings):
    found = [_look(d, image, settings.upside_down) for d in detectors]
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
        "upside_down": settings.upside_down,
        "sure": agree(found, settings.overlap),
        # What the page proposes.
        "boxes": [b._asdict() for b in thin([b for boxes in found for b in boxes], 0.5)],
    }


def label(store, settings, detectors, deadline=None, clock=time.time):
    """Labels what has no label yet, the newest first, and returns how many.

    `detectors` is a list, or loads one: models take seconds and much memory to load.
    """
    waiting = [n for n in store.names() if not store.label_path(n).exists()]
    waiting.sort(key=picture_time, reverse=True)
    if not waiting:
        return 0
    if callable(detectors):
        detectors = detectors()
    done = 0
    for name in waiting:
        if deadline is not None and clock() >= deadline:
            log.info("%d pictures are left for the next run", len(waiting) - done)
            break
        try:
            with Image.open(store.pictures / name) as file:
                image = file.convert("RGB")
        except FileNotFoundError:
            continue  # pruned in the meantime
        except Exception as error:  # a damaged file can fail in many ways
            log.warning("cannot read %s: %s", name, error)
            write_json(store.label_path(name), {"picture": name, "error": str(error)})
            continue
        write_json(store.label_path(name), _record(name, image, detectors, settings))
        done += 1
    return done
