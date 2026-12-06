"""The seat protocol 1.0 as data: the describe a lane gives (or is inferred), the refusal codes and how a
refusal is read. See docs/seat-protocol-1.0.md (pinned copy). Nothing here speaks to a lane."""
import re

PROTOCOL_MAJOR = 1
CLIENT_NAME = "wireframeshape-meeting"
CORE_TOOLS = ("seat_describe", "ask_penalty", "stop", "is_busy", "design_status", "read_design", "read_guide")
WFE_APP_READS = ("wfe_wfs_link_status", "pipeline_status")
PHASES = ("requirements", "pushback", "critique", "followup", "question", "stack_up")
SEATS = ("mechanics", "electronics")
APPS = {"wfs": ("WireFrameShape", "mechanics"), "wfe": ("WireFrameEDA", "electronics")}
ALLOW_STATES = ("none", "pending", "allowed", "declined")
# what an app sends (1.11), and what the conductor makes itself
APP_REFUSALS = ("needs_allow", "declined", "lane_held", "not_offered", "not_consult", "stop_needs_job", "bad_arguments", "seat_busy",
                "no_such_job", "seat_unavailable", "meeting_not_open", "not_lane", "quota", "refused")
CONDUCTOR_REFUSALS = ("unreachable", "incompatible", "timeout")
REFUSAL_CODES = APP_REFUSALS + CONDUCTOR_REFUSALS
# WireFrameEDA's sentences today, in 1.11's order, first match wins; used only when a result carries no typed refusal
LEGACY_TEXT = (
    ("waiting for the person to allow", "needs_allow"),
    ("declined", "declined"),
    ("another design meeting is already connected", "lane_held"),
    ("is not a tool this connection offers", "not_offered"),
    ("asks consult turns only", "not_consult"),
    ("stop names the consult turn", "stop_needs_job"),
    ("is still running; poll it", "seat_busy"),
    ("still working on the last request", "seat_busy"),
    ("there is no consult turn with that job id", "no_such_job"),
    ("cannot run a consult turn", "seat_unavailable"),
    ("no agent is connected", "seat_unavailable"),
    ("quota", "quota"),
    ("credits", "quota"),
)
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class SeatError(Exception):
    """A seat cannot be used: `code` is one of REFUSAL_CODES."""

    def __init__(self, code, message):
        Exception.__init__(self, message)
        self.code = code
        self.message = message


def _bad(why):
    raise SeatError("incompatible", why)


def _text(d, key, lo, hi):
    v = d.get(key)
    if not isinstance(v, str) or not lo <= len(v) <= hi:
        _bad("describe.%s is not a string of %d to %d characters" % (key, lo, hi))
    return v


def _names(v, what, limit=64):
    if not isinstance(v, list) or len(v) > limit or not all(isinstance(x, str) and 0 < len(x) <= 64 for x in v):
        _bad("describe.%s is not a list of at most %d short strings" % (what, limit))
    return list(v)


def _count(d, key):
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10_000_000:
        _bad("describe.limits.%s is not a whole number" % key)
    return v


