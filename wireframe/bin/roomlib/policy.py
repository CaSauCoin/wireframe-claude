"""WFS's pinned command classes (crates/engine/src/policy_classes.txt), vendored in data/ with its hash.
The guard lets `execute` and `batch` run only commands whose class is `read`, the records commands
the ADR gives the PM, and the chair's calls (which still need the PO's words). The copy is refreshed
with `room refresh-policy --from-app`, which reads the running WFS's seat lane; no test reads WFS's source."""
import hashlib
import json
import os

DATA = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "data")
TABLE = os.path.join(DATA, "policy_classes.txt")
HASH = os.path.join(DATA, "policy_classes.sha256")
PINS = os.path.join(DATA, "wfs-seat.json")
WFE_PINS = os.path.join(DATA, "wfe-seat.json")      # WireFrameEDA: its version and its seat rules' hash
# the records commands (class meeting_records) the PM may run: never the turn, never ask in stage 1
PM_RECORDS = ("meeting.start", "meeting.agenda", "meeting.minutes", "meeting.revise", "meeting.options")
_cache = {}


def load(path=TABLE):
    """{command id: class}. Missing or unreadable: an empty table, so nothing but PM_RECORDS passes."""
    key = os.path.realpath(path)
    if key not in _cache:
        table = {}
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) == 2:
                        table[parts[0]] = parts[1]
        except OSError:
            pass
        _cache[key] = table
    return _cache[key]


def class_of(command):
    if not isinstance(command, str) or command != command.strip():
        return None
    return load().get(command.lower())


def execute_allowed(command):
    """(allowed, why) for a command run through execute or batch."""
    c = class_of(command)
    if command.lower() in PM_RECORDS if isinstance(command, str) else False:
        return True, ""
    if c == "read":
        return True, ""
    if c == "chair":
        return True, ""   # the PO-words path decides
    return False, "%s is class %s in WFS's table: the room's execute runs reads and the PM's records commands only" % (str(command)[:80], c or "unknown")


