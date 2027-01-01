import time

from cat_scan import review
from cat_scan.status import status
from cat_scan.store import picture_time, read_json

from .support import DAY, NOW, DataTest, name

CAT = (0.1, 0.1, 0.4, 0.4, 0.9)


class ChoiceTest(DataTest):
    def times(self, names):
        return sorted(picture_time(n) / 1000 for n in names)

    def test_the_choice_is_spread_over_time(self):
        self.settings.weekly, self.settings.sure_share = 5, 0
        # A burst of a hundred pictures, and a few scattered over two days.
        for i in range(100):
            self.add(name(60 + i / 10), sure=False)
        scattered = [self.add(name(hours * 3600), sure=False) for hours in (5, 17, 29, 47)]

        chosen = review.waiting(self.store, self.settings, NOW)

        self.assertEqual(len(chosen), 5)
        self.assertLessEqual(set(scattered), set(chosen))

    def test_pictures_seconds_apart_are_not_both_asked(self):
        for i in range(20):
            self.add(name(100 + i), sure=False)
        self.assertEqual(len(review.waiting(self.store, self.settings, NOW)), 1)

    def test_mostly_doubtful_and_some_sure_without_telling_which(self):
        self.settings.weekly, self.settings.sure_share = 8, 0.25
        sure = {self.add(name(i * 100), sure=True) for i in range(1, 30)}
        sure |= {self.add(name(i * 100 + 25), sure=True, boxes=[CAT]) for i in range(1, 30)}
        doubtful = {self.add(name(i * 100 + 50), sure=False) for i in range(1, 30)}
        chosen = review.waiting(self.store, self.settings, NOW)
        self.assertEqual((len(sure & set(chosen)), len(doubtful & set(chosen))), (2, 6))
        # Not one kind after the other.
        self.assertNotIn(
            [n in sure for n in chosen], ([True] * 2 + [False] * 6, [False] * 6 + [True] * 2)
        )

    def test_no_more_than_the_limit_in_a_week(self):
        self.settings.weekly, self.settings.sure_share = 3, 0
        for i in range(1, 20):
            self.add(name(i * 100), sure=False)
        asked = 0
        while pending := review.waiting(self.store, self.settings, NOW):
            review.answer(self.store, self.settings, NOW, pending[0], "no_cat")
            asked += 1
            self.assertLessEqual(asked, 3)
        self.assertEqual(asked, 3)
        self.assertEqual(len(review.waiting(self.store, self.settings, NOW + 7 * DAY)), 3)

    def test_a_list_that_grows_during_the_week_stops_at_the_limit(self):
        self.settings.weekly, self.settings.sure_share = 5, 0
        for i in range(1, 4):
            self.add(name(i * 1000), sure=False)
        self.assertEqual(len(review.waiting(self.store, self.settings, NOW)), 3)
        for i in range(4, 20):
            self.add(name(i * 1000), sure=False)
        self.assertEqual(len(review.waiting(self.store, self.settings, NOW)), 5)

    def test_the_choice_stays_when_newer_pictures_arrive(self):
        self.settings.weekly, self.settings.sure_share = 3, 0
        for i in range(1, 10):
            self.add(name(i * 1000), sure=False)
        first = review.waiting(self.store, self.settings, NOW)
        for i in range(1, 10):
            self.add(name(i * 1000 + 500), sure=False)
        self.assertEqual(review.waiting(self.store, self.settings, NOW), first)

    def test_unlabelled_and_unreadable_pictures_are_not_asked(self):
        self.add(name(100))
        self.add(name(200), sure=False)
        self.store.label_path(name(200)).write_text('{"error": "broken"}')
        self.assertEqual(review.waiting(self.store, self.settings, NOW), [])

    def test_months_of_pictures_are_chosen_from_quickly(self):
        candidates = [(str(i), i * 10) for i in range(100_000)]
        taken = [i * 500 + 3 for i in range(2_000)]
        start = time.monotonic()
        chosen = review.pick(candidates, taken, 40, 5)
        self.assertEqual(len(chosen), 40)
        self.assertLess(time.monotonic() - start, 5)


