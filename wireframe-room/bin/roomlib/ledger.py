"""ledger.jsonl (the PM's own tool calls, written by PostToolUse) and po-log.jsonl (the PO's words,
written by UserPromptSubmit). Append-only, under a file lock, one JSON object per line."""
import fcntl
import hashlib
import os
import re
import time
import uuid

from . import jsonio

MAX_LINE = 200_000


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _meeting_dir(room, meeting):
    if not isinstance(meeting, str) or not meeting or not all(c.isalnum() or c in "-_" for c in meeting) or len(meeting) > 100:
        raise ValueError("bad meeting id")
    return os.path.join(room, "meetings", meeting)


def append(path, obj):
    line = jsonio.dumps(obj)
    if len(line) > MAX_LINE:
        obj = dict(obj)
        for k in list(obj):
            if isinstance(obj[k], str) and len(obj[k]) > 50_000:
                obj[k] = obj[k][:50_000]
        line = jsonio.dumps(obj)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.write(line + "\n")
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read(path, limit=100_000):
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i >= limit:
                    break
                try:
                    v = jsonio.loads(line)
                except jsonio.Hostile:
                    continue
                if isinstance(v, dict):
                    out.append(v)
    except OSError:
        pass
    return out


def room_ledger(room):
    return os.path.join(room, "ledger.jsonl")


def room_po_log(room):
    return os.path.join(room, "po-log.jsonl")


def args_hash(args):
    return hashlib.sha256(jsonio.dumps(args).encode("utf-8")).hexdigest()


def append_ledger(room, entry):
    entry = dict(entry)
    entry.setdefault("id", new_id())
    entry.setdefault("at", now())
    entry.setdefault("t", time.time())
    append(room_ledger(room), entry)


def append_po(room, session_id, text):
    """Log what the person typed. Returns False when nothing of the prompt was the person's."""
    kept, removed = person_text(text)
    if kept is None:
        return False
    entry = {"at": now(), "t": time.time(), "session_id": session_id, "text": kept}
    if removed:
        entry["blocks_removed"] = removed
    append(room_po_log(room), entry)
    return True


def ledger_since(room, t0=0.0, pred=None):
    return [e for e in read(room_ledger(room)) if e.get("t", 0) > t0 and (pred is None or pred(e))]


def said_found(room, said, after_t):
    """True when `said` (trimmed, non-empty) appears verbatim in a PO log entry written after `after_t`."""
    if not isinstance(said, str):
        return False
    s = said.strip()
    if not s:
        return False
    for e in read(room_po_log(room)):
        if e.get("t", 0) > after_t and isinstance(e.get("text"), str) and s in e["text"]:
            return True
    return False


# Text the harness puts in a prompt that the person did not type (a subagent's notification, another
# session's message, a reminder). It is never the PO speaking, so it never enters po-log.jsonl.
HARNESS_TAGS = ("task-notification", "cross-session-message", "system-reminder", "side-sessions-event", "ci-monitor-event")
_START = re.compile(r"\A\s*<(?:%s)\b" % "|".join(HARNESS_TAGS), re.I)
_BLOCK = re.compile(r"<(%s)\b[^>]*>.*?</\1\s*>" % "|".join(HARNESS_TAGS), re.I | re.S)
_OPEN = re.compile(r"<(?:%s)\b.*\Z" % "|".join(HARNESS_TAGS), re.I | re.S)


def person_text(text):
    """(text kept, blocks removed) for a prompt; (None, 0) when the whole prompt is the harness's.
    A prompt with no harness block comes back byte for byte."""
    if not isinstance(text, str) or _START.match(text):
        return None, 0
    removed = 0
    for _ in range(16):
        text, n = _BLOCK.subn("", text)
        removed += n
        if not n:
            break
    text, n = _OPEN.subn("", text)   # an unclosed block runs to the end: dropped too
    removed += n
    if removed and not text.strip():
        return None, removed
    return text, removed


def new_id():
    return uuid.uuid4().hex[:16]
