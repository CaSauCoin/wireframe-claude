#!/usr/bin/env python3
"""A stand-in for a seat lane (seat protocol 1.0), WFS's or WireFrameEDA's. Test use only.

  as a program on stdio (WFS's binding):   fake_seat.py --app wfs --dir DIR [--script JSON]
  in a test, on an AF_UNIX socket:         FakeSeat(path, app="wfe", directory=DIR, script={...})
  as a program on a socket:                fake_seat.py --app wfe --dir DIR --socket PATH [--script JSON]

Jobs, the Allow and the request log live in DIR (a stdio lane is a new process for each call). The Allow is
`allowed` once the file DIR/allow exists (script `pending`), or `declined` (script `declined`).
Like the real lanes it sends typed refusals in structuredContent.refusal (the codes of seat protocol 1.11 that a
call can meet: needs_allow, declined, not_offered, not_consult, stop_needs_job, no_such_job, seat_busy, meeting_not_open, seat_unavailable),
seat_describe before the Allow, design_status with a revision, design_revision on every turn and statement_problems when scripted, and, on a socket,
a second connection's lane_held in the JSON-RPC error's data.refusal.
Script knobs: no_meeting (a start is refused meeting_not_open), unavailable (a start is refused seat_unavailable), problems (statement_problems of a done turn), polls=N (running for N polls), changed, quota, hang (runs until stop), pending, declined, one_client
(socket: a second connection gets an id-less refusal), no_describe (an old WireFrameEDA lane), legacy_text (sentences, no
typed refusals), busy (a start is refused seat_busy), table (the class table it serves), table_sha (a hash to state instead of the table's), delay (seconds each call takes), tick (seconds a poll of a running turn waits, 0.1), version (serverInfo.version), describe (keys overriding the describe).
DIR/requests.jsonl logs every tools/call; a socket FakeSeat counts .max_open, the most connections open at once."""
import argparse
import fcntl
import hashlib
import json
import os
import socket
import sys
import threading
import time

CORE = ["seat_describe", "ask_penalty", "stop", "is_busy", "design_status", "read_design", "read_guide"]
SENTENCES = {
    "needs_allow": "WireFrame is waiting for the person to allow the design meeting: they press Allow on the meeting card. Nothing was run and no call was counted.",
    "declined": "The person declined the design meeting. Nothing was run and no call was counted.",
    "lane_held": "another design meeting is already connected to this WireFrame",
    "not_offered": "%s is not a tool this connection offers",
    "seat_busy": "A consult turn (job 9) is still running; poll it with ask_penalty {job: 9} or stop it.",
    "no_such_job": "there is no consult turn with that job id",
    "not_consult": "this connection asks consult turns only: give mode \"consult\"",
    "stop_needs_job": "stop names the consult turn to stop: give the job",
    "meeting_not_open": "no design meeting is open in this design: open one with meeting.start before asking the seat",
    "seat_unavailable": "the seat cannot take a consult turn now",
}
TABLE = "meeting.agenda meeting_records\nquery read\nsketch.create change\n"
SCHEMAS = {"ask_penalty": {"task": {}, "mode": {}, "meeting": {}, "wait_s": {}, "job": {}}, "stop": {"job": {}}}


