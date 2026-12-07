#!/usr/bin/env python3
"""A stand-in for `wfs-mcp-server`, WFS's MCP bridge: with flags only it is the PM's and the recorder's server (a scripted
meeting and a record of every call; FAKE_DIR is where it logs: argv-<pid>.json, calls.jsonl, turns.jsonl); with
`--meeting-lane --connect ...` it is WFS's seat lane (tests/fakes/fake_seat.py on stdio; FAKE_SEAT_WFS is its script as JSON, its jobs and log live in FAKE_DIR/seat-wfs).
Like the real bridge it exits with code 2 on anything that is not a flag, such as a leading `mcp` or `seat`.
Only `mcp --headless` (the development CLI's dry-run server, which the conductor's dry-run tests use) is accepted as a leading word. Test use only."""
import json
import os
import sys

D = os.environ.get("FAKE_DIR")
if not D or not os.path.isdir(D):
    # never default to the working directory: a fake started outside its test would litter the repository
    sys.stderr.write("fake_wfs_mcp: FAKE_DIR is not set to an existing folder; refusing to run\n")
    sys.exit(2)
ITEMS = os.environ.get("FAKE_ITEMS", "P1-W,SNS-L").split(",")
ABSENT = os.environ.get("FAKE_ABSENT", "")
client = {}


def log(name, obj):
    with open(os.path.join(D, name), "a") as f:
        f.write(json.dumps(obj) + "\n")


def turns():
    p = os.path.join(D, "turns.jsonl")
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def meeting():
    return {"state": os.environ.get("FAKE_STATE", "open"), "meeting_id": "m1", "next_turn": len(turns()) + 1, "turns": len(turns()),
            "items": [{"id": i, "state": "open", "question": "q"} for i in ITEMS],
            "seats": [{"seat": "mechanics", "state": "absent" if ABSENT == "mechanics" else "present"},
                      {"seat": "electronics", "state": "absent" if ABSENT == "electronics" else "present"}]}


def call(name, args):
    log("calls.jsonl", {"pid": os.getpid(), "tool": name, "args": args, "client": client.get("name")})
    if name == "version":
        return {"mode": os.environ.get("FAKE_MODE", "app"), "version": "0.0.1", "commit": "fake"}
    if name in ("execute", "query"):
        cmd, params = args.get("command"), args.get("params", {})
        if cmd == "meeting.agenda":
            return meeting()
        if cmd == "meeting.turn":
            log("turns.jsonl", params)
            n = len(turns())
            return {"turn": {"n": n, "status": params.get("status", "done"), "problems": [], "path": "meeting/m1/turns/%d.json" % n}}
        if cmd == "actions.list":
            return {"entries": [{"seq": 7, "command": "tolerance.stack_up"}, {"seq": 8, "command": "inspect.measure"}]}
        return {"ok": True, "command": cmd}
    return {"unknown": name}


def main_seat():
    import fake_seat
    log("clients.jsonl", {"pid": os.getpid(), "client": {"name": "seat-lane"}, "argv": sys.argv})
    script = json.loads(os.environ.get("FAKE_SEAT_WFS", "{}"))
    fake_seat.serve_lines(fake_seat.Seat("wfs", os.path.join(D, "seat-wfs"), script), sys.stdin.buffer, sys.stdout.buffer, {"n": os.getpid()})


def main():
    dev_cli = sys.argv[1:3] == ["mcp", "--headless"]       # the development CLI's dry-run server, the only use of `mcp`
    if sys.argv[1:2] and not sys.argv[1].startswith("--") and not dev_cli:
        sys.stderr.write("fake_wfs_mcp: unexpected argument %r (the bridge takes flags only)\n" % sys.argv[1])
        sys.exit(2)
    if "--meeting-lane" in sys.argv:
        return main_seat()
    with open(os.path.join(D, "argv-%d.json" % os.getpid()), "w") as f:
        json.dump(sys.argv, f)
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if "id" not in m:
            continue
        meth, mid = m.get("method"), m["id"]
        if meth == "initialize":
            client.update(m["params"]["clientInfo"])
            log("clients.jsonl", {"pid": os.getpid(), "client": client, "argv": sys.argv})
            res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake-wfs", "version": "0"}}
        elif meth == "tools/call":
            p = m["params"]
            out = call(p["name"], p.get("arguments", {}))
            if out == "REFUSED":
                res = {"content": [{"type": "text", "text": "refused: outside this server's scope"}], "isError": True}
            else:
                res = {"content": [{"type": "text", "text": json.dumps(out)}]}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
