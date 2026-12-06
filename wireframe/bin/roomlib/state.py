"""The room's working state under <room>/meetings/<meeting_id>/: running.json, conductor.jsonl,
raw/<n>.json, prompts/, summary.md. Nothing here is ever written under the exchange folder."""
import hashlib
import json
import os
import tempfile

from . import jsonio, ledger
from .paths import inside, PathRefused


class Meeting:
    def __init__(self, room, meeting):
        self.room = room
        self.id = meeting
        self.dir = ledger._meeting_dir(room, meeting)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def ensure(self):
        for d in ("prompts", "raw"):
            os.makedirs(self.path(d), exist_ok=True)

    # running.json: the turns in flight
    def load_running(self):
        try:
            with open(self.path("running.json"), "rb") as f:
                v = jsonio.loads(f.read(2_000_000))
        except (OSError, jsonio.Hostile):
            return {"turns": []}
        return v if isinstance(v, dict) and isinstance(v.get("turns"), list) else {"turns": []}

    def save_running(self, data):
        self.ensure()
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".running-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, self.path("running.json"))

    def log(self, event, **fields):
        rec = {"event": event}
        rec.update(fields)
        rec["at"] = ledger.now()
        ledger.append(self.path("conductor.jsonl"), rec)

    def write_raw(self, n, reply):
        """Write the reply as the app returned it; the SHA-256 of the file's bytes is returned."""
        self.ensure()
        data = json.dumps(reply, ensure_ascii=False, sort_keys=True).encode("utf-8")
        with open(self.path("raw", "%d.json" % n), "wb") as f:
            f.write(data)
        return hashlib.sha256(data).hexdigest()

    def prompt_file(self, name):
        """The text of a prompt file inside this meeting's prompts/ folder (refused outside it)."""
        base = self.path("prompts")
        real = inside(os.path.join(base, name) if not os.path.isabs(name) else name, base)
        with open(real, "rb") as f:
            data = f.read(80_001)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise PathRefused("the prompt file is not UTF-8")
        return real, text


def head_summary(room, meeting=None, limit=4000):
    """The head of summary.md (the newest meeting's, or the named one), for the session context."""
    cands = []
    mroot = os.path.join(room, "meetings")
    try:
        names = [meeting] if meeting else sorted(os.listdir(mroot))
    except OSError:
        return ""
    for n in names:
        p = os.path.join(mroot, n, "summary.md")
        if os.path.isfile(p):
            cands.append((os.path.getmtime(p), p))
    if not cands:
        return ""
    try:
        with open(max(cands)[1], "r", encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""
