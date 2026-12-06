"""A stdio MCP server (protocol 2025-06-18): initialize, tools/list, tools/call, ping.
Every bad call answers a tool error or a JSON-RPC error; the server never exits on one."""
import sys
import traceback

from . import jsonio

PROTOCOL = "2025-06-18"
MAX_STR = 200_000


class ToolError(Exception):
    """Raised by a handler: becomes an isError result with this text."""


def check(schema, value, path="arguments", depth=0):
    """A small JSON-schema subset: type, enum, required, properties, additionalProperties:false,
    items, maxLength, minimum, maximum. Returns an error text or None."""
    if depth > 16:
        return "%s is nested too deeply" % path
    t = schema.get("type")
    types = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}
    if t:
        ok = isinstance(value, types[t]) and not (t in ("integer", "number") and isinstance(value, bool))
        if not ok:
            return "%s must be of type %s" % (path, t)
    if "enum" in schema and value not in schema["enum"]:
        return "%s must be one of %s" % (path, ", ".join(map(str, schema["enum"])))
    if isinstance(value, str):
        if len(value) > schema.get("maxLength", MAX_STR):
            return "%s is too long" % path
        if len(value) < schema.get("minLength", 0):
            return "%s is too short" % path
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            return "%s is below %s" % (path, schema["minimum"])
        if "maximum" in schema and value > schema["maximum"]:
            return "%s is above %s" % (path, schema["maximum"])
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for r in schema.get("required", []):
            if r not in value:
                return "%s.%s is required" % (path, r)
        for k, v in value.items():
            if k in props:
                e = check(props[k], v, "%s.%s" % (path, k), depth + 1)
                if e:
                    return e
            elif schema.get("additionalProperties") is False:
                return "%s.%s is not a known argument" % (path, k)
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", 1000):
            return "%s has too many items" % path
        if "items" in schema:
            for i, v in enumerate(value):
                e = check(schema["items"], v, "%s[%d]" % (path, i), depth + 1)
                if e:
                    return e
    return None


class Server:
    def __init__(self, name, version, tools, log=None, instructions=None):
        """tools: {name: {"description", "inputSchema", "annotations", "handler"}}; instructions: the text a
        client shows its model about this server (MCP's initialize result)."""
        self.name, self.version, self.tools = name, version, tools
        self.log = log or (lambda *a: None)
        self.instructions = instructions

    def listing(self):
        return [{"name": n, "description": t["description"], "inputSchema": t["inputSchema"],
                 "annotations": t.get("annotations", {})} for n, t in sorted(self.tools.items())]

    def handle(self, msg):
        """One message in, the reply message (or None for a notification)."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC 2.0 request"}}
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params")
        if not isinstance(method, str):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32600, "message": "no method"}}
        if "id" not in msg:
            return None
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "params must be an object"}}
        if method == "initialize":
            res = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": self.name, "version": self.version}}
            if self.instructions:
                res["instructions"] = self.instructions
        elif method == "ping":
            res = {}
        elif method == "tools/list":
            res = {"tools": self.listing()}
        elif method == "tools/call":
            res = self.call(params.get("name"), params.get("arguments"))
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found: %s" % str(method)[:80]}}
        return {"jsonrpc": "2.0", "id": mid, "result": res}

    def call(self, name, arguments):
        def err(text):
            return {"content": [{"type": "text", "text": text}], "isError": True}
        tool = self.tools.get(name) if isinstance(name, str) else None
        if tool is None:
            return err("unknown tool %r" % (str(name)[:80],))
        if arguments is None:
            arguments = {}
        why = check(tool["inputSchema"], arguments)
        if why:
            return err("bad arguments: " + why)
        try:
            out = tool["handler"](arguments)
        except ToolError as e:
            return err(str(e))
        except Exception as e:  # never exit on a bad call
            self.log("handler crashed", name, repr(e), traceback.format_exc(limit=3))
            return err("internal error in %s: %s" % (name, type(e).__name__))
        text = jsonio.dumps(out)
        return {"content": [{"type": "text", "text": text}], "structuredContent": out if isinstance(out, dict) else {"result": out}}

    def serve(self, stdin=None, stdout=None):
        stdin = stdin or sys.stdin.buffer
        stdout = stdout or sys.stdout.buffer
        while True:
            line = stdin.readline(jsonio.MAX_RAW_BYTES + 2)
            if not line:
                return
            if not line.strip():
                continue
            try:
                msg = jsonio.loads(line.rstrip(b"\n"))
                reply = self.handle(msg)
            except jsonio.Hostile as e:
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)[:200]}}
            except Exception as e:
                self.log("server crashed on a message", repr(e))
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "internal error"}}
            if reply is not None:
                stdout.write((jsonio.dumps(reply) + "\n").encode("utf-8"))
                stdout.flush()
