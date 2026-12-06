"""Hostile-input JSON helpers: depth-checked parsing and newline-delimited framing with timeouts."""
import json
import select
import time

from . import MAX_JSON_DEPTH, MAX_RAW_BYTES


class Hostile(ValueError):
    """Input that is too big, too deep or not JSON."""


def depth_ok(text, limit=MAX_JSON_DEPTH):
    """True when the brackets of `text` nest at most `limit` deep (strings skipped, no recursion)."""
    depth = 0
    in_str = False
    esc = False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
            if depth > limit:
                return False
        elif ch in "}]":
            depth -= 1
    return True


def loads(text):
    if isinstance(text, (bytes, bytearray)):
        if len(text) > MAX_RAW_BYTES:
            raise Hostile("input too large")
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError as e:
            raise Hostile("not UTF-8: %s" % e)
    if len(text) > MAX_RAW_BYTES:
        raise Hostile("input too large")
    if not depth_ok(text):
        raise Hostile("JSON nested deeper than %d" % MAX_JSON_DEPTH)
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as e:
        raise Hostile("not JSON: %s" % e)


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


class LineReader:
    """Reads newline-delimited messages from a file descriptor with a deadline."""

    def __init__(self, fd, limit=MAX_RAW_BYTES):
        self.fd = fd
        self.buf = b""
        self.limit = limit
        self.eof = False

    def readline(self, timeout=None):
        """One line (bytes, no newline), None on timeout; raises EOFError at end of stream."""
        import os

        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            at = self.buf.find(b"\n")
            if at >= 0:
                line, self.buf = self.buf[:at], self.buf[at + 1:]
                return line
            if len(self.buf) > self.limit:
                self.buf = b""
                raise Hostile("line longer than %d bytes" % self.limit)
            if self.eof:
                if self.buf:
                    line, self.buf = self.buf, b""
                    return line
                raise EOFError("stream ended")
            wait = None if deadline is None else max(0.0, deadline - time.monotonic())
            ready, _, _ = select.select([self.fd], [], [], wait)
            if not ready:
                return None
            chunk = os.read(self.fd, 65536)
            if not chunk:
                self.eof = True
            else:
                self.buf += chunk
