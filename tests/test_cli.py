import contextlib
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

from cat_scan import cli, settings

from .support import DataTest, picture

ROOT = Path(__file__).parent.parent


class CliTest(DataTest):
    def config(self, **values):
        values = {"data": str(self.settings.data), "source": self.settings.source} | values
        path = self.tmp / "cat-scan.toml"
        # JSON strings, numbers and lists of strings are also TOML.
        path.write_text("".join(f"{k} = {json.dumps(v)}\n" for k, v in values.items()))
        return str(path)

    def command(self, *arguments):
        return [sys.executable, "-m", "cat_scan", "--config", *arguments]

    def now_name(self, offset=0):
        import time

        return f"{int(time.time() * 1000) - offset}-cat.jpg"

    def test_a_failing_stage_does_not_stop_the_others(self):
        old = "1000-cat.jpg"
        self.add(old)
        sent = self.tmp / "sent"
        # No source is there, and no model can be had for the new picture.
        config = self.config(source=str(self.tmp / "missing"))
        self.add(self.now_name())
        offline = mock.patch("cat_scan.models.find", side_effect=OSError("offline"))
        with offline, contextlib.redirect_stderr(io.StringIO()) as log:
            code = cli.main(["--config", config, "run"])
        self.assertEqual(code, 1)
        self.assertIn("fetch failed", log.getvalue())
        self.assertIn("label failed", log.getvalue())
        self.assertFalse((self.store.pictures / old).exists(), "prune did not run")
        self.assertFalse(sent.exists())

    def test_two_runs_at_once_do_not_notify_twice_or_fail(self):
        sent = self.tmp / "sent"
        slow = "import sys, time; open(sys.argv[1], 'a').write('x'); time.sleep(2)"
        config = self.config(notify=[sys.executable, "-c", slow, str(sent)], notify_at=1)
        for i in range(3):
            self.add(self.now_name(i * 100_000), sure=False)

        def run():
            done.append(
                subprocess.run(
                    self.command(config, "run"), cwd=ROOT, capture_output=True, text=True
                )
            )

        done = []
        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual([r.returncode for r in done], [0, 0], [r.stderr for r in done])
        self.assertEqual(sent.read_text(), "x")

    def test_fetches_while_another_process_labels(self):
        picture(self.tmp / "source" / self.now_name())
        with self.store.lock("label") as free:
            self.assertTrue(free)
            done = subprocess.run(
                self.command(self.config(), "run"), cwd=ROOT, capture_output=True, text=True
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(os.listdir(self.store.pictures)), 1)

    def test_a_lock_that_cannot_be_opened_does_not_stop_the_others(self):
        (self.store.root / "fetch.lock").mkdir()
        self.add("1000-cat.jpg", sure=False)
        with contextlib.redirect_stderr(io.StringIO()) as log:
            self.assertEqual(cli.main(["--config", self.config(), "run"]), 1)
        self.assertIn("fetch failed", log.getvalue())
        self.assertEqual(os.listdir(self.store.pictures), [])

    def test_status_says_what_there_is(self):
        self.add(self.now_name(), sure=False)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--config", self.config(), "status"]), 0)
        self.assertRegex(out.getvalue(), r"doubtful\s+1")


class SettingsTest(DataTest):
    def load(self, text):
        path = self.tmp / "s.toml"
        path.write_text(text)
        return settings.load(path)

    def test_mistakes_are_refused_by_name(self):
        for text in (
            "weekyl = 3",
            'weekly = "3"',
            'notify = "notify-send"',
            "notify = [1]",
            "keep_days = 0",
            'detectors = ["x"]',
            'notify = ["curl", 1, "s3cret"]',
        ):
            with self.assertRaises(settings.Wrong, msg=text) as failure:
                self.load(text)
            self.assertNotIn("s3cret", str(failure.exception))

    def test_a_named_file_must_exist(self):
        with self.assertRaises(settings.Wrong):
            settings.load(self.tmp / "missing.toml")
