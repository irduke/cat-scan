import json
import subprocess
import sys
import time

from cat_scan.notify import notify

from .support import DAY, NOW, DataTest, name

# Writes down the arguments it got, one run a line.
RECORD = "import json, sys; open(sys.argv[1], 'a').write(json.dumps(sys.argv[2:]) + '\\n')"


class NotifyTest(DataTest):
    def setUp(self):
        super().setUp()
        self.log = self.tmp / "sent"
        self.settings.notify_at = 2
        self.settings.notify = [sys.executable, "-c", RECORD, str(self.log)]
        for i in (1, 2, 3):
            self.add(name(i * 1000), sure=False)

    def sent(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_appends_title_and_text_to_the_command_as_written(self):
        # What a shell would change. Harmless even if one ever did get to see it.
        odd = ["a b", "$HOME", "; true", "'\"", "`true`", "*", ""]
        self.settings.notify += odd
        self.assertTrue(notify(self.store, self.settings, NOW))
        [arguments] = self.sent()
        self.assertEqual(arguments[:-2], odd)
        self.assertEqual(arguments[-2], "cat-scan")
        self.assertIn("3", arguments[-1])

    def test_at_most_once_a_week(self):
        notify(self.store, self.settings, NOW)
        notify(self.store, self.settings, NOW + 6 * DAY)
        self.assertEqual(len(self.sent()), 1)
        notify(self.store, self.settings, NOW + 7 * DAY)
        self.assertEqual(len(self.sent()), 2)

    def test_not_before_enough_pictures_wait(self):
        self.settings.notify_at = 4
        self.assertFalse(notify(self.store, self.settings, NOW))
        self.assertEqual(self.sent(), [])

    def test_a_limit_above_the_weekly_one_still_tells(self):
        self.settings.notify_at, self.settings.weekly, self.settings.sure_share = 99, 2, 0
        self.assertTrue(notify(self.store, self.settings, NOW))

    def test_no_command_means_nothing(self):
        self.settings.notify = []
        self.assertFalse(notify(self.store, self.settings, NOW))

    def test_a_command_that_fails_is_tried_again(self):
        good, self.settings.notify = self.settings.notify, [sys.executable, "-c", "exit(3)"]
        with self.assertRaises(RuntimeError):
            notify(self.store, self.settings, NOW)
        self.settings.notify = good
        self.assertTrue(notify(self.store, self.settings, NOW + 60))

    def test_a_command_that_hangs_is_killed_with_its_children(self):
        flag = self.tmp / "survived"
        child = f"import time; time.sleep(3); open({str(flag)!r}, 'w')"
        self.settings.notify = [
            sys.executable,
            "-c",
            "import subprocess, sys, time\n"
            f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
            "time.sleep(60)",
        ]
        self.settings.notify_timeout = 1
        start = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            notify(self.store, self.settings, NOW)
        self.assertLess(time.monotonic() - start, 10)
        time.sleep(3)
        self.assertFalse(flag.exists())
