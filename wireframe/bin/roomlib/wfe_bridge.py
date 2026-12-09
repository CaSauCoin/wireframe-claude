"""The plugin's `wfe` server: Claude's stdio to WireFrameEDA's MCP socket.

WireFrameEDA serves MCP itself, on a local socket (<runtime dir>/wireframe/mcp.sock). This bridge pumps lines
between that socket and Claude's stdio, as WireFrameEDA's own wf-mcp-server does, and adds the one thing that
program cannot do: wait for the app. Claude starts a plugin's servers when it starts, often before WireFrameEDA
is open. Instead of a server with no tools for the rest of the session, the bridge answers the handshake itself,
offers no tools, says how to open the app, and keeps looking for the socket. When the app comes up it introduces
Claude to it (with the `initialize` Claude sent) and tells Claude that the tool list changed. When the app quits
it answers each request still waiting and goes back to waiting.

Every line is forwarded unchanged. The bridge reads only a message's `id` and `method`, to know which requests
still wait for an answer: what the app offers, refuses and counts is the app's. POSIX only (AF_UNIX and select
on stdin); on Windows room-server runs WireFrameEDA's own wf-mcp-server instead."""
import json
import os
import select
import socket
import sys
import time

from . import mcp_server

RETRY_S = 2.0
INIT_TIMEOUT_S = 15.0
DRAIN_S = 30.0
MAX_LINE = 256 * 1024 * 1024
LIST_CHANGED = {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}


def not_running(path):
    where = ("at %s" % path) if path else "(no runtime directory or HOME to look in)"
    return ("WireFrameEDA is not running: there is no MCP socket %s. Start WireFrameEDA and open a project; "
            "its tools appear here when it is up, with no restart." % where)


def _key(mid):
    return json.dumps(mid, sort_keys=True)


def _parse(line):
    try:
        msg = json.loads(line)
    except (ValueError, RecursionError, UnicodeDecodeError):
        return None
    return msg if isinstance(msg, dict) else None


