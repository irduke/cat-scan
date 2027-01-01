"""The way from a picture to boxes, with a real small model if one is given."""

import hashlib
import os
import unittest
from pathlib import Path

from PIL import Image

from cat_scan import detectors, models

from .support import DataTest

NANO = os.environ.get("CAT_SCAN_TEST_MODEL")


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
        detector = detectors.Yolox("yolox-nano", Path(NANO), 0.3, "cpu")
        boxes = detector.detect(Image.new("RGB", (416, 234), (90, 120, 150)))
        for box in boxes:
            self.assertTrue(0 <= box.x <= 1 and 0 <= box.y <= 1)
            self.assertTrue(0 <= box.x + box.width <= 1.0001)
            self.assertTrue(0 <= box.y + box.height <= 1.0001)