class Describe:
    """What a lane says it is (1.7.1), checked; `inferred` for a WireFrameEDA lane that has no seat_describe."""

    def __init__(self, **kw):
        self.protocol = kw["protocol"]
        self.app = kw["app"]
        self.app_name = kw["app_name"]
        self.app_version = kw["app_version"]
        self.seat = kw["seat"]
        self.mode = kw["mode"]
        self.allow = kw["allow"]
        self.allow_where = kw["allow_where"]
        self.statement_versions = kw["statement_versions"]
        self.meeting_reads = kw["meeting_reads"]
        self.core = kw["core"]
        self.app_reads = kw["app_reads"]
        self.seat_rules_sha256 = kw["seat_rules_sha256"]
        self.limits = kw["limits"]
        self.app_specific = kw["app_specific"]
        self.inferred = kw["inferred"]

    @property
    def major(self):
        return int(self.protocol.split(".")[0])

    def offers(self, tool):
        return tool in self.core or tool in self.app_reads

    @classmethod
    def parse(cls, structured):
        if not isinstance(structured, dict):
            _bad("seat_describe gave no object")
        protocol = _text(structured, "protocol", 3, 16)
        if not re.match(r"^\d{1,3}\.\d{1,3}$", protocol):
            _bad("describe.protocol %r is not MAJOR.MINOR" % protocol[:20])
        app = structured.get("app")
        if app not in APPS:
            _bad("describe.app is neither wfs nor wfe")
        seat = structured.get("seat")
        if seat not in SEATS:
            _bad("describe.seat is neither mechanics nor electronics")
        mode = structured.get("mode")
        if mode != "app":
            _bad("describe.mode is not app")
        allow = structured.get("allow")
        if allow not in ALLOW_STATES:
            _bad("describe.allow is not one of %s" % ", ".join(ALLOW_STATES))
        contracts = structured.get("contracts")
        tools = structured.get("tools")
        limits = structured.get("limits")
        if not isinstance(contracts, dict) or not isinstance(tools, dict) or not isinstance(limits, dict):
            _bad("describe.contracts, tools and limits must be objects")
        sha = structured.get("seat_rules_sha256")
        if sha is not None and not (isinstance(sha, str) and _HEX64.match(sha)):
            _bad("describe.seat_rules_sha256 is neither null nor 64 lower-case hex")
        spec = structured.get("app_specific", {})
        if not isinstance(spec, dict):
            _bad("describe.app_specific is not an object")
        return cls(protocol=protocol, app=app, app_name=_text(structured, "app_name", 1, 64), app_version=_text(structured, "app_version", 1, 64),
                   seat=seat, mode=mode, allow=allow, allow_where=_text(structured, "allow_where", 0, 200),
                   statement_versions=_names(contracts.get("statement"), "contracts.statement", 16),
                   meeting_reads=_names(contracts.get("meeting_reads"), "contracts.meeting_reads", 16),
                   core=_names(tools.get("core"), "tools.core"), app_reads=_names(tools.get("app_reads", []), "tools.app_reads"),
                   seat_rules_sha256=sha,
                   limits={k: _count(limits, k) for k in ("turn_s", "wait_s_max", "kept_turns")}, app_specific=spec, inferred=False)

    @classmethod
    def infer(cls, server_info, tools):
        """1.5's inference for a WireFrameEDA lane with no seat_describe; SeatError("incompatible") when the fingerprint is missing."""
        info = server_info if isinstance(server_info, dict) else {}
        if info.get("name") != "wireframe":
            _bad("this lane is not WireFrameEDA's (serverInfo.name is %r)" % str(info.get("name"))[:40])
        by_name = {t.get("name"): t for t in tools if isinstance(t, dict) and isinstance(t.get("name"), str)} if isinstance(tools, list) else {}

        def props(name):
            schema = by_name.get(name, {}).get("inputSchema")
            p = schema.get("properties") if isinstance(schema, dict) else None
            return p if isinstance(p, dict) else {}

        if not ("mode" in props("ask_penalty") and "job" in props("ask_penalty") and "job" in props("stop") and "is_busy" in by_name):
            _bad("this lane lacks the consult fingerprint (ask_penalty with mode and job, stop with job, is_busy)")
        version = info.get("version")
        version = version[:64] if isinstance(version, str) and version else "unknown"
        return cls(protocol="1.0", app="wfe", app_name="WireFrameEDA", app_version=version, seat="electronics", mode="app", allow="unknown",
                   allow_where="the meeting card in WireFrame's AI panel", statement_versions=["1.4"], meeting_reads=["1.4"],
                   core=[t for t in CORE_TOOLS if t != "seat_describe" and t in by_name],
                   app_reads=[t for t in WFE_APP_READS if t in by_name], seat_rules_sha256=None,
                   limits={"turn_s": 900, "wait_s_max": 120, "kept_turns": 16}, app_specific={}, inferred=True)


def compatible(describe, seat, pinned_statement="1.4"):
    """(ok, why): a lane of the same major version, for this seat, writing the statement version the conductor is pinned to."""
    if describe.major != PROTOCOL_MAJOR:
        return False, "the lane speaks seat protocol %s; this plugin speaks %d.x" % (describe.protocol, PROTOCOL_MAJOR)
    if describe.seat != seat:
        return False, "the lane serves the %s seat, not the %s seat" % (describe.seat, seat)
    if pinned_statement not in describe.statement_versions:
        return False, "the lane writes statement versions %s, not %s" % (", ".join(describe.statement_versions) or "none", pinned_statement)
    for tool in ("ask_penalty", "stop"):
        if tool not in describe.core:
            return False, "the lane does not offer %s" % tool
    return True, ""


def refusal_of(result=None, rpc_error=None):
    """(code, message) when a call was refused, else None. A consult result (its structuredContent has `job`) is a
    turn, never a refusal. Typed first, then -32602, then the legacy sentences (errors only), then `refused`."""
    if isinstance(result, dict):
        sc = result.get("structuredContent")
        sc = sc if isinstance(sc, dict) else {}
        if "job" in sc:
            return None
        typed = sc.get("refusal")
        if isinstance(typed, dict) and isinstance(typed.get("code"), str):
            return _typed(typed)
        if result.get("isError") is not True:
            return None
        text = _result_text(result)
        return _legacy(text) or ("refused", text[:300])
    if isinstance(rpc_error, dict):
        data = rpc_error.get("data")
        typed = data.get("refusal") if isinstance(data, dict) else None
        if isinstance(typed, dict) and isinstance(typed.get("code"), str):
            return _typed(typed)
        message = str(rpc_error.get("message", ""))[:300]
        if rpc_error.get("code") == -32602:
            return "bad_arguments", message
        found = _legacy(message)
        return (found[0], message) if found else None
    return None


def _typed(t):
    code = t["code"] if t["code"] in APP_REFUSALS else "refused"
    return code, str(t.get("message", ""))[:300]


def _legacy(text):
    low = text.lower()
    for needle, code in LEGACY_TEXT:
        if needle in low:
            return code, text[:300]
    return None


def _result_text(result):
    blocks = result.get("content")
    if not isinstance(blocks, list):
        return ""
    return "\n".join(b["text"] for b in blocks if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
