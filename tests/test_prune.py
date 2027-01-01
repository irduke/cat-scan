from cat_scan import review
from cat_scan.fetch import fetch
from cat_scan.prune import prune

from .support import DAY, NOW, DataTest, name, picture


class PruneTest(DataTest):
    def test_deletes_old_unanswered_ones_and_their_labels_only(self):
        answered = self.add(name(31 * DAY), sure=False)
        review.answer(self.store, self.settings, NOW, answered, "no_cat")
        old = self.add(name(32 * DAY), sure=False)
        unlabelled = self.add(name(33 * DAY))
        new = self.add(name(29 * DAY), sure=True)

        self.assertEqual(prune(self.store, self.settings, NOW), 2)

        for kept in (answered, new):
            self.assertTrue((self.store.pictures / kept).exists())
            self.assertTrue(self.store.label_path(kept).exists())
        self.assertTrue(self.store.answer_path(answered).exists())
        for gone in (old, unlabelled):
            self.assertFalse((self.store.pictures / gone).exists())
            self.assertFalse(self.store.label_path(gone).exists())

    def test_what_was_pruned_is_not_fetched_again(self):
        old = self.add(name(32 * DAY), sure=False)
        picture(self.tmp / "source" / old)
        prune(self.store, self.settings, NOW)
        fetch(self.store, self.settings, NOW)
        self.assertFalse((self.store.pictures / old).exists())

    def test_deletes_nothing_when_the_clock_seems_wrong(self):
        old = self.add(name(31 * DAY), sure=True)
        # A clock far ahead makes even the newest picture look long past its time, and one far
        # behind puts pictures in the future.
        for now in (NOW + 365 * DAY, NOW - 33 * DAY):
            with self.assertLogs("cat_scan.prune", "WARNING"):
                self.assertEqual(prune(self.store, self.settings, now), 0)
            self.assertTrue((self.store.pictures / old).exists(), now - NOW)
