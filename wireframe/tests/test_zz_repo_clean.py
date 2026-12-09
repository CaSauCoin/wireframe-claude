"""The suite leaves nothing behind in the repository: it runs last (zz) and compares the repository root with the
listing taken when the first test module was imported (common.py)."""
import os
import unittest

import common


class RepoCleanTests(unittest.TestCase):
    def test_the_repository_is_unchanged_after_the_suite(self):
        new = sorted(common.tree(common.REPO_ROOT) - common.TREE_AT_START)
        self.assertEqual(new, [], "the tests left files in the repository: %s" % new[:10])
        cwd_new = sorted(set(os.listdir(os.getcwd())) - common.CWD_AT_START)
        self.assertEqual(cwd_new, [], "the tests left files in the working folder: %s" % cwd_new[:10])


if __name__ == "__main__":
    unittest.main()
