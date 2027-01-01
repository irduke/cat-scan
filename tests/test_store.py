import os
import subprocess
import sys

from cat_scan.prune import prune
from cat_scan.store import Store, Unsafe, read_json, write_json

from .support import DAY, NOW, DataTest, name


def age(path, seconds):
    os.utime(path, (NOW - seconds, NOW - seconds), follow_symlinks=False)


class FolderTest(DataTest):
    def test_refuses_a_folder_with_other_things_in_it(self):
        home = self.tmp / "home"
        home.mkdir()
        home.chmod(0o755)
        (home / ".netrc").write_text("secret")
        with self.assertRaisesRegex(Unsafe, "empty"):
            Store(home)
        self.assertEqual(os.listdir(home), [".netrc"])
        self.assertEqual(home.stat().st_mode & 0o777, 0o755)

    def test_changes_the_mode_only_of_a_folder_it_made(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        empty.chmod(0o750)
        store = Store(empty)
        self.assertEqual(empty.stat().st_mode & 0o777, 0o750)
        self.assertEqual(store.pictures.stat().st_mode & 0o777, 0o700)
        # And opens it again, though it is no longer empty.
        Store(empty)
        self.assertEqual(Store(self.tmp / "new").root.stat().st_mode & 0o777, 0o700)

    def test_refuses_a_link_in_place_of_a_subfolder(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        self.store.pictures.rmdir()
        self.store.pictures.symlink_to(elsewhere)
        with self.assertRaises(Unsafe):
            Store(self.store.root)


class CleanUpTest(DataTest):
    def test_deletes_only_the_temporary_files_that_it_made(self):
        ours = [
            self.store.pictures / f".{name(10)}.Ab3dEf",
            self.store.labels / ".cat-scan-a1b2c3d4.tmp",
            self.store.answers / ".cat-scan-a1b2c3d4.tmp",
            self.store.state / ".cat-scan-a1b2c3d4.tmp",
        ]
        others = [
            self.store.root / ".bashrc",
            self.store.root / ".netrc",
            self.store.root / ".cat-scan-a1b2c3d4.tmp",
            self.store.pictures / ".bashrc",
            self.store.labels / ".netrc",
        ]
        for path in ours + others:
            path.write_text("x")
            age(path, 2 * DAY)
        (self.tmp / "ssh").mkdir()
        link = self.store.root / ".ssh"
        link.symlink_to(self.tmp / "ssh")
        inner = self.store.labels / ".cat-scan-link.tmp"
        inner.symlink_to(self.tmp / "ssh")
        folder = self.store.labels / ".cat-scan-folder.tmp"
        folder.mkdir()
        for path in (link, inner, folder):
            age(path, 2 * DAY)
        young = self.store.labels / ".cat-scan-young.tmp"
        young.write_text("x")
        age(young, 60)

        prune(self.store, self.settings, NOW)

        self.assertEqual([p for p in ours if p.exists()], [])
        self.assertEqual([p for p in [*others, young] if not p.exists()], [])
        self.assertTrue(link.is_symlink() and inner.is_symlink() and folder.is_dir())

    def test_a_folder_named_like_a_picture_stops_nothing(self):
        (self.store.pictures / name(40 * DAY)).mkdir()
        old = self.add(name(31 * DAY), sure=True)
        self.add(name(10))
        self.assertEqual(prune(self.store, self.settings, NOW), 1)
        self.assertFalse((self.store.pictures / old).exists())


class WriteTest(DataTest):
    def test_a_write_that_fails_leaves_the_old_file_and_nothing_else(self):
        path = self.store.labels / "x.json"
        write_json(path, {"old": 1})
        with self.assertRaises(TypeError):
            write_json(path, {"new": 2, "bad": object()})
        self.assertEqual(read_json(path), {"old": 1})
        self.assertEqual(os.listdir(self.store.labels), ["x.json"])

    def test_a_killed_write_leaves_the_old_file(self):
        path = self.store.labels / "x.json"
        write_json(path, {"old": 1})
        code = (
            "import os, sys, json; from pathlib import Path; from cat_scan import store\n"
            "json.dump = lambda value, file: (file.write('{'), file.flush(), os._exit(9))\n"
            f"store.write_json(Path({str(path)!r}), 1)"
        )
        root = os.path.dirname(os.path.dirname(__file__))
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=root).returncode, 9)
        self.assertEqual(read_json(path), {"old": 1})
