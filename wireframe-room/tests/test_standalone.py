"""The unit tests need nothing of the apps' source trees: no test reads a path above the plugin, a crates/ folder or
WFS's class table outside data/."""
import os
import re
import unittest

import common

EXEMPT = ("test_standalone.py",)
TABLE = "policy_classes" + ".txt"
FORBIDDEN = (("crates" + "/", "names a crates/ folder"), ("os." + "pardir", "walks above the plugin"))
ABOVE = re.compile(r"\"\.\.\"\s*,\s*\"\.\.\"")


class StandaloneTests(unittest.TestCase):
    def test_no_test_reads_an_app_source_tree(self):
        seen = 0
        for base, _, files in os.walk(common.HERE):
            for fn in files:
                if not fn.endswith(".py") or fn in EXEMPT:
                    continue
                seen += 1
                text = open(os.path.join(base, fn), encoding="utf-8").read()
                for needle, why in FORBIDDEN:
                    self.assertNotIn(needle, text, "%s %s" % (fn, why))
                for line in text.splitlines():
                    if TABLE in line:
                        self.assertIn("data", line, "%s names WFS's class table outside data/: %s" % (fn, line.strip()))
                self.assertIsNone(ABOVE.search(text), "%s walks above the plugin" % fn)
        self.assertGreater(seen, 10)


class FakesNeedTheirFolder(common.TempCase):
    def test_a_fake_without_fake_dir_refuses_and_writes_nothing(self):
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_")}
        for argv in ([common.FAKE_WFS, "--connect", "127.0.0.1:1"], [common.FAKE_WFS, "--meeting-lane", "--connect", "127.0.0.1:1"]):
            p = subprocess.run([sys.executable] + argv, cwd=self.tmp, env=env, input=b"", capture_output=True, timeout=30)
            self.assertEqual(p.returncode, 2, argv)
            self.assertIn(b"FAKE_DIR", p.stderr)
        self.assertEqual(os.listdir(self.tmp), [])


if __name__ == "__main__":
    unittest.main()
