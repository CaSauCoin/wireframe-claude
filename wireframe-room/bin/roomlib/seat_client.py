"""One client for both seats' lanes (seat protocol 1.0): WireFrameEDA's socket or WFS's `seat` subcommand on stdio.
Every call opens its own connection and closes it (1.4); a lock per seat keeps it one connection at a time."""
import threading
import time

from . import mcp_client
from .config import check_argv
from .mcp_client import McpError, McpTimeout
from .seat_protocol import CLIENT_NAME, CORE_TOOLS, WFE_APP_READS, Describe, SeatError, refusal_of
from .seatcommon import MAX_TOOL_CALLS, cap, is_quota, nonneg_int, tokens_from

LANE_TOOLS = frozenset(CORE_TOOLS + WFE_APP_READS + ("command_classes",))
READ_TOOLS = ("design_status", "read_design", "read_guide")
TIMEOUTS = {"connect": 10, "quick": 10, "stop": 15, "read": 60, "extra": 30}   # 1.12
WAIT_START, WAIT_POLL, WAIT_CAP = 20, 15, 50                                  # wait_s of a start, a poll; 1.15's ceiling
ALLOW_WAIT_S, ALLOW_EVERY_S = 300, 5.0
MAX_NOTE = 300
STATUS = {"done": "done", "stopped": "cancelled", "failed": "failed", "refused": "refused"}


class SocketLane:
    """WireFrameEDA's AF_UNIX socket."""

    def __init__(self, path):
        self.path = path

    def open(self, timeout=TIMEOUTS["connect"]):
        if not self.path:
            raise McpError("no socket path for this lane", "unreachable")
        c = mcp_client.McpClient(CLIENT_NAME, allowed_tools=LANE_TOOLS)
        c.connect_socket(self.path, timeout)
        return c


class ProcessLane:
    """WFS's lane: a child process (`<server> --meeting-lane --connect 127.0.0.1:<port>`) speaking on its stdio."""

    def __init__(self, argv):
        self.argv = list(argv)

    def open(self, timeout=TIMEOUTS["connect"]):
        check_argv(self.argv)
        c = mcp_client.McpClient(CLIENT_NAME, allowed_tools=LANE_TOOLS)
        c.start_process(self.argv, timeout=timeout)
        return c


class SeatResult:
    """What one call came to: `refusal` is (code, message) when the app refused it or could not be reached,
    `structured` and `text` are the result's, `is_error` its flag. A consult turn that failed is a turn: refusal None."""

    def __init__(self, raw=None, refusal=None):
        self.raw = raw if isinstance(raw, dict) else {}
        sc = self.raw.get("structuredContent")
        self.structured = sc if isinstance(sc, dict) else {}
        self.text = mcp_client.result_text(self.raw)
        self.is_error = self.raw.get("isError") is True
        self.refusal = refusal
        self.ok = refusal is None and not self.is_error

    @property
    def code(self):
        return self.refusal[0] if self.refusal else None

    @property
    def status(self):
        return self.structured.get("status")

    @property
    def job(self):
        j = self.structured.get("job")
        return j if isinstance(j, int) and not isinstance(j, bool) else None


def _failure(e):
    code = e.code or ("timeout" if isinstance(e, McpTimeout) else "unreachable")
    return SeatResult(None, (code, str(e)[:MAX_NOTE]))