class Bridge:
    def __init__(self, path, version, stdin_fd=None, stdout=None, log=None, retry_s=RETRY_S, clock=time.monotonic):
        self.path, self.version = path, version
        self.inp = sys.stdin.fileno() if stdin_fd is None else stdin_fd
        self.out = stdout or sys.stdout.buffer
        self.log = log or (lambda *a: None)
        self.retry_s, self.clock = retry_s, clock
        self.sock = None
        self.client_init = None      # the params of Claude's initialize, sent again to an app that comes up later
        self.client_ready = False    # Claude sent notifications/initialized
        self.pending = {}            # requests forwarded to the app that it has not answered: key(id) -> (id, method)
        self.inbuf = b""
        self.sockbuf = b""
        self.next_try = 0.0
        self.serial = 0

    # -- the two ends
    def emit(self, msg):
        self.out.write((json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        self.out.flush()

    def emit_line(self, line):
        self.out.write(line + b"\n")
        self.out.flush()

    def connect(self):
        if not self.path or not hasattr(socket, "AF_UNIX"):
            return None
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.settimeout(2.0)
            s.connect(self.path)
            s.settimeout(None)
        except OSError:
            s.close()
            return None
        return s

    # -- waiting for the app
    def answer_alone(self, msg):
        """A request while no app is connected: the handshake, an empty tool list, a tool error that says why."""
        mid, method = msg.get("id"), msg.get("method")
        if method == "initialize":
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            asked = params.get("protocolVersion")
            res = {"protocolVersion": asked if isinstance(asked, str) and asked else mcp_server.PROTOCOL,
                   "capabilities": {"tools": {"listChanged": True}},
                   "serverInfo": {"name": "wireframe-eda-bridge", "version": self.version},
                   "instructions": not_running(self.path)}
        elif method == "ping":
            res = {}
        elif method == "tools/list":
            res = {"tools": []}
        elif method == "tools/call":
            res = {"content": [{"type": "text", "text": not_running(self.path)}], "isError": True}
        else:
            self.emit({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found while WireFrameEDA is not running: %s" % str(method)[:80]}})
            return
        self.emit({"jsonrpc": "2.0", "id": mid, "result": res})

    def introduce(self, s):
        """Send Claude's initialize to an app that came up after Claude did; True when it answered."""
        self.serial += 1
        rid = "wireframe-bridge-init-%d" % self.serial
        req = {"jsonrpc": "2.0", "id": rid, "method": "initialize", "params": self.client_init or {}}
        buf = b""
        deadline = self.clock() + INIT_TIMEOUT_S
        try:
            s.sendall((json.dumps(req) + "\n").encode("utf-8"))
            while self.clock() < deadline:
                r, _, _ = select.select([s], [], [], max(0.0, deadline - self.clock()))
                if not r:
                    break
                chunk = s.recv(65536)
                if not chunk:
                    return False
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    msg = _parse(line)
                    if msg and msg.get("id") == rid and "method" not in msg:
                        if "result" not in msg:
                            self.log("WireFrameEDA refused the handshake:", line[:300])
                            return False
                        s.sendall(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
                        self.sockbuf = buf
                        return True
        except OSError as e:
            self.log("handshake failed:", e)
        return False

    def try_app(self, late):
        """Connect when the app is up. `late`: Claude was answered alone, so the app needs the handshake again."""
        self.next_try = self.clock() + self.retry_s
        s = self.connect()
        if s is None:
            return False
        if late and not self.introduce(s):
            s.close()
            return False
        self.sock = s
        self.log("connected to WireFrameEDA at", self.path)
        if late:
            self.emit(LIST_CHANGED)
        while b"\n" in self.sockbuf:          # anything the app sent right after its handshake
            line, self.sockbuf = self.sockbuf.split(b"\n", 1)
            if line.strip():
                self.from_app(line)
        return True

    def lost_app(self):
        """The app closed: answer what still waited, tell Claude its tools went, and wait again."""
        try:
            self.sock.close()
        except OSError:
            pass
        self.sock, self.sockbuf = None, b""
        why = "WireFrameEDA closed before it answered. Start it again and open the project; then retry."
        for mid, method in list(self.pending.values()):
            if method == "tools/call":
                self.emit({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": why}], "isError": True}})
            else:
                self.emit({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": why}})
        self.pending.clear()
        self.next_try = self.clock() + self.retry_s
        self.log("WireFrameEDA went away; waiting for it")
        if self.client_ready:
            self.emit(LIST_CHANGED)

    # -- lines
    def from_client(self, line):
        msg = _parse(line)
        method = msg.get("method") if msg else None
        if msg and method == "initialize" and "id" in msg:
            self.client_init = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            if self.sock is None:
                self.try_app(late=False)
        if msg and method == "notifications/initialized":
            self.client_ready = True
        if self.sock is None and msg and "id" in msg and method in ("tools/list", "tools/call") and self.client_ready:
            self.try_app(late=True)
        if self.sock is not None:
            if msg and "id" in msg and isinstance(method, str):
                self.pending[_key(msg["id"])] = (msg["id"], method)
            try:
                self.sock.sendall(line + b"\n")
                return
            except OSError:
                if msg and "id" in msg:
                    self.pending.pop(_key(msg["id"]), None)
                self.lost_app()
        if msg is None:
            self.emit({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}})
        elif "id" in msg and isinstance(method, str):
            self.answer_alone(msg)
        # a notification, or Claude's answer to a request the app made before it went: nobody to give it to

    def from_app(self, line):
        msg = _parse(line)
        if msg and "id" in msg and "method" not in msg:
            self.pending.pop(_key(msg["id"]), None)
        self.emit_line(line)

    # -- the loop
    def run(self):
        stdin_open = True
        drain_until = None
        while True:
            fds = [self.inp] if stdin_open else []
            if self.sock is not None:
                fds.append(self.sock)
            if not stdin_open and (self.sock is None or self.clock() > drain_until):
                return 0
            timeout = None
            if self.sock is None and stdin_open and self.client_ready:
                timeout = max(0.0, self.next_try - self.clock())
            elif not stdin_open:
                timeout = max(0.0, drain_until - self.clock())
            r, _, _ = select.select(fds, [], [], timeout)
            if self.inp in r:
                chunk = os.read(self.inp, 65536)
                if not chunk:
                    stdin_open = False
                    drain_until = self.clock() + DRAIN_S
                    if self.sock is not None:
                        try:
                            self.sock.shutdown(socket.SHUT_WR)   # the app finishes what it was asked, then closes
                        except OSError:
                            pass
                else:
                    self.inbuf += chunk
                    if len(self.inbuf) > MAX_LINE:
                        self.log("a line from Claude is too long; closing")
                        return 1
                    while b"\n" in self.inbuf:
                        line, self.inbuf = self.inbuf.split(b"\n", 1)
                        if line.strip():
                            self.from_client(line.rstrip(b"\r"))
            if self.sock is not None and self.sock in r:
                try:
                    chunk = self.sock.recv(1 << 20)
                except OSError:
                    chunk = b""
                if not chunk:
                    if stdin_open:
                        self.lost_app()
                    else:
                        return 0
                else:
                    self.sockbuf += chunk
                    if len(self.sockbuf) > MAX_LINE:
                        self.log("a line from WireFrameEDA is too long; dropping the connection")
                        self.lost_app()
                        continue
                    while self.sock is not None and b"\n" in self.sockbuf:
                        line, self.sockbuf = self.sockbuf.split(b"\n", 1)
                        if line.strip():
                            self.from_app(line)
            if self.sock is None and stdin_open and self.client_ready and self.clock() >= self.next_try:
                self.try_app(late=True)


def serve(path, version, log=None):
    return Bridge(path, version, log=log).run()
