import os

from cat_scan.fetch import fetch
from cat_scan.store import picture_time

from .support import DAY, NOW, DataTest, name, picture


class FetchTest(DataTest):
    def source(self):
        return self.tmp / "source"

    def fetched(self):
        return sorted(os.listdir(self.store.pictures))

    def test_takes_only_names_of_the_expected_form(self):
        wanted = [name(10), name(20, "random")]
        for good in wanted:
            picture(self.source() / good)
        surprises = [
            "notes.txt",
            "cat.jpg",
            "-cat.jpg",
            "+1-cat.jpg",
            "1-dog.jpg",
            f"{name(30)}.new",
            f"holiday-{name(30)}",
            f"{name(30)} copy.jpg",
            "x y\n" + name(40),
            # A recent time in Arabic-Indic digits, which Python also reads as a number.
            name(80).translate({ord("0") + i: 0x660 + i for i in range(10)}),
            "--delete",
        ]
        for surprise in surprises:
            (self.source() / surprise).write_text("x")
        (self.source() / name(50)).mkdir()
        (self.source() / "sub").mkdir()
        picture(self.source() / "sub" / name(60))
        (self.tmp / "secret").write_text("secret")
        (self.source() / name(70)).symlink_to(self.tmp / "secret")

        fetch(self.store, self.settings, NOW)

        self.assertEqual(self.fetched(), sorted(wanted))

    def test_changes_nothing_at_the_source(self):
        picture(self.source() / name(10))
        picture(self.source() / name(40 * DAY))
        (self.source() / "other").write_text("x")

        def snapshot():
            return {
                p.name: (p.stat().st_mtime_ns, p.stat().st_mode, p.read_bytes())
                for p in self.source().iterdir()
            }

        before = snapshot()
        fetch(self.store, self.settings, NOW)
        self.assertEqual(snapshot(), before)

    def test_does_not_fetch_again_what_was_labelled_or_pruned(self):
        labelled, old, new = name(10), name(31 * DAY), name(20)
        for each in (labelled, old, new):
            picture(self.source() / each)
        self.add(labelled, sure=True)
        (self.store.pictures / labelled).unlink()

        self.assertEqual(fetch(self.store, self.settings, NOW), 1)
        self.assertEqual(self.fetched(), [new])

    def test_keeps_the_pictures_to_the_owner(self):
        picture(self.source() / name(10))
        os.chmod(self.source() / name(10), 0o644)
        fetch(self.store, self.settings, NOW)
        self.assertEqual((self.store.pictures / name(10)).stat().st_mode & 0o077, 0)
        self.assertEqual(self.store.root.stat().st_mode & 0o777, 0o700)

    def test_a_source_that_is_not_there_is_an_error(self):
        self.settings.source = str(self.tmp / "missing")
        with self.assertRaises(RuntimeError):
            fetch(self.store, self.settings, NOW)

    def test_a_source_among_our_own_pictures_is_refused(self):
        self.settings.source = str(self.store.pictures)
        with self.assertRaises(RuntimeError):
            fetch(self.store, self.settings, NOW)

    def test_the_time_comes_from_the_name(self):
        self.assertEqual(picture_time("1500-random.jpg"), 1500)
        self.assertIsNone(picture_time("1500-random.jpg\n"))