class SeatClient:
    def __init__(self, seat, lane):
        self.seat = seat
        self.lane = lane
        self.lock = threading.Lock()
        self.allow_waiting = False
        self.cancelled = threading.Event()   # set by cancel(): an Allow wait ends
        self._describes = {}       # app_version -> Describe
        self.seen_allow = None     # the Allow state the last call showed: allowed, pending or declined

    # -- one call = one connection
    def _locked(self, limit=None):
        """Take the lock; False when an Allow wait started meanwhile (such a call is answered needs_allow at once) or
        when `limit` seconds passed without getting it."""
        end = None if limit is None else time.monotonic() + limit
        while True:
            if self.allow_waiting:
                return False
            if self.lock.acquire(timeout=0.1):
                if self.allow_waiting:
                    self.lock.release()
                    return False
                return True
            if end is not None and time.monotonic() > end:
                return False

    def _waiting_result(self):
        return SeatResult(None, ("needs_allow", "waiting for the person to allow the meeting: the Allow wait holds this lane"))

    def _saw(self, code):
        if code == "needs_allow":
            self.seen_allow = "pending"
        elif code == "declined":
            self.seen_allow = "declined"
        elif code is None:
            self.seen_allow = "allowed"

    def _call(self, tool, args, timeout):
        if tool not in LANE_TOOLS:
            return SeatResult(None, ("not_offered", "%s is not a tool of a seat lane" % tool))
        if not self._locked():
            return self._waiting_result()
        client = None
        try:
            client = self.lane.open(TIMEOUTS["connect"])
            raw = client.call(tool, args, timeout)
            result = SeatResult(raw, refusal_of(result=raw))
            self._saw(result.code)
            return result
        except McpError as e:
            return _failure(e)
        finally:
            if client is not None:
                client.close()
            self.lock.release()

    # -- the lane's tools
    def describe(self, wait=None):
        """The lane's describe: `seat_describe` when listed, else inferred from serverInfo and tools/list (1.5).
        With `wait` seconds, a lane busy with a long call (a poll) answers with the cached describe instead of waiting for it.
        Raises SeatError (unreachable, timeout, incompatible, needs_allow, seat_busy)."""
        if not self._locked(wait):
            cached = next(iter(self._describes.values()), None)
            if self.allow_waiting:
                if cached is None:
                    raise SeatError("needs_allow", "the Allow wait holds this lane")
                return self._with_allow(cached, "needs_allow")
            if cached is None:
                raise SeatError("seat_busy", "the lane is busy with a call and nothing is cached yet")
            return cached
        client = None
        try:
            client = self.lane.open(TIMEOUTS["connect"])
            info = client.info.get("serverInfo") if isinstance(client.info, dict) else None
            tools = client.list_tools(TIMEOUTS["quick"])
            names = {t.get("name") for t in tools if isinstance(t, dict)}
            version = str((info or {}).get("version", ""))[:64]
            if "seat_describe" in names:
                raw = client.call("seat_describe", {}, TIMEOUTS["quick"])
                found = refusal_of(result=raw)
                if found is None:
                    d = Describe.parse(SeatResult(raw).structured)
                    self._describes[d.app_version] = d
                    self.seen_allow = {"none": "pending", "pending": "pending", "allowed": "allowed", "declined": "declined"}[d.allow]
                    return d
                if found[0] not in ("needs_allow", "declined"):
                    raise SeatError(found[0], found[1])
                # refused before the Allow: keep the cached describe (or the inferred one), with the Allow state the refusal tells
                base = self._describes.get(version) or (next(iter(self._describes.values())) if self._describes else None)
                return self._with_allow(base or Describe.infer(info, tools), found[0])
            d = Describe.infer(info, tools)
            self._describes[d.app_version] = d
            if self.seen_allow:
                d = self._with_allow(d, {"pending": "needs_allow", "declined": "declined"}.get(self.seen_allow, ""))
            return d
        except McpError as e:
            raise SeatError(e.code or ("timeout" if isinstance(e, McpTimeout) else "unreachable"), str(e)[:MAX_NOTE])
        finally:
            if client is not None:
                client.close()
            self.lock.release()

    @staticmethod
    def _with_allow(d, code):
        import copy
        d = copy.copy(d)
        d.allow = "pending" if code == "needs_allow" else "declined" if code == "declined" else "allowed"
        return d

    def start(self, task, meeting, wait_s=WAIT_START):
        wait = max(0, min(int(wait_s), WAIT_CAP))
        args = {"task": task, "mode": "consult", "meeting": dict(meeting, seat=self.seat), "wait_s": wait}
        return self._call("ask_penalty", args, wait + TIMEOUTS["extra"])

    def poll(self, job, wait_s=WAIT_POLL):
        wait = max(0, min(int(wait_s), WAIT_CAP))
        return self._call("ask_penalty", {"job": job, "wait_s": wait}, wait + TIMEOUTS["extra"])

    def stop(self, job):
        return self._call("stop", {"job": job}, TIMEOUTS["stop"])

    def busy(self):
        return self._call("is_busy", {}, TIMEOUTS["quick"])

    def read(self, tool, args=None):
        return self._call(tool, args if isinstance(args, dict) else {}, TIMEOUTS["read"])

    def cancel(self):
        """The conductor is closing: an Allow wait in progress ends at its next step."""
        self.cancelled.set()

    def wait_for_allow(self, timeout=ALLOW_WAIT_S, interval=ALLOW_EVERY_S, sleep=None):
        """Hold one connection and ask `seat_describe` (`is_busy` on a lane without it) until the person has answered the
        Allow: returns "allowed", "declined", "timeout" or "unreachable". Other calls on this client are answered
        needs_allow at once meanwhile (1.6)."""
        if not self._locked():
            return "unreachable"
        self.allow_waiting = True
        client = None
        try:
            client = self.lane.open(TIMEOUTS["connect"])
            names = {t.get("name") for t in client.list_tools(TIMEOUTS["quick"]) if isinstance(t, dict)}
            probe = "seat_describe" if "seat_describe" in names else "is_busy"
            end = time.monotonic() + timeout
            while True:
                if self.cancelled.is_set():
                    return "cancelled"
                raw = client.call(probe, {}, TIMEOUTS["quick"])
                found = refusal_of(result=raw)
                if found is None:
                    allow = SeatResult(raw).structured.get("allow") if probe == "seat_describe" else "allowed"
                    if allow in ("allowed", "declined"):
                        self.seen_allow = allow
                        return allow
                elif found[0] == "declined":
                    return "declined"
                elif found[0] != "needs_allow":
                    return "unreachable"
                if time.monotonic() + interval > end:
                    return "timeout"
                if sleep is not None:
                    sleep(interval)
                elif self.cancelled.wait(interval):
                    return "cancelled"
        except McpError:
            return "unreachable"
        finally:
            if client is not None:
                client.close()
            self.allow_waiting = False
            self.lock.release()


