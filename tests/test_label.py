from PIL import Image

from cat_scan.detectors import Box
from cat_scan.label import agree, label
from cat_scan.store import read_json

from .support import NOW, DataTest, FakeDetector, name

CAT = (0.1, 0.1, 0.4, 0.4, 0.9)
NEAR = (0.12, 0.1, 0.4, 0.4, 0.7)
ELSEWHERE = (0.6, 0.6, 0.3, 0.3, 0.8)


class AgreeTest(DataTest):
    def test_agreement(self):
        def sure(*found):
            return agree([[Box(*b) for b in boxes] for boxes in found], 0.5)

        self.assertTrue(sure([], []))
        self.assertTrue(sure([CAT], [NEAR]))
        self.assertFalse(sure([CAT], []))
        self.assertFalse(sure([CAT], [ELSEWHERE]))
        # Two cats for one and one for the other is not agreement.
        self.assertFalse(sure([CAT, ELSEWHERE], [NEAR]))
        self.assertFalse(sure([NEAR], [CAT, ELSEWHERE]))


class LabelTest(DataTest):
    def record(self, filename):
        return read_json(self.store.label_path(filename))

    def test_writes_boxes_scores_and_model_names(self):
        filename = self.add(name(10))
        # The fake finds its boxes again in the turned picture, which would be a second cat.
        self.settings.upside_down = False
        label(self.store, self.settings, [FakeDetector([CAT], "one"), FakeDetector([], "two")])
        record = self.record(filename)
        self.assertFalse(record["sure"])
        self.assertEqual([d["name"] for d in record["detectors"]], ["one", "two"])
        self.assertEqual(record["detectors"][0]["boxes"][0]["score"], 0.9)
        self.assertEqual(len(record["boxes"]), 1)

    def test_goes_on_where_it_stopped(self):
        names = [self.add(name(i)) for i in range(1, 4)]
        with self.assertRaises(KeyboardInterrupt):
            label(self.store, self.settings, [FakeDetector(fail_after=4)])
        done = [n for n in names if self.store.label_path(n).exists()]
        self.assertTrue(0 < len(done) < 3)

        again = FakeDetector()
        self.settings.upside_down = False
        self.assertEqual(label(self.store, self.settings, [again]), 3 - len(done))
        self.assertEqual(again.seen, 3 - len(done))

    def test_loads_no_model_when_there_is_nothing_to_do(self):
        def load():
            raise AssertionError("loaded")

        self.assertEqual(label(self.store, self.settings, load), 0)

    def test_a_broken_picture_does_not_stop_the_others(self):
        broken = name(5)
        (self.store.pictures / broken).write_bytes(b"not a picture")
        good = self.add(name(10))
        label(self.store, self.settings, [FakeDetector()])
        self.assertIn("error", self.record(broken))
        self.assertTrue(self.record(good)["sure"])

    def test_cats_on_their_back_are_found_and_placed_rightly(self):
        class TopHalf:
            """Sees a cat only where it is bright at the bottom, and puts it there."""

            name, threshold = "bottom", 0.5

            def detect(self, image):
                bright = image.getpixel((0, image.height - 1))[0] > 128
                return [Box(0.0, 0.75, 0.25, 0.25, 0.9)] if bright else []

        filename = name(10)
        image = Image.new("RGB", (64, 36))
        image.paste((255, 255, 255), (0, 0, 64, 18))
        image.save(self.store.pictures / filename, "JPEG")

        label(self.store, self.settings, [TopHalf()])

        box = self.record(filename)["boxes"][0]
        self.assertEqual((box["x"], box["y"]), (0.75, 0.0))

    def test_upside_down_needs_a_higher_score(self):
        filename = self.add(name(10))
        self.settings.upside_down = True
        label(self.store, self.settings, [FakeDetector([(0.1, 0.1, 0.2, 0.2, 0.6)])])
        self.assertEqual(len(self.record(filename)["boxes"]), 1)

    def test_stops_when_its_time_is_up_and_takes_the_newest_first(self):
        old, new = self.add(name(100)), self.add(name(10))
        clock = iter([NOW, NOW + 100]).__next__
        label(self.store, self.settings, [FakeDetector()], deadline=NOW + 50, clock=clock)
        self.assertTrue(self.store.label_path(new).exists())
        self.assertFalse(self.store.label_path(old).exists())