class Seat:
    def __init__(self, app, directory, script=None):
        self.app, self.dir, self.script = app, directory, script or {}
        os.makedirs(directory, exist_ok=True)

    # -- state shared between calls and processes
    def _store(self, change=None):
        path = os.path.join(self.dir, "jobs.json")
        with open(os.path.join(self.dir, "jobs.lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with open(path) as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {"n": 0, "jobs": {}}
            if change:
                change(data)
                with open(path, "w") as f:
                    json.dump(data, f)
            return data

    def allow(self):
        if self.script.get("declined"):
            return "declined"
        if self.script.get("pending") and not os.path.exists(os.path.join(self.dir, "allow")):
            return "pending"
        return "allowed"

    def log(self, entry):
        with open(os.path.join(self.dir, "requests.jsonl"), "a") as f:
            f.write(json.dumps(entry) + "\n")

    # -- messages
    def tool_names(self):
        names = list(CORE)
        if self.script.get("no_describe"):
            names.remove("seat_describe")
        return names + (["command_classes"] if self.app == "wfs" else ["wfe_wfs_link_status", "pipeline_status"])

    def handle(self, msg, conn):
        if "id" not in msg:
            return None
        m, mid = msg.get("method"), msg["id"]
        if m == "initialize":
            conn["client"] = msg["params"]["clientInfo"]["name"]
            name = "wireframeshape" if self.app == "wfs" else "wireframe"
            res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                   "serverInfo": {"name": name, "version": self.script.get("version", "0.42.0")}}
        elif m == "tools/list":
            res = {"tools": [{"name": n, "inputSchema": {"type": "object", "properties": SCHEMAS.get(n, {})}} for n in self.tool_names()]}
        elif m == "tools/call":
            p = msg["params"]
            self.log({"client": conn.get("client"), "tool": p["name"], "args": p.get("arguments", {}), "conn": conn.get("n")})
            time.sleep(self.script.get("delay", 0))
            res = self.call(p["name"], p.get("arguments") or {})
        else:
            res = {}
        return {"jsonrpc": "2.0", "id": mid, "result": res}

    def refuse(self, code, *fmt):
        text = SENTENCES[code] % fmt if fmt else SENTENCES[code]
        r = {"content": [{"type": "text", "text": text}], "isError": True}
        if not self.script.get("legacy_text"):
            r["structuredContent"] = {"refusal": {"code": code, "message": text, "ran": False, "counted": False}}
        return r

    def ok(self, text, sc=None):
        r = {"content": [{"type": "text", "text": text}]}
        if sc is not None:
            r["structuredContent"] = sc
        return r

    def table(self):
        return self.script.get("table", TABLE)

    def describe(self):
        wfs = self.app == "wfs"
        d = {"protocol": "1.0", "app": self.app, "app_name": "WireFrameShape" if wfs else "WireFrameEDA", "app_version": self.script.get("version", "0.42.0"),
             "seat": "mechanics" if wfs else "electronics", "mode": "app", "allow": self.allow(),
             "allow_where": "the meeting card in WireFrameShape's Penalty panel" if wfs else "the meeting card in WireFrame's AI panel", "contracts": {"statement": ["1.4"], "meeting_reads": ["1.4"]},
             "tools": {"core": list(CORE), "app_reads": ["command_classes"] if wfs else ["wfe_wfs_link_status", "pipeline_status"]},
             "seat_rules_sha256": "a" * 64, "limits": {"turn_s": 900, "wait_s_max": 120, "kept_turns": 16},
             "app_specific": {"command_classes_sha256": hashlib.sha256(self.table().encode()).hexdigest(), "command_count": 3, "chair_calls": [], "lane_scopes": ["read_project", "inspect_geometry"]} if wfs else {}}
        d.update(self.script.get("describe", {}))
        return d

    def call(self, tool, args):
        wfs = self.app == "wfs"
        if tool not in self.tool_names():
            return self.refuse("not_offered", tool)
        before = tool == "seat_describe" or (tool == "command_classes" and wfs)    # both lanes answer seat_describe before the Allow
        state = self.allow()
        if not before and state != "allowed":
            return self.refuse("declined" if state == "declined" else "needs_allow")
        if tool == "seat_describe":
            return self.ok("%s seat protocol 1.0." % self.app, self.describe())
        if tool == "command_classes":
            t = self.table()
            sha = self.script.get("table_sha") or hashlib.sha256(t.encode()).hexdigest()
            return self.ok("%d commands, sha256 %s" % (t.count("\n"), sha), {"sha256": sha, "count": t.count("\n"), "table": t})
        if tool == "is_busy":
            return self.ok("working" if self.script.get("hang") else "idle", {"busy": False, "job": None, "consult": False})
        if tool == "design_status":
            return self.ok("design_status", {"document_id": "doc-1", "revision": "7", "saved": True, "open_designs": 1} if wfs else {"revision": "7", "tool": tool})
        if tool in ("read_design", "read_guide", "wfe_wfs_link_status", "pipeline_status"):
            return self.ok("%s" % tool, {"revision": "7", "tool": tool})
        if tool == "stop":
            return self.stop(args)
        return self.ask(args)

    def stop(self, args):
        job = args.get("job")
        if not isinstance(job, int) or isinstance(job, bool) or job < 1:     # none, null, 0 or text: the typed refusal, never a schema error
            return self.refuse("stop_needs_job")

        def change(d):
            j = d["jobs"].get(str(job))
            if j:
                j["stopped"] = True
        known = str(job) in self._store()["jobs"]
        if known:
            self._store(change)
        return self.ok("Asked consult turn %d to stop." % job, {"job": job, "stopping": known})

    def ask(self, args):
        if "job" in args and "task" not in args:
            if str(args["job"]) not in self._store()["jobs"]:
                return self.refuse("no_such_job")
            return self.result(args["job"], args.get("wait_s") or 0)
        if args.get("mode") != "consult":
            return self.refuse("not_consult")
        if self.script.get("no_meeting") and self.app == "wfs":
            return self.refuse("meeting_not_open")
        if self.script.get("unavailable"):
            return self.refuse("seat_unavailable")
        if self.script.get("busy"):
            return self.refuse("seat_busy")
        made = []

        def change(d):
            d["n"] += 1
            d["jobs"][str(d["n"])] = {"polls": 0, "stopped": False, "meeting": args.get("meeting")}
            made.append(d["n"])
        self._store(change)
        return self.result(made[0], args.get("wait_s") or 0)

    def result(self, job, wait_s=0):
        def change(d):
            d["jobs"][str(job)]["polls"] += 1
        data = self._store(change)
        j = data["jobs"][str(job)]
        s = self.script
        meeting = j["meeting"] if isinstance(j["meeting"], dict) else {}
        sc = {"job": job, "status": "running", "mode": "consult", "meeting": meeting, "seconds": 0.1, "changed": "nothing",
              "usage": {"models": ["fake-model"], "tool_calls": [], "quota": {"exhausted": False}}}
        sc["design_revision"] = "rev-1" if self.app == "wfs" else "7"
        if j["stopped"]:
            sc.update(status="stopped", statement=None, error="stopped on request")
            return self.ok("The consult turn ended without an answer: stopped on request", sc)
        if s.get("hang") or j["polls"] <= s.get("polls", 0):
            time.sleep(min(wait_s, s.get("tick", 0.1)))    # a poll waits for the turn a little, as an app's does
            return self.ok("Consult turn %d is still running (0.1 s). Poll it with ask_penalty {job: %d, wait_s}; stop it with stop {job: %d}." % (job, job, job), sc)
        source = "engine" if self.app == "wfs" else "tool"
        seat = "mechanics" if self.app == "wfs" else "electronics"
        items = [{"item": i, "requirements": ["r"], "numbers": [{"what": "w", "value": 1.0, "unit": "mm", "source": source,
                  "call": {"tool": "measure", "id": "c1"}}], "not_measured": []} for i in (meeting.get("items") or ["A1"])]
        sc.update(status="done", statement={"schema_version": "1.4", "seat": seat, "items": items, "changed": "nothing"})
        sc["usage"] = {"models": ["fake-model"], "tokens": {"in": 1000, "cache_read": 10, "cache_write": 0, "out": 200},
                       "tool_calls": [{"tool": "measure", "id": "c1", "failed": False}], "quota": {"exhausted": bool(s.get("quota"))}}
        if s.get("changed"):
            sc["changed"] = "a body was added"
        if s.get("problems"):
            sc["statement_problems"] = list(s["problems"])
        return self.ok("ITEM A1 ... Changed: nothing.", sc)


def serve_lines(seat, reader, writer, conn):
    for line in reader:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        out = seat.handle(msg, conn)
        if out is not None:
            writer.write((json.dumps(out) + "\n").encode())
            writer.flush()


class FakeSeat:
    """The socket binding, in a test's own process."""

    def __init__(self, path, app="wfe", directory=None, script=None):
        self.path = path
        self.seat = Seat(app, directory or os.path.dirname(path), script)
        self.open_now = 0
        self.max_open = 0
        self.total = 0
        self.lock = threading.Lock()
        self.conns = set()           # the accepted sockets still open, so close() can end their threads
        self.threads = []            # the accept thread and every serve thread, so close() can wait for them
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if os.path.exists(path):
            os.unlink(path)
        self.srv.bind(path)
        self.srv.listen(8)
        self.srv.settimeout(0.05)    # the accept loop wakes to see `stopped`: the listener is never closed under a thread
        self.stopped = False
        self._accepter = threading.Thread(target=self._accept, daemon=True)
        self._accepter.start()

    def _accept(self):
        while not self.stopped:
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            c.settimeout(None)
            t = threading.Thread(target=self._serve, args=(c,), daemon=True)
            with self.lock:
                if self.stopped:
                    c.close()
                    return
                self.conns.add(c)
                self.threads.append(t)
                t.start()

    def _serve(self, c):
        f = c.makefile("rwb")
        for _ in range(40):          # the previous client closed a moment ago and its thread has not seen the end yet
            with self.lock:
                if self.open_now <= 0:
                    break
            time.sleep(0.005)
        with self.lock:
            self.open_now += 1
            self.total += 1
            self.max_open = max(self.max_open, self.open_now)
            second = self.seat.script.get("one_client") and self.open_now > 1
            n = self.total
        try:
            if second:
                err = {"code": -32000, "message": SENTENCES["lane_held"]}
                if not self.seat.script.get("legacy_text"):
                    err["data"] = {"refusal": {"code": "lane_held", "message": SENTENCES["lane_held"], "ran": False, "counted": False}}
                f.write((json.dumps({"jsonrpc": "2.0", "id": None, "error": err}) + "\n").encode())
                f.flush()
                return
            serve_lines(self.seat, f, f, {"n": n})
        finally:
            with self.lock:
                self.open_now -= 1
                self.conns.discard(c)
            try:
                f.close()
            except OSError:
                pass
            c.close()

    def requests(self):
        p = os.path.join(self.seat.dir, "requests.jsonl")
        if not os.path.exists(p):
            return []
        with open(p) as f:
            return [json.loads(x) for x in f]

    def close(self):
        """Ends the listener, every connection and every thread of this fake before it returns, so that no thread of it
        outlives the test (and its folder) or meets a descriptor number a later test has been given."""
        with self.lock:
            self.stopped = True
        self._accepter.join(5)
        try:
            self.srv.close()
            os.unlink(self.path)
        except OSError:
            pass
        with self.lock:
            live, threads = list(self.conns), list(self.threads)
        for c in live:
            try:
                c.shutdown(socket.SHUT_RDWR)      # a thread blocked reading its client's next line sees the end
            except OSError:
                pass
        for t in threads:
            t.join(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", choices=("wfs", "wfe"), default="wfs")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--script", default="{}")
    ap.add_argument("--socket")
    ap.add_argument("rest", nargs="*")
    a = ap.parse_args()
    script = json.loads(a.script)
    if a.socket:
        FakeSeat(a.socket, a.app, a.dir, script)
        threading.Event().wait()
    else:
        serve_lines(Seat(a.app, a.dir, script), sys.stdin.buffer, sys.stdout.buffer, {"n": os.getpid()})


if __name__ == "__main__":
    main()
