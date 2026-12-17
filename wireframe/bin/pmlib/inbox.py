"""The HLR inbox: the PO's first /wireframe:pm (or /wireframe:init) words arrive before pm/state.json exists. The hook keeps them in the user's data dir;
pm init takes them and makes them HLR 001."""
import hashlib
import json
import os
import re
import time
import uuid

from . import paths, redact, store

# `/wireframe:init` is kept too, but never a bare `/init`: that is Claude Code's own command.
PM_WORDS = re.compile(r"^\s*/(?:(?:wireframe:)?pm|wireframe:init)(?:\s|$)")
LEAD = re.compile(r"^\s*/(?:(?:wireframe:)?pm|wireframe:init)(?:\s+|$)")
# The orchestrator's own words (`/wireframe:pm status`, `check`, `resume <id>`, `stop`): never a requirement.
CONTROL = re.compile(r"^(?:status|check|resume|stop)(?:\s+\S+)?$", re.IGNORECASE)
SWEEP_AGE = 24 * 3600.0
TAKE_AGE = 2 * 3600.0
NAME = re.compile(r"^([0-9]{13})-[0-9a-f]{6}\.json$")


def strip_pm(text):
    """`text` without its leading command word (/wireframe:pm or /wireframe:init; the unprefixed pm form too)."""
    return LEAD.sub("", text, count=1).strip()


def inbox_dir():
    return os.path.join(paths.user_data_dir(), "inbox")


def _sweep(d, now):
    try:
        names = os.listdir(d)
    except OSError:
        return
    for n in names:
        m = NAME.match(n)
        if not m:
            continue
        p = os.path.join(d, n)
        try:
            if now - int(m.group(1)) / 1000.0 > SWEEP_AGE or now - os.path.getmtime(p) > SWEEP_AGE:
                os.unlink(p)
        except OSError:
            pass


def record(ev, text):
    """Keep the PO's /wireframe:pm or /wireframe:init prompt (`text`, as the hook saw it) for the folder in `ev`. Does nothing for other prompts."""
    cwd = ev.get("cwd")
    if not isinstance(text, str) or not PM_WORDS.match(text) or not isinstance(cwd, str) or not cwd or "\0" in cwd:
        return
    clean = redact.redact(text)[0]
    now = time.time()
    paths.ensure_user_data_dir()
    d = inbox_dir()
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    _sweep(d, now)
    sid = ev.get("session_id")
    entry = {"t": store.now_iso(now), "session_id": sid if isinstance(sid, str) else None, "cwd": os.path.realpath(cwd), "text": clean,
             "sha256": hashlib.sha256(clean.encode("utf-8")).hexdigest()}
    final = os.path.join(d, "%013d-%s.json" % (int(now * 1000), uuid.uuid4().hex[:6]))
    tmp = final + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False)
        os.replace(tmp, final)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def take(cwd):
    """(path, entry) of the newest entry for `cwd` that is at most 2 h old and holds words after the command word, other than a control
    word (status, check, resume, stop); None when there is none."""
    d = inbox_dir()
    want = os.path.realpath(cwd)
    now = time.time()
    best = None
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return None
    for n in names:
        if not NAME.match(n):
            continue
        p = os.path.join(d, n)
        try:
            with open(p, encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(e, dict) or e.get("cwd") != want or not isinstance(e.get("text"), str) or not isinstance(e.get("t"), str):
            continue
        t = store.parse_iso(e["t"])
        words = strip_pm(e["text"])
        if t is None or now - t > TAKE_AGE or not words or CONTROL.match(words):
            continue
        if best is None or (t, n) > best[0]:
            best = ((t, n), p, e)
    return (best[1], best[2]) if best else None