def digest(path=TABLE):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def pins(path=PINS):
    """The WFS describe fields the plugin was last checked against (data/wfs-seat.json); {} when unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def pin_status(describe):
    """How a live describe compares with the pins. WFS: classes (the table the guard holds against the app's hash),
    chair_rule and seat_rules. WireFrameEDA (data/wfe-seat.json): app_version and seat_rules.
    A stale pin is a warning, never a stop (the engine is the referee)."""
    if describe.app == "wfe":
        wp = pins(WFE_PINS)

        def same_wfe(live, pin):
            if live is None or pin is None:
                return "unknown"
            return "same" if live == pin else "changed"
        return {"app_version": same_wfe(describe.app_version, wp.get("app_version")),
                "seat_rules": same_wfe(describe.seat_rules_sha256, wp.get("seat_rules_sha256"))}
    spec = describe.app_specific if isinstance(describe.app_specific, dict) else {}
    pinned = pins()
    pinned_spec = pinned.get("app_specific") if isinstance(pinned.get("app_specific"), dict) else {}

    def same(live, pin):
        if live is None or pin is None:
            return "unknown"
        return "same" if live == pin else "changed"

    live_hash = spec.get("command_classes_sha256")
    try:
        held = digest()
    except OSError:
        held = None
    classes = "unknown" if live_hash is None or held is None else ("fresh" if live_hash == held else "stale")
    return {"classes": classes,
            "chair_rule": same(spec.get("chair_calls"), pinned_spec.get("chair_calls")),
            "seat_rules": same(describe.seat_rules_sha256, pinned.get("seat_rules_sha256"))}


class RefreshRefused(Exception):
    """The running app's table cannot be taken: nothing is written."""


_ROW = None


def _parse_table(text):
    """{id: class} of a table text, or RefreshRefused when a row is not `<id> <class>`."""
    import re
    global _ROW
    _ROW = _ROW or re.compile(r"^[A-Za-z0-9_.-]{1,120} [a-z_]{1,40}$")
    if not isinstance(text, str) or not text or len(text) > 2_000_000 or not text.endswith("\n"):
        raise RefreshRefused("the table is empty, too large or does not end in a newline")
    rows = {}
    for line in text.split("\n")[:-1]:
        if not _ROW.match(line) or line.split(" ")[0] in rows:
            raise RefreshRefused("a table row is not `<command id> <class>` or repeats a command: %r" % line[:80])
        rows[line.split(" ")[0]] = line.split(" ")[1]
    return rows


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def refresh_from_app(client, data_dir=DATA):
    """Rewrite data/policy_classes.txt, data/policy_classes.sha256 and data/wfs-seat.json from the running WFS's seat lane
    (`seat_describe`, then `command_classes`). Refuses, writing nothing, when the lane is not allowed, is not WFS's, or the
    table's hash is not the one the app states twice. Returns the lines to print: what changed."""
    from .seat_protocol import SeatError
    try:
        d = client.describe()
    except SeatError as e:
        raise RefreshRefused("WFS's seat lane cannot be used: %s (%s)" % (e.message, e.code))
    if d.app != "wfs":
        raise RefreshRefused("this lane is %s's, not WireFrameShape's" % d.app_name)
    if d.allow != "allowed":
        raise RefreshRefused("the meeting is not allowed yet: press Allow on %s, then run this again" % (d.allow_where or "WireFrameShape's meeting card"))
    if "command_classes" not in d.app_reads:
        raise RefreshRefused("this WireFrameShape build does not offer command_classes")
    res = client.read("command_classes")
    if res.refusal:
        raise RefreshRefused("command_classes was refused: %s (%s)" % (res.refusal[1], res.refusal[0]))
    got = res.structured
    table, stated, count = got.get("table"), got.get("sha256"), got.get("count")
    rows = _parse_table(table)
    data = table.encode("utf-8")
    real = hashlib.sha256(data).hexdigest()
    live = (d.app_specific or {}).get("command_classes_sha256")
    if not (real == stated == live):
        raise RefreshRefused("the table's hash does not match: its bytes %s, command_classes says %s, seat_describe says %s" % (real[:12], str(stated)[:12], str(live)[:12]))
    if count != len(rows):
        raise RefreshRefused("command_classes counts %s commands but its table holds %d" % (count, len(rows)))
    old = load(os.path.join(data_dir, "policy_classes.txt")) if os.path.exists(os.path.join(data_dir, "policy_classes.txt")) else {}
    old = dict(old)
    added = sorted(set(rows) - set(old))
    removed = sorted(set(old) - set(rows))
    reclassed = sorted(k for k in rows if k in old and rows[k] != old[k])
    chairs = (d.app_specific or {}).get("chair_calls")
    try:
        with open(os.path.join(data_dir, "wfs-seat.json"), encoding="utf-8") as f:
            pinned = json.load(f)
    except (OSError, ValueError):
        pinned = {}
    old_chairs = (pinned.get("app_specific") or {}).get("chair_calls") if isinstance(pinned, dict) else None
    pins_out = {"protocol": d.protocol, "app_version": d.app_version, "seat_rules_sha256": d.seat_rules_sha256,
                "app_specific": {"command_classes_sha256": real, "chair_calls": chairs if chairs is not None else []}}
    _write(os.path.join(data_dir, "policy_classes.txt"), data)
    _write(os.path.join(data_dir, "policy_classes.sha256"), (real + "\n").encode("ascii"))
    _write(os.path.join(data_dir, "wfs-seat.json"), (json.dumps(pins_out, indent=2) + "\n").encode("utf-8"))
    _cache.clear()
    lines = ["WireFrameShape %s, seat protocol %s: %d commands, sha256 %s" % (d.app_version, d.protocol, len(rows), real)]

    def names(label, items):
        return "%s: %d%s" % (label, len(items), (" (" + ", ".join(items[:12]) + (", ..." if len(items) > 12 else "") + ")") if items else "")

    lines += [names("rows added", added), names("rows removed", removed), names("rows re-classed", ["%s %s -> %s" % (k, old[k], rows[k]) for k in reclassed])]
    lines.append("chair rule: " + ("unchanged" if chairs == old_chairs else "CHANGED: review the guard's is_chair_call against data/wfs-seat.json"))
    return lines
