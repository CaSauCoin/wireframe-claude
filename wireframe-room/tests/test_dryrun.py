import os
import unittest

import common  # noqa: F401
import dryrun


@unittest.skipUnless(dryrun.CLI and os.path.exists(dryrun.CLI) and dryrun.REPO and os.path.isdir(dryrun.CONTRACTS),
                     "set WFS_CLI (the dev wireframeshape-cli) and WFS_REPO (the WireFrameShape checkout) to run the dry run")
class DryRunTests(unittest.TestCase):
    def test_the_whole_meeting_path_with_no_model(self):
        self.assertEqual(dryrun.main(["dryrun"]), 0)


if __name__ == "__main__":
    unittest.main()
