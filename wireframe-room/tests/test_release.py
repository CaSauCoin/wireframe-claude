"""What a public release needs: no stray files tracked, a semver version in plugin.json and none in the marketplace."""
import json
import os
import re
import shutil
import subprocess
import unittest

import common

STRAY = re.compile(r"(^|/)(argv-[^/]*\.json|clients\.jsonl|seat-[^/]*/.*|__pycache__/.*)$")
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")


class ReleaseTests(unittest.TestCase):
    def test_no_tracked_file_is_a_stray_test_artefact(self):
        if not shutil.which("git") or not os.path.isdir(os.path.join(common.REPO_ROOT, ".git")):
            self.skipTest("not a git checkout")
        out = subprocess.run(["git", "ls-files"], cwd=common.REPO_ROOT, capture_output=True, text=True, timeout=30).stdout.splitlines()
        self.assertGreater(len(out), 10)
        self.assertEqual([p for p in out if STRAY.search(p)], [])

    def test_gitignore_names_the_artefacts(self):
        rules = open(os.path.join(common.REPO_ROOT, ".gitignore"), encoding="utf-8").read().split()
        for rule in ("argv-*.json", "clients.jsonl", "seat-*/", "__pycache__/"):
            self.assertIn(rule, rules)

    def test_the_plugin_has_a_semver_version_and_the_marketplace_none(self):
        plugin = json.load(open(os.path.join(common.PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8"))
        self.assertRegex(plugin.get("version", ""), SEMVER)
        market = json.load(open(os.path.join(common.REPO_ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
        self.assertNotIn("version", market)
        for entry in market["plugins"]:
            self.assertNotIn("version", entry)

    def test_the_licence_is_in_both_places(self):
        for d in (common.REPO_ROOT, common.PLUGIN):
            self.assertIn("Copyright (c) 2026 CaSauCoin. All rights reserved.", open(os.path.join(d, "LICENSE"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
