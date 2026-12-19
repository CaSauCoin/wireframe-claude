"""An MCP client over a child process (stdio) or a Unix socket: initialize, tools/list, tools/call."""
import json
import os
import socket
import subprocess
import threading

from . import jsonio, seat_protocol

PROTOCOL = "2025-06-18"


class McpError(Exception):
    """The peer did not answer, or answered with a JSON-RPC error. `code` is the seat protocol's refusal code
    when the error is one (typed, else read from its sentence), `rpc_code` the JSON-RPC error code."""

    def __init__(self, message="", code=None, rpc_code=None):
        Exception.__init__(self, message)
        self.code = code
        self.rpc_code = rpc_code


class McpTimeout(McpError):
    pass


class McpClient:
    def __init__(self, name, allowed_tools=None):
        self.name = name
        self.allowed = None if allowed_tools is None else frozenset(allowed_tools)
        self._r = None
        self._w = None
        self._next = 0
        self._lock = threading.Lock()
        self.proc = None
        self.sock = None
        self.info = {}

    # -- connecting
    def start_process(self, argv, env=None, timeout=30):
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
        except OSError as e:
            raise McpError("cannot start %s: %s" % (argv[0], e))
        self._r = jsonio.LineReader(self.proc.stdout.fileno())
        self._w = self.proc.stdin.fileno()
        self._handshake_or_close(timeout)

    def connect_socket(self, path, timeout=10):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(path)
        except OSError as e:
            s.close()
            raise McpError("cannot reach %s: %s" % (path, e))
        s.settimeout(None)
        self.sock = s
        self._r = jsonio.LineReader(s.fileno())
        self._w = s.fileno()
        self._handshake_or_close(timeout)

    def _handshake_or_close(self, timeout):
        """A connection whose handshake fails is released here: the caller never got a client to close."""
        try:
            self._handshake(timeout)
        except BaseException:
            self.close()
            raise

    def _handshake(self, timeout):
        res = self._request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                           "clientInfo": {"name": self.name, "version": "0.1.0"}}, timeout)
        self.info = res if isinstance(res, dict) else {}
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    # -- plumbing
    def _send(self, msg):
        data = (jsonio.dumps(msg) + "\n").encode("utf-8")
        try:
            view = memoryview(data)
            while view:
                n = os.write(self._w, view)
                view = view[n:]
        except OSError as e:
            raise McpError("write failed: %s" % e)

    def _request(self, method, params, timeout):
        with self._lock:
            self._next += 1
            rid = self._next
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            import time
            end = time.monotonic() + timeout
            while True:
                left = end - time.monotonic()
                if left <= 0:
                    raise McpTimeout("no answer to %s in %ss" % (method, timeout))
                try:
                    line = self._r.readline(left)
                except EOFError:
                    raise McpError("the peer closed the connection")
                except OSError as e:
                    raise McpError("read failed: %s" % e)
                except jsonio.Hostile as e:
                    raise McpError("bad frame: %s" % e)
                if line is None:
                    raise McpTimeout("no answer to %s in %ss" % (method, timeout))
                if not line.strip():
                    continue
                try:
                    msg = jsonio.loads(line)
                except jsonio.Hostile as e:
                    raise McpError("bad frame: %s" % e)
                if isinstance(msg, dict) and msg.get("id") is None and "method" not in msg and "error" in msg:
                    # an id-less error line: WireFrameEDA's refusal of a second meeting client reads like this
                    err = msg["error"] if isinstance(msg["error"], dict) else {"message": msg["error"]}
                    found = seat_protocol.refusal_of(rpc_error=err)
                    raise McpError("the peer refused: %s" % str(err.get("message", err))[:300], found[0] if found else None, err.get("code"))
                if not isinstance(msg, dict) or msg.get("id") != rid:
                    continue  # a notification, or a stale answer
                if "error" in msg:
                    err = msg["error"] if isinstance(msg["error"], dict) else {}
                    found = seat_protocol.refusal_of(rpc_error=err)
                    raise McpError("%s: %s" % (method, str(err.get("message", "error"))[:300]), found[0] if found else None, err.get("code"))
                return msg.get("result")

    # -- the three calls
    def list_tools(self, timeout=30):
        res = self._request("tools/list", {}, timeout)
        return res.get("tools", []) if isinstance(res, dict) else []

    def call(self, tool, arguments=None, timeout=60):
        """The tool result object ({content, isError, structuredContent})."""
        if self.allowed is not None and tool not in self.allowed:
            raise McpError("tool %r is not on this connection's allow list" % tool)
        res = self._request("tools/call", {"name": tool, "arguments": arguments or {}}, timeout)
        if not isinstance(res, dict):
            raise McpError("tools/call returned no object")
        return res

    def close(self):
        for closer in (lambda: self.sock and self.sock.close(),
                       lambda: self.proc and self.proc.stdin.close(),
                       lambda: self.proc and self.proc.terminate(),
                       lambda: self.proc and self.proc.stdout.close()):
            try:
                closer()
            except Exception:
                pass
        if self.proc:
            try:
                self.proc.wait(timeout=5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = self.sock = None


def result_text(result):
    """The text of a tool result's content blocks."""
    blocks = result.get("content") if isinstance(result, dict) else None
    if not isinstance(blocks, list):
        return ""
    return "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))


def result_json(result):
    """structuredContent, else the content text parsed as JSON, else None."""
    if isinstance(result, dict) and isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    try:
        v = jsonio.loads(result_text(result))
    except jsonio.Hostile:
        return None
    return v if isinstance(v, dict) else None
