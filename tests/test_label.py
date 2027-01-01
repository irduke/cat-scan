from PIL import Image

from cat_scan.detectors import Box
from cat_scan.label import agree, label
from cat_scan.status import status
from cat_scan.store import read_json

from .support import NOW, DataTest, FakeDetector, name, picture

CAT = (0.1, 0.1, 0.4, 0.4, 0.9)
NEAR = (0.12, 0.1, 0.4, 0.4, 0.7)
ELSEWHERE = (0.6, 0.6, 0.3, 0.3, 0.8)


class AgreeTest(DataTest):
    def test_agreement(self):
        def sure(*found):
            return agree([[Box(*b) for b in boxes] for boxes in found])

        self.assertTrue(sure([], []))
        self.assertTrue(sure([CAT], [NEAR]))
        self.assertTrue(sure([CAT, ELSEWHERE], [ELSEWHERE, NEAR]))
        self.assertFalse(sure([CAT], []))
        self.assertFalse(sure([CAT], [ELSEWHERE]))
        # Two cats for one and one for the other is not agreement.
        self.assertFalse(sure([CAT, ELSEWHERE], [NEAR]))
        self.assertFalse(sure([NEAR], [CAT, ELSEWHERE]))
        # Also not when one box around both covers each of the two well enough.
        left, right, both = (
            (0.1, 0.1, 0.3, 0.3, 1),
            (0.3, 0.1, 0.3, 0.3, 1),
            (0.1, 0.1, 0.5, 0.3, 1),
        )
        self.assertFalse(sure([left, right], [both]))
        self.assertFalse(sure([left, right, ELSEWHERE], [both, ELSEWHERE]))


class LabelTest(DataTest):
    def record(self, filename):
        return read_json(self.store.label_path(filename))

    def test_writes_boxes_scores_and_model_names(self):
        filename = self.add(name(10))
        label(self.store, self.settings, [FakeDetector([CAT], "one"), FakeDetector([], "two")])
        record = self.record(filename)
        self.assertFalse(record["sure"])
        self.assertEqual([d["name"] for d in record["detectors"]], ["one", "two"])
        self.assertEqual(record["detectors"][0]["boxes"][0]["score"], 0.9)
        self.assertEqual(len(record["boxes"]), 1)

    def test_goes_on_where_it_stopped(self):
        names = [self.add(name(i * 10)) for i in range(1, 4)]
        with self.assertRaises(KeyboardInterrupt):
            label(self.store, self.settings, [FakeDetector(fail_after=4)])
        done = [n for n in names if self.store.label_path(n).exists()]
        self.assertTrue(0 < len(done) < 3)

        again = FakeDetector()
        self.assertEqual(label(self.store, self.settings, [again]), 3 - len(done))
        self.assertEqual(again.seen, 2 * (3 - len(done)))

    def test_loads_no_model_when_there_is_nothing_to_do(self):
        def load():
            raise AssertionError("loaded")

        self.assertEqual(label(self.store, self.settings, load), 0)

    def test_what_is_no_usable_jpeg_is_noted_and_the_others_go_on(self):
        broken, png, huge = name(10), name(20), name(30)
        (self.store.pictures / broken).write_bytes(b"not a picture")
        Image.new("RGB", (64, 36)).save(self.store.pictures / png, "PNG")
        Image.new("L", (7000, 7000)).save(self.store.pictures / huge, "JPEG")
        good = self.add(name(40))
        label(self.store, self.settings, [FakeDetector()])
        for bad in (broken, png, huge):
            self.assertIn("error", self.record(bad), bad)
        self.assertTrue(self.record(good)["sure"])

    def test_a_detector_that_fails_on_one_picture_goes_on_with_the_others(self):
        class Narrow(FakeDetector):
            def detect(self, image):
                if image.height == 1:
                    raise ValueError("too narrow")
                return super().detect(image)

        odd, good = name(10), self.add(name(20))
        picture(self.store.pictures / odd, size=(5000, 1))
        self.assertEqual(label(self.store, self.settings, [Narrow()]), 1)
        self.assertIn("error", self.record(odd))
        self.assertIn("sure", self.record(good))

    def test_a_detector_that_always_fails_notes_nothing(self):
        class Broken(FakeDetector):
            def detect(self, image):
                raise RuntimeError("out of memory")

        names = [self.add(name(10)), self.add(name(20))]
        with self.assertRaises(RuntimeError):
            label(self.store, self.settings, [Broken()])
        self.assertEqual([n for n in names if self.store.label_path(n).exists()], [])

    def test_a_picture_that_cannot_be_read_now_is_tried_again(self):
        locked, good = self.add(name(10)), self.add(name(20))
        (self.store.pictures / locked).chmod(0)
        self.assertEqual(label(self.store, self.settings, [FakeDetector()]), 1)
        self.assertFalse(self.store.label_path(locked).exists())
        self.assertTrue(self.store.label_path(good).exists())

    def test_leaves_out_pictures_seconds_apart_but_no_random_ones(self):
        cats = [self.add(name(100 + i)) for i in range(6)]
        random = self.add(name(102.5, "random"))

        def labelled():
            return sorted(n for n in [*cats, random] if self.store.label_path(n).exists())

        self.settings.label_gap_seconds = 2
        label(self.store, self.settings, [FakeDetector()])
        first = labelled()
        self.assertIn(random, first)
        self.assertLess(len(first), 5)
        self.assertEqual(label(self.store, self.settings, [FakeDetector()]), 0)
        counts = status(self.store, self.settings, NOW)
        self.assertEqual((counts["unlabelled"], counts["skipped"]), (0, 7 - len(first)))

        self.settings.label_gap_seconds = 0
        label(self.store, self.settings, [FakeDetector()])
        self.assertEqual(labelled(), sorted([*cats, random]))

    def test_cats_on_their_back_are_found_and_placed_rightly(self):
        class TopHalf:
            """Sees a cat only where it is bright at the bottom, and puts it there."""

            name, threshold = "bottom", 0.5

            def detect(self, image):
                bright = image.getpixel((0, image.height - 1))[0] > 128
                return [Box(0.0, 0.75, 0.25, 0.25, 0.9)] if bright else []

        # The test pictures are bright at the top.
        filename = self.add(name(10))
        label(self.store, self.settings, [TopHalf()])
        box = self.record(filename)["boxes"][0]
        self.assertEqual((box["x"], box["y"]), (0.75, 0.0))

    def test_upside_down_needs_a_higher_score(self):
        class Always(FakeDetector):
            def detect(self, image):
                return list(self.boxes)

        filename = self.add(name(10))
        label(self.store, self.settings, [Always([(0.1, 0.1, 0.2, 0.2, 0.6)])])
        self.assertEqual(len(self.record(filename)["boxes"]), 1)

    def test_stops_when_its_time_is_up_and_takes_the_newest_first(self):
        old, new = self.add(name(100)), self.add(name(10))
        clock = iter([NOW, NOW + 100]).__next__
        label(self.store, self.settings, [FakeDetector()], deadline=NOW + 50, clock=clock)
        self.assertTrue(self.store.label_path(new).exists())
        self.assertFalse(self.store.label_path(old).exists())
