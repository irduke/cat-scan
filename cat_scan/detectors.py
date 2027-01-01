"""Finding cats with pre-trained models.

A detector has a `name`, a `threshold` from which a score means a cat, and `detect(image)`, which
takes an RGB picture and returns boxes, also unlikely ones. Boxes are in shares of the picture's
width and height, from its top left corner. To add a model, write such a class and list its file in
models.json.
"""

from typing import NamedTuple

import numpy as np
from PIL import Image

from . import models

# "cat" in the 80 classes of COCO.
CAT = 15
# Below this a box is not worth keeping.
FLOOR = 0.05


class Box(NamedTuple):
    x: float
    y: float
    width: float
    height: float
    score: float


def overlap(a, b):
    """The area that both boxes cover, as a share of the area that either covers."""
    wide = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    high = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    both = max(wide, 0) * max(high, 0)
    either = a.width * a.height + b.width * b.height - both
    return both / either if either > 0 else 0.0


def thin(boxes, most):
    """Keeps the best of the boxes that cover each other by more than `most`."""
    kept = []
    for box in sorted(boxes, key=lambda b: -b.score):
        if all(overlap(box, other) <= most for other in kept):
            kept.append(box)
    return kept


def _box(left, top, right, bottom, score):
    left, top, right, bottom = (float(np.clip(v, 0, 1)) for v in (left, top, right, bottom))
    return Box(left, top, right - left, bottom - top, float(score))


def _session(path, device):
    # Imported here, so that stages without models need not load it.
    import onnxruntime

    available = onnxruntime.get_available_providers()
    graphics = [
        p
        for p in ("CUDAExecutionProvider", "ROCMExecutionProvider", "MIGraphXExecutionProvider")
        if p in available and device != "cpu"
    ]
    if device == "gpu" and not graphics:
        raise RuntimeError("this onnxruntime cannot use a graphics card")
    options = onnxruntime.SessionOptions()
    providers = [(p, {"arena_extend_strategy": "kSameAsRequested"}) for p in graphics]
    session = onnxruntime.InferenceSession(
        str(path), options, providers=[*providers, "CPUExecutionProvider"]
    )
    # onnxruntime falls back to the processor by itself.
    if device == "gpu" and session.get_providers()[0] == "CPUExecutionProvider":
        raise RuntimeError("the graphics card cannot be used")
    return session


class Detector:
    def __init__(self, name, path, threshold, device):
        self.name = name
        self.path = path
        self.threshold = threshold
        self.session = _session(path, device)
        self.input = self.session.get_inputs()[0]


class Yolox(Detector):
    """Megvii's YOLOX, as published: blue, green, red from 0 to 255, padded right or below."""

    def detect(self, image):
        height, width = self.input.shape[2:]
        scale = min(width / image.width, height / image.height)
        size = (round(image.width * scale), round(image.height * scale))
        padded = np.full((height, width, 3), 114, np.float32)
        padded[: size[1], : size[0]] = np.asarray(image.resize(size, Image.BILINEAR))[:, :, ::-1]
        output = self.session.run(None, {self.input.name: padded.transpose(2, 0, 1)[None]})[0][0]

        # One row for each cell of three grids, whose place is still to be added.
        cells, strides = [], []
        for stride in (8, 16, 32):
            ys, xs = np.mgrid[: height // stride, : width // stride]
            cells.append(np.stack((xs, ys), 2).reshape(-1, 2))
            strides.append(np.full((cells[-1].shape[0], 1), stride))
        cells, strides = np.concatenate(cells), np.concatenate(strides)

        scores = output[:, 4] * output[:, 5 + CAT]
        boxes = []
        for i in np.flatnonzero(scores > FLOOR):
            centre = (output[i, :2] + cells[i]) * strides[i]
            half = np.exp(output[i, 2:4]) * strides[i] / 2
            whole = np.array([image.width, image.height]) * scale
            left, top = (centre - half) / whole
            right, bottom = (centre + half) / whole
            boxes.append(_box(left, top, right, bottom, scores[i]))
        return thin(boxes, 0.45)


class RtDetr(Detector):
    """RT-DETR: red, green, blue from 0 to 1, stretched to 640 by 640."""

    def detect(self, image):
        pixels = np.asarray(image.resize((640, 640), Image.BILINEAR), np.float32) / 255
        logits, found = self.session.run(
            ["logits", "pred_boxes"], {self.input.name: pixels.transpose(2, 0, 1)[None]}
        )
        scores = 1 / (1 + np.exp(-logits[0, :, CAT]))
        boxes = []
        for i in np.flatnonzero(scores > FLOOR):
            x, y, width, height = found[0, i]
            boxes.append(
                _box(x - width / 2, y - height / 2, x + width / 2, y + height / 2, scores[i])
            )
        return thin(boxes, 0.7)


KINDS = {"yolox": Yolox, "rtdetr": RtDetr}


def load(settings):
    loaded = []
    for name in settings.detectors:
        entry = models.MODELS[name]
        path = settings.models_directory / entry["file"]
        if not path.is_file():
            raise RuntimeError(f"{path} is not there; `cat-scan models` fetches it")
        threshold = settings.min_score.get(name, entry["threshold"])
        loaded.append(KINDS[entry["kind"]](name, path, threshold, settings.device))
    return loaded