def _calls(usage):
    out = []
    for c in (usage.get("tool_calls") if isinstance(usage.get("tool_calls"), list) else [])[:MAX_TOOL_CALLS]:
        if not isinstance(c, dict) or not isinstance(c.get("tool"), str):
            continue
        tool = "".join(ch for ch in c["tool"] if ch >= " " and ch != "\x7f")[:128]
        if not tool.strip():
            continue
        call = {"tool": tool, "failed": c.get("failed") is True}
        if isinstance(c.get("id"), str) and c["id"]:
            call["id"] = c["id"][:64]
        out.append(call)
    return out


def reply_to_turn(seat, result):
    """A consult result (a tool result or a SeatResult) as meeting.turn fields (1.8 to 1.10)."""
    raw = result.raw if isinstance(result, SeatResult) else result
    raw = raw if isinstance(raw, dict) else {}
    s = raw.get("structuredContent") if isinstance(raw.get("structuredContent"), dict) else {}
    usage = s.get("usage") if isinstance(s.get("usage"), dict) else {}
    models = []
    for m in (usage.get("models") if isinstance(usage.get("models"), list) else []):
        if isinstance(m, str) and m and len(models) < 8:
            models.append(m[:128])
    answer = cap(mcp_client.result_text(raw))
    is_error = raw.get("isError") is True
    problems = [str(p) for p in (s.get("statement_problems") if isinstance(s.get("statement_problems"), list) else []) if isinstance(p, str)]
    err = s.get("error") if isinstance(s.get("error"), str) else ""
    quota = (isinstance(usage.get("quota"), dict) and usage["quota"].get("exhausted") is True) or (is_error and is_quota(answer + " " + err))
    status = STATUS.get(s.get("status"))
    out = {"answer": answer, "statement": s.get("statement") if isinstance(s.get("statement"), dict) else None, "models": models,
           "tokens": tokens_from(usage.get("tokens")), "tool_calls": _calls(usage), "quota_spent": quota, "status": status or "failed",
           "note": (err or "; ".join(problems[:3]))[:MAX_NOTE] or None}
    if status is None:
        out["status"] = "failed"
        out["note"] = out["note"] or "unexpected consult status %r" % str(s.get("status"))[:40]
    j = nonneg_int(s.get("job"))
    if j:
        out["job"] = j
    if isinstance(s.get("design_revision"), str) and s["design_revision"]:
        out["design_revision"] = s["design_revision"][:200]
    if "changed" in s and s.get("changed") != "nothing":
        out["status"] = "refused"
        out["note"] = ("the %s seat reports that this consult turn changed its design: %s" % (seat, str(s.get("changed"))[:200]))[:MAX_NOTE]
        out["escalate"] = True
    return out


def _turn(status, note, **more):
    d = {"answer": "", "statement": None, "models": [], "tokens": None, "tool_calls": [], "quota_spent": False,
         "status": status, "note": str(note)[:MAX_NOTE]}
    d.update(more)
    return d


# 1.11's "conductor does" column: (status, escalate)
_REFUSED = {"needs_allow": ("absent", True), "declined": ("absent", True), "lane_held": ("absent", True), "not_offered": ("failed", True),
            "not_consult": ("failed", True), "stop_needs_job": ("failed", True), "bad_arguments": ("failed", True), "seat_busy": ("failed", True),
            "no_such_job": ("failed", False), "seat_unavailable": ("absent", True), "meeting_not_open": ("failed", True),
            "not_lane": ("failed", True), "quota": ("failed", False), "refused": ("failed", False),
            "unreachable": ("absent", True), "incompatible": ("absent", True), "timeout": ("failed", True)}


def refused_turn(seat, code, message):
    status, escalate = _REFUSED.get(code, ("failed", False))
    d = _turn(status, "%s seat, %s: %s" % (seat, code, message))
    if escalate:
        d["escalate"] = True
    if code == "needs_allow":
        d["needs_allow"] = True
    if code == "quota":
        d["quota_spent"] = True
    return d
