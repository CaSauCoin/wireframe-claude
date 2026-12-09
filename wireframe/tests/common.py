"""Shared test helpers: the import path, a scratch room folder, and the fakes' locations."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "bin"))
sys.path.insert(0, os.path.join(HERE, "fakes"))
FAKE_WFS = os.path.join(HERE, "fakes", "fake_wfs_mcp.py")
FIXTURES = os.path.join(HERE, "fixtures")

from roomlib import config  # noqa: E402

REPO_ROOT = os.path.dirname(PLUGIN)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def tree(root):
    """Every path under root except .git and caches (relative)."""
    out = set()
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for n in dirs + files:
            out.add(os.path.relpath(os.path.join(base, n), root))
    return out


TREE_AT_START = tree(REPO_ROOT)
CWD_AT_START = set(os.listdir(os.getcwd()))


class TempCase(unittest.TestCase):
    """A test with a scratch folder under the system temp dir, removed afterwards."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="room-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def make_room(self, **over):
        room = os.path.join(self.tmp, "room")
        ex = os.path.join(self.tmp, "ex")
        os.makedirs(os.path.join(room, "meetings", "m1", "prompts"), exist_ok=True)
        os.makedirs(os.path.join(ex, "meeting"), exist_ok=True)
        raw = {"room": 1, "product": "SK-1", "exchange": ex, "boards": ["sk1-main"],
               "wfs": {"server": FAKE_WFS, "port": 7878}, "wfe": {"socket": os.path.join(self.tmp, "wfe.sock")},
               "po_language": "vi", "budget": {"turn_s": 900}}
        raw.update(over)
        if over.get("dryrun") and "wfs" not in over:
            raw["wfs"] = {"cli": FAKE_WFS, "port": 7878}      # a dry run starts the development CLI: the fake stands in for it
        with open(os.path.join(room, "room.json"), "w") as f:
            json.dump(raw, f)
        self.fake_dir = os.path.join(self.tmp, "fake")
        os.makedirs(self.fake_dir, exist_ok=True)
        os.environ["FAKE_DIR"] = self.fake_dir
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("FAKE_DIR", "FAKE_ITEMS", "FAKE_ABSENT", "FAKE_MODE", "FAKE_STATE", "FAKE_SLOW_S", "FAKE_SEAT_WFS")])
        self.room = room
        return config.load(room)

    def prompt(self, name, text):
        p = os.path.join(self.room, "meetings", "m1", "prompts", name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return name

    def fake_lines(self, name):
        p = os.path.join(self.fake_dir, name)
        return [json.loads(x) for x in open(p)] if os.path.exists(p) else []
