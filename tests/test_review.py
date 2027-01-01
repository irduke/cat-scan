from cat_scan import review
from cat_scan.status import status
from cat_scan.store import read_json

from .support import DAY, NOW, DataTest, name

CAT = (0.1, 0.1, 0.4, 0.4, 0.9)


class ReviewTest(DataTest):
    def waiting(self, now=NOW):
        return review.waiting(self.store, self.settings, now)

    def answer(self, filename, choice, now=NOW):
        review.answer(self.store, now, filename, choice)


class ChoiceTest(ReviewTest):
    def test_pictures_seconds_apart_are_not_both_asked(self):
        for i in range(20):
            self.add(name(100 + i), sure=False)
        self.assertEqual(len(self.waiting()), 1)

    def test_mostly_doubtful_and_some_sure_without_telling_which(self):
        self.settings.weekly = 8
        self.share(0.25)
        sure = {self.add(name(i * 100), sure=True) for i in range(1, 30)}
        sure |= {self.add(name(i * 100 + 25), sure=True, boxes=[CAT]) for i in range(1, 30)}
        doubtful = {self.add(name(i * 100 + 50), sure=False) for i in range(1, 30)}
        chosen = self.waiting()
        self.assertEqual((len(sure & set(chosen)), len(doubtful & set(chosen))), (2, 6))
        # Not one kind after the other.
        self.assertNotIn(
            [n in sure for n in chosen], ([True] * 2 + [False] * 6, [False] * 6 + [True] * 2)
        )

    def test_no_more_than_the_limit_in_a_week(self):
        self.settings.weekly = 3
        self.share(0)
        for i in range(1, 20):
            self.add(name(i * 100), sure=False)
        asked = 0
        while pending := self.waiting():
            self.answer(pending[0], "no_cat")
            # What was still waiting stays so.
            self.assertEqual(self.waiting(), pending[1:])
            asked += 1
        self.assertEqual(asked, 3)
        self.assertEqual(len(self.waiting(NOW + 7 * DAY)), 3)


class SureSampleTest(ReviewTest):
    """The sure pictures are there to measure how often the detectors are wrong."""

    def setUp(self):
        super().setUp()
        self.settings.weekly = 8
        self.share(0.5)

    def test_sure_cats_and_sure_empty_ones_are_both_asked(self):
        empty = {self.add(name(i * 300, "random"), sure=True) for i in range(1, 100)}
        cats = {self.add(name(i * 7000 + 11), sure=True, boxes=[CAT]) for i in range(1, 6)}
        chosen = set(self.waiting())
        self.assertEqual((len(chosen & cats), len(chosen & empty)), (2, 2))

    def test_a_visit_counts_once_however_many_pictures_it_has(self):
        self.settings.weekly = 40
        long = {self.add(name(1000 + i), sure=True, boxes=[CAT]) for i in range(300)}
        short = {self.add(name(i * 5000), sure=True, boxes=[CAT]) for i in range(1, 6)}
        chosen = set(self.waiting())
        self.assertEqual((len(chosen & long), len(chosen & short)), (1, 5))

    def test_weeks_of_answers_show_how_often_the_sure_cats_were_wrong(self):
        self.settings.weekly = 10
        self.share(1)
        # One in five is no cat.
        wrong = {name(i * 1000) for i in range(1, 201) if i % 5 == 0}
        for i in range(1, 201):
            self.add(name(i * 1000), sure=True, boxes=[CAT])

        for week in range(10):
            now = NOW + week * 7 * DAY
            for filename in self.waiting(now):
                self.answer(filename, "no_cat" if filename in wrong else "cat", now)

        counts = status(self.store, self.settings, NOW)
        self.assertEqual(counts["sure_cat_checked"], 50)
        self.assertTrue(4 <= counts["sure_cat_wrong"] <= 16, counts["sure_cat_wrong"])


class AnswerTest(ReviewTest):
    def test_undo_takes_back_the_last_answer_first(self):
        for i in (1, 2):
            self.add(name(i * 1000), sure=False)
        order = self.waiting()
        self.answer(order[0], "no_cat")
        self.answer(order[1], "unsure", NOW + 1)

        self.assertEqual(review.undo(self.store, NOW), order[1])
        self.assertEqual(self.waiting(), [order[1]])
        self.assertEqual(review.undo(self.store, NOW), order[0])
        self.assertEqual(self.waiting(), order)
        self.assertIsNone(review.undo(self.store, NOW))

    def test_refuses_what_cannot_be_answered(self):
        answered = self.add(name(1000), sure=False)
        self.answer(answered, "no_cat")
        unlabelled, labelled = self.add(name(2000)), self.add(name(3000), sure=False)
        for filename, choice in (
            (answered, "cat"),
            (unlabelled, "cat"),
            (name(4000), "cat"),
            ("../x", "cat"),
            (labelled, "dog"),
        ):
            with self.assertRaises(review.Refused, msg=(filename, choice)):
                self.answer(filename, choice)

    def test_a_cat_without_a_box_means_the_box_is_wrong(self):
        filename = self.add(name(1000), sure=True)
        self.answer(filename, "cat")
        self.assertEqual(read_json(self.store.answer_path(filename))["answer"], "wrong_box")

    def test_counts_how_often_the_sure_ones_were_wrong(self):
        self.share(0.5)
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
        for i, (sure, boxes, choice) in enumerate(cases, 1):
            self.answer(self.add(name(i * 1000), sure=sure, boxes=boxes), choice)

        counts = status(self.store, self.settings, NOW)

        cats = (counts["sure_cat_wrong"], counts["sure_cat_checked"], counts["sure_cat_unsure"])
        empty = (
            counts["sure_empty_wrong"],
            counts["sure_empty_checked"],
            counts["sure_empty_unsure"],
        )
        self.assertEqual((cats, empty, counts["unsure"]), ((2, 3, 0), (1, 2, 1), 1))
        self.assertEqual((counts["answered"], counts["waiting"]), (7, 0))

    def test_damaged_labels_and_answers_are_skipped_with_a_log_line(self):
        good = self.add(name(1000), sure=False)
        self.add(name(2000))
        for i, text in enumerate(("", "{", "{}"), 3):
            self.store.label_path(self.add(name(i * 1000))).write_text(text)
            self.store.answer_path(name(i * 1000 + 500)).write_text(text)
        with self.assertLogs("cat_scan.store", "WARNING"):
            self.assertEqual(self.waiting(), [good])
            self.assertEqual(status(self.store, self.settings, NOW)["doubtful"], 1)
            self.assertIsNone(review.undo(self.store, NOW))
