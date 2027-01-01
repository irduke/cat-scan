"""Generated pictures, fake detectors and a data directory for each test."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from cat_scan.detectors import Box
from cat_scan.settings import Settings
from cat_scan.store import Store, write_json

# Noon on a Wednesday, so that a few days either way stay in known weeks.
NOW = 1_798_632_000.0
DAY = 86_400


def name(seconds_ago, kind="cat"):
    return f"{int((NOW - seconds_ago) * 1000)}-{kind}.jpg"


def picture(path, size=(64, 36)):
    """Bright at the top, so that a fake can tell which way up it is."""
    image = Image.new("RGB", size)
    image.paste((255, 255, 255), (0, 0, size[0], size[1] // 2))
    image.save(path, "JPEG")


class FakeDetector:
    """Says for every picture what it was told to, the right way up."""

    threshold = 0.5

    def __init__(self, boxes=(), model="fake"):
        self.name = model
        self.boxes = [Box(*box) for box in boxes]

    def detect(self, image):
        upright = image.getpixel((0, 0))[0] > 128
        return list(self.boxes) if upright else []


class DataTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.settings = Settings(data=self.tmp / "data", source=str(self.tmp / "source"))
        (self.tmp / "source").mkdir()
        self.store = Store(self.settings.data)

    def share(self, value):
        """Sets the share of a week's list that the detectors were sure of."""
        patch = mock.patch("cat_scan.review.SURE_SHARE", value)
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, filename, sure=None, boxes=()):
        """A fetched picture, labelled if `sure` is given."""
        picture(self.store.pictures / filename)
        if sure is not None:
            write_json(
                self.store.label_path(filename),
                {"picture": filename, "sure": sure, "boxes": [Box(*b)._asdict() for b in boxes]},
            )
        return filename
