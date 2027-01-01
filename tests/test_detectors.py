"""The way from a picture to boxes, with made-up model outputs, and a real small model if given."""

import hashlib
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from cat_scan import detectors, models

from .support import DataTest

NANO = os.environ.get("CAT_SCAN_TEST_MODEL")
# Red, green and blue differ, so that a swap shows.
PICTURE = Image.new("RGB", (64, 32), (200, 100, 50))


class FakeSession:
    """A model that answers what it was told to, and remembers what it was given."""

    def __init__(self, shape, outputs):
        self.shape, self.outputs = shape, outputs

    def get_inputs(self):
        return [SimpleNamespace(name="in", shape=self.shape)]

    def run(self, names, feed):
        self.given = feed["in"]
        return list(self.outputs.values()) if names is None else [self.outputs[n] for n in names]


def detect(kind, session):
    with mock.patch("cat_scan.detectors._session", return_value=session):
        return kind("fake", "model.onnx", 0.3).detect(PICTURE)


class DecoderTest(unittest.TestCase):
    def assert_box(self, boxes, x, y, width, height, score):
        [box] = boxes
        np.testing.assert_allclose(box, (x, y, width, height, score), rtol=1e-5)

    def test_yolox(self):
        # A row for each cell of the grids of 64 by 96 with strides 8, 16 and 32.
        output = np.zeros((1, 96 + 24 + 6, 85), np.float32)
        # The second grid, column 2 of 6, row 1: 24 wide and 16 high, in pixels of the input.
        row = output[0, 96 + 6 + 2]
        row[:5] = (0.5, 0.25, np.log(1.5), 0, 0.8)
        row[5 + 15] = 0.5
        # A dog.
        output[0, 0, 4] = output[0, 0, 5 + 16] = 1
        session = FakeSession([1, 3, 64, 96], {"output": output})

        boxes = detect(detectors.Yolox, session)

        given = session.given[0]
        self.assertEqual(given.shape, (3, 64, 96))
        # Blue, green, red, from 0 to 255, scaled by 1.5 and padded below.
        np.testing.assert_array_equal(given[:, 47, 95], (50, 100, 200))
        np.testing.assert_array_equal(given[:, 48, 0], (114, 114, 114))
        # Centre (40, 20) of the input, which shows the picture 96 wide and 48 high.
        self.assert_box(boxes, 28 / 96, 12 / 48, 24 / 96, 16 / 48, 0.4)

    def test_rt_detr(self):
        logits = np.full((1, 2, 80), -20, np.float32)
        logits[0, 0, 15] = 2
        logits[0, 1, 16] = 9
        found = np.array([[[0.5, 0.4, 0.2, 0.3], [0.2, 0.2, 0.1, 0.1]]], np.float32)
        # In another order than asked for, as a model may have them.
        session = FakeSession([1, 3, 640, 640], {"pred_boxes": found, "logits": logits})

        boxes = detect(detectors.RtDetr, session)

        given = session.given[0]
        self.assertEqual(given.shape, (3, 640, 640))
        # Red, green, blue, from 0 to 1, stretched over all of the input.
        for corner in (given[:, 0, 0], given[:, 639, 639]):
            np.testing.assert_allclose(corner, np.array((200, 100, 50)) / 255, rtol=1e-5)
        self.assert_box(boxes, 0.4, 0.25, 0.2, 0.3, 1 / (1 + np.exp(-2)))


class ModelFileTest(DataTest):
    def test_a_file_that_is_not_the_pinned_one_is_not_kept(self):
        served = self.tmp / "served"
        served.write_bytes(b"something else")
        entry = {
            "file": "m.onnx",
            "url": served.as_uri(),
            "sha256": hashlib.sha256(b"m").hexdigest(),
        }
        with self.assertRaises(RuntimeError):
            models.download(entry, self.tmp / "models")
        self.assertEqual(list((self.tmp / "models").iterdir()), [])
        entry["sha256"] = hashlib.sha256(b"something else").hexdigest()
        models.download(entry, self.tmp / "models")
        self.assertEqual((self.tmp / "models" / "m.onnx").read_bytes(), b"something else")


@unittest.skipUnless(NANO, "set CAT_SCAN_TEST_MODEL to yolox_nano.onnx")
class RealModelTest(unittest.TestCase):
    def test_a_picture_goes_through_a_real_model(self):
        detector = detectors.Yolox("yolox-nano", Path(NANO), 0.3)
        for box in detector.detect(PICTURE):
            self.assertTrue(0 <= box.x and box.x + box.width <= 1.0001)
            self.assertTrue(0 <= box.y and box.y + box.height <= 1.0001)