class SureSampleTest(DataTest):
    """The sure pictures are there to measure how often the detectors are wrong."""

    def setUp(self):
        super().setUp()
        self.settings.weekly, self.settings.sure_share = 8, 0.5

    def chosen(self, now=NOW):
        return set(review.waiting(self.store, self.settings, now))

    def test_sure_cats_and_sure_empty_ones_are_both_asked(self):
        empty = {self.add(name(i * 300, "random"), sure=True) for i in range(1, 100)}
        cats = {self.add(name(i * 7000 + 11), sure=True, boxes=[CAT]) for i in range(1, 6)}
        chosen = self.chosen()
        self.assertEqual((len(chosen & cats), len(chosen & empty)), (2, 2))

    def test_a_visit_counts_once_however_many_pictures_it_has(self):
        self.settings.weekly = 40
        long = {self.add(name(1000 + i), sure=True, boxes=[CAT]) for i in range(300)}
        short = {self.add(name(i * 5000), sure=True, boxes=[CAT]) for i in range(1, 6)}
        chosen = self.chosen()
        self.assertEqual((len(chosen & long), len(chosen & short)), (1, 5))

    def test_the_sample_is_random_not_the_furthest_apart(self):
        self.settings.weekly, self.settings.sure_share = 1, 1
        for i in range(1, 51):
            self.add(name(i * 60), sure=True, boxes=[CAT])
        alone = self.add(name(3 * DAY), sure=True, boxes=[CAT])
        picks = [self.chosen(NOW + week * 7 * DAY) for week in range(30)]
        self.assertLess(sum(alone in pick for pick in picks), 8)
        self.assertGreater(len({frozenset(pick) for pick in picks}), 10)

    def test_doubtful_ones_do_not_push_the_sure_ones_away(self):
        cats = {self.add(name(i * 1000), sure=True, boxes=[CAT]) for i in (1, 2)}
        for i in (1, 2):
            self.add(name(i * 1000 + 1), sure=False, boxes=[CAT])
            self.add(name(i * 1000 - 1), sure=False, boxes=[CAT])
        self.assertLessEqual(cats, self.chosen())


class DamagedFileTest(DataTest):
    def test_damaged_labels_answers_and_lists_are_skipped_with_a_log_line(self):
        good = self.add(name(1000), sure=False)
        for i, text in enumerate(("", "{", "[]", "{}"), 2):
            filename = self.add(name(i * 1000), sure=False)
            self.store.label_path(filename).write_text(text)
            self.store.answer_path(name(i * 1000 + 500)).write_text(text)
        (self.store.root / "week.json").write_text("{")
        with self.assertLogs("cat_scan.store", "WARNING"):
            self.assertEqual(review.waiting(self.store, self.settings, NOW), [good])
            counts = status(self.store, self.settings, NOW)
            self.assertIsNone(review.undo(self.store, self.settings, NOW))
        self.assertEqual(counts["doubtful"], 1)


class AnswerTest(DataTest):
    def test_undo_takes_back_the_last_answer_first(self):
        first, second = (self.add(name(i * 1000), sure=False) for i in (1, 2))
        order = review.waiting(self.store, self.settings, NOW)
        review.answer(self.store, self.settings, NOW, order[0], "no_cat")
        review.answer(self.store, self.settings, NOW + 1, order[1], "unsure")

        self.assertEqual(review.undo(self.store, self.settings, NOW), order[1])
        self.assertEqual(review.waiting(self.store, self.settings, NOW), [order[1]])
        self.assertEqual(review.undo(self.store, self.settings, NOW), order[0])
        self.assertEqual(review.waiting(self.store, self.settings, NOW), order)
        self.assertIsNone(review.undo(self.store, self.settings, NOW))

    def test_refuses_what_was_not_asked(self):
        filename = self.add(name(1000), sure=False)
        self.settings.weekly = 0
        with self.assertRaises(review.Refused):
            review.answer(self.store, self.settings, NOW, filename, "cat")
        with self.assertRaises(review.Refused):
            review.answer(self.store, self.settings, NOW, "../x", "cat")

    def test_one_answer_for_each_picture(self):
        filename = self.add(name(1000), sure=False)
        review.answer(self.store, self.settings, NOW, filename, "no_cat")
        with self.assertRaises(review.Refused):
            review.answer(self.store, self.settings, NOW, filename, "cat")

    def test_a_cat_without_a_box_means_the_box_is_wrong(self):
        filename = self.add(name(1000), sure=True)
        review.answer(self.store, self.settings, NOW, filename, "cat")
        self.assertEqual(read_json(self.store.answer_path(filename))["answer"], "wrong_box")

    def test_counts_how_often_the_sure_ones_were_wrong(self):
        self.settings.sure_share = 0.5
        # The last one is doubtful, and so counts in neither rate.
        cases = [
            (True, [CAT], "cat"),
            (True, [CAT], "no_cat"),
            (True, [CAT], "wrong_box"),
            (True, [], "no_cat"),
            (True, [], "cat"),
            (True, [], "unsure"),
            (False, [CAT], "no_cat"),
        ]
        for i, (sure, boxes, _) in enumerate(cases, 1):
            self.add(name(i * 1000), sure=sure, boxes=boxes)
        review.waiting(self.store, self.settings, NOW)
        for i, (_, _, choice) in enumerate(cases, 1):
            review.answer(self.store, self.settings, NOW, name(i * 1000), choice)

        counts = status(self.store, self.settings, NOW)

        cats = (counts["sure_cat_wrong"], counts["sure_cat_checked"], counts["sure_cat_unsure"])
        empty = (
            counts["sure_empty_wrong"],
            counts["sure_empty_checked"],
            counts["sure_empty_unsure"],
        )
        self.assertEqual((cats, empty, counts["unsure"]), ((2, 3, 0), (1, 2, 1), 1))
        self.assertEqual((counts["answered"], counts["waiting"]), (7, 0))
