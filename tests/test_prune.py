from cat_scan import review
from cat_scan.fetch import fetch
from cat_scan.prune import prune

from .support import DAY, NOW, DataTest, name, picture


class PruneTest(DataTest):
    def test_deletes_old_unanswered_ones_and_their_labels_only(self):
        answered = self.add(name(31 * DAY), sure=False)
        review.answer(self.store, NOW, answered, "no_cat")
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

    def test_deletes_the_oldest_unanswered_ones_beyond_the_size_limit(self):
        answered = self.add(name(4 * DAY), sure=False)
        review.answer(self.store, NOW, answered, "no_cat")
        oldest = self.add(name(3 * DAY), sure=False)
        newer = [self.add(name(2 * DAY), sure=True), self.add(name(DAY))]
        size = (self.store.pictures / oldest).stat().st_size

        self.settings.keep_gigabytes = 4 * size / 1e9
        self.assertEqual(prune(self.store, self.settings, NOW), 0)
        self.settings.keep_gigabytes = 3 * size / 1e9
        self.assertEqual(prune(self.store, self.settings, NOW), 1)

        self.assertEqual(sorted(self.store.names()), sorted([answered, *newer]))
        self.assertFalse(self.store.label_path(oldest).exists())

    def test_what_was_pruned_is_not_fetched_again(self):
        old = self.add(name(32 * DAY), sure=False)
        picture(self.tmp / "source" / old)
        prune(self.store, self.settings, NOW)
        fetch(self.store, self.settings, NOW)
        self.assertFalse((self.store.pictures / old).exists())
