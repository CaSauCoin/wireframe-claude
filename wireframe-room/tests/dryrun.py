#!/usr/bin/env python3
"""The dry run: the whole meeting path with no model.

The real WFS engine (`wireframeshape-cli mcp --headless`) writes the records, with every contract check.
The seats are labelled stand-ins built from the small invented fixtures of the SK-1 sensor box (tests/fixtures/dryrun). The PM is a script that
plays the calls the skill prescribes, and every PM call first goes through the real PreToolUse hook (and
PostToolUse after it). The chair is played by this test with a second headless session started with the
chair flag: that flag lives here and nowhere in the plugin. Everything is under one scratch folder with an
isolated HOME; nothing of the person's is read or written.

    WFS_REPO=<the WireFrameShape checkout, for docs/contracts and labs/> WFS_CLI=<wireframeshape-cli> python3 tests/dryrun.py [--keep]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import common  # noqa: F401  (sets sys.path)
from roomlib import config, jsonio, ledger, mcp_client

PLUGIN = common.PLUGIN
REPO = os.environ.get("WFS_REPO", "")
CLI = os.environ.get("WFS_CLI", "")
CONTRACTS = os.path.join(REPO, "docs", "contracts") if REPO else ""
FIX = os.path.join(common.FIXTURES, "dryrun")
W = "mcp__plugin_wireframe-room_wfs__"
R = "mcp__plugin_wireframe-room_room__"
ITEMS = ["SK-Q6", "SK-Q7"]
PO_WORDS = {"SK-Q6": "Chọn SK-Q6-1, vì tường P1 đủ dày", "SK-Q7": "Hoãn SK-Q7 đến cuộc họp sau"}


class Fail(AssertionError):
    pass


def need(cond, what):
    if not cond:
        raise Fail(what)
    print("  ok:", what)


class Run:
    def __init__(self, tmp, cli):
        self.tmp, self.cli = tmp, cli
        self.home = os.path.join(tmp, "home")
        for d in ("", ".local/share", ".config", ".cache", "run"):
            os.makedirs(os.path.join(self.home, d), exist_ok=True)
        self.env = dict(os.environ, HOME=self.home, XDG_DATA_HOME=self.home + "/.local/share", XDG_CONFIG_HOME=self.home + "/.config",
                        XDG_CACHE_HOME=self.home + "/.cache", XDG_RUNTIME_DIR=self.home + "/run", WIREFRAMESHAPE_NO_SIGN_IN="1")
        self.ex = os.path.join(tmp, "exchange")
        self.room = os.path.join(tmp, "room")
        os.makedirs(os.path.join(self.ex, "meeting"))
        os.makedirs(os.path.join(self.ex, "brief", "sk1-main"))
        shutil.copy(os.path.join(FIX, "brief-sk1-main-b1.json"), os.path.join(self.ex, "brief", "sk1-main", "B1.json"))
        self.denied_log = []

    # ---- setup
    def write_room(self):
        from roomlib import init
        init.init(self.room, self.ex, config.DEFAULT_SERVER, 7878, ["sk1-main"], "SK-1 sensor box (dry run)", "vi", dryrun=True, wfs_cli=self.cli)
        os.makedirs(os.path.join(self.room, "standins"))
        mech = json.load(open(os.path.join(FIX, "statement-mechanics.json")))
        elec = json.load(open(os.path.join(FIX, "statement-electronics.json")))
        names = []
        for st in (mech,):
            for it in st["items"]:
                for n in it.get("numbers", []):
                    t = (n.get("call") or {}).get("tool")
                    if t and t not in names:
                        names.append(t)
        calls = [{"tool": t} for t in names]
        json.dump({"answer": "Stand-in for the mechanics seat (dry run).", "statement": mech, "tool_calls": calls}, open(os.path.join(self.room, "standins", "mechanics.json"), "w"))
        json.dump({"answer": "Stand-in for the electronics seat (dry run).", "statement": elec, "tool_calls": []}, open(os.path.join(self.room, "standins", "electronics.json"), "w"))

    def spawn(self, argv):
        c = mcp_client.McpClient("dryrun")
        c.start_process(argv, env=self.env)
        return c

    # ---- the hook, as the app would run it
    def hook(self, event, ev):
        ev = dict(ev, hook_event_name=event, cwd=self.room, session_id="dry", permission_mode="default")
        p = subprocess.run([sys.executable, os.path.join(PLUGIN, "hooks", "room_hook"), event], input=json.dumps(ev).encode(), capture_output=True,
                           timeout=30, env=self.env)
        need(p.returncode == 0, "hook %s exits 0" % event) if p.returncode else None
        return json.loads(p.stdout) if p.stdout.strip() else None

    def pm_call(self, client, server, tool, args, expect_deny=False):
        """One PM call: PreToolUse, then the call, then PostToolUse."""
        name = (W if server == "wfs" else R) + tool
        out = self.hook("PreToolUse", {"tool_name": name, "tool_input": args})
        decision = (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")
        if decision == "deny":
            if not expect_deny:
                raise Fail("the guard denied a call the skill prescribes: %s %s: %s" % (tool, json.dumps(args)[:200], out["hookSpecificOutput"]["permissionDecisionReason"]))
            self.denied_log.append((tool, out["hookSpecificOutput"]["permissionDecisionReason"]))
            return None
        if expect_deny:
            raise Fail("the guard let through a call it must deny: %s %s" % (tool, json.dumps(args)[:200]))
        res = client.call(tool, args, 180)
        self.hook("PostToolUse", {"tool_name": name, "tool_input": args, "tool_response": res})
        return res

    def meeting_call(self, pm, command, params, **kw):
        res = self.pm_call(pm, "wfs", "execute", {"command": command, "params": params}, **kw)
        return res

    def prompt(self, mid, n, seat, items, phase_file):
        name = "%d-%s.md" % (n, seat)
        pdir = os.path.join(self.room, "meetings", mid, "prompts")
        os.makedirs(pdir, exist_ok=True)
        tmpl = open(os.path.join(PLUGIN, "skills", "room-pm", "prompts", phase_file + ".md"), encoding="utf-8").read()
        body = tmpl.split("-->")[2] if tmpl.count("-->") >= 2 else tmpl
        text = "%s\nItems:\n%s\n" % (body.strip()[:2000], "\n".join("%s. question of %s" % (i, i) for i in items))
        path = os.path.join(pdir, name)
        out = self.hook("PreToolUse", {"tool_name": "Write", "tool_input": {"file_path": path}})
        need(out is None, "the PM may Write a prompt inside the room folder")
        open(path, "w", encoding="utf-8").write(text)
        return name


def structured(res):
    return mcp_client.result_json(res) or {}


def main(argv):
    keep = "--keep" in argv
    cli = CLI
    free = shutil.disk_usage("/").free / 1e9
    if free < 100:
        raise SystemExit("under 100 GB free: stop")
    tmp = tempfile.mkdtemp(prefix="room-dry-")
    t0 = time.time()
    try:
        r = Run(tmp, cli)
        r.write_room()
        print("scratch:", tmp)
        pm = r.spawn([sys.executable, os.path.join(PLUGIN, "bin", "room-server"), "wfs", "--room", r.room])
        cond = mcp_client.McpClient("dryrun-conductor")
        cond.start_process([sys.executable, os.path.join(PLUGIN, "bin", "room-conductor"), "--room", r.room], env=r.env)

        print("1. the meeting opens, labelled stand-in seats")
        res = r.meeting_call(pm, "meeting.start", {"brief": os.path.join(r.ex, "brief", "sk1-main", "B1.json"), "folder": r.ex, "items": ITEMS,
                                                    "seats": {"mechanics": {"state": "stand_in", "why": "dry run: scripted stand-in", "engine": "stand-in"},
                                                              "electronics": {"state": "stand_in", "why": "dry run: scripted stand-in", "engine": "stand-in"}}}, )
        need(not res.get("isError"), "meeting.start accepted: %s" % mcp_client.result_text(res)[:200])
        mid = structured(res)["meeting_id"]
        res = r.meeting_call(pm, "meeting.agenda", {"meeting": mid, "folder": r.ex, "add": [{"id": "EDA-R3", "question": "SW7 against HT6: whose courtyard wins?",
                             "source": {"kind": "request", "ref": "eda-requests.json#R3", "board_id": "sk1-main", "revision": "B1"}}]})
        need(not res.get("isError"), "a request item is added: %s" % mcp_client.result_text(res)[:200])
        all_items = ITEMS + ["EDA-R3"]

        print("2. the PM cannot record a seat's turn or ask Penalty (guard)")
        r.meeting_call(pm, "meeting.turn", {"meeting": mid, "seat": "mechanics"}, expect_deny=True)
        r.pm_call(pm, "wfs", "ask_penalty", {"task": "x"}, expect_deny=True)
        r.pm_call(pm, "wfs", "batch", {"commands": [{"command": "meeting.turn", "params": {}}]}, expect_deny=True)
        need(len(r.denied_log) == 3, "three PM calls refused by the guard")

        print("3. the blind requirement round, both seats")
        for seat in ("mechanics", "electronics"):
            r.prompt(mid, 1 if seat == "mechanics" else 2, seat, ITEMS, "requirements")
        out = r.pm_call(cond, "room", "room_turns", {"meeting": mid, "phase": "requirements", "wait_s": 30, "turns": [
            {"seat": "mechanics", "items": ITEMS, "prompt": "1-mechanics.md"}, {"seat": "electronics", "items": ITEMS, "prompt": "2-electronics.md"}]})
        rep = structured(out)
        need(not out.get("isError"), "room_turns accepted: %s" % mcp_client.result_text(out)[:300])
        lines = rep.get("recorded", [])
        need([l["n"] for l in lines] == [1, 2], "both turns recorded in start order: %s" % [(l["n"], l["status"], l.get("problems")) for l in lines])
        need(all(l["stand_in"] for l in lines), "every turn is labelled stand_in")

        print("4. the PM's check, a push-back and the critique")
        st = {"schema_version": "1.4", "seat": "moderator", "changed": "nothing", "items": [{"item": ITEMS[0], "requirements": [],
              "numbers": [], "not_measured": [{"what": "wall gap", "why": "dry run: nothing measured"}]}]}
        out = r.pm_call(cond, "room", "room_check", {"meeting": mid, "items": [ITEMS[0]], "statement": st, "note": "dry run check"})
        need(not out.get("isError"), "room_check recorded: %s" % mcp_client.result_text(out)[:300])
        r.prompt(mid, 4, "mechanics", [ITEMS[0]], "pushback")
        out = r.pm_call(cond, "room", "room_turns", {"meeting": mid, "phase": "pushback", "wait_s": 20, "turns": [{"seat": "mechanics", "items": [ITEMS[0]], "prompt": "4-mechanics.md"}]})
        need(not out.get("isError"), "the push-back runs: %s" % mcp_client.result_text(out)[:300])
        for seat, n in (("mechanics", 5), ("electronics", 6)):
            r.prompt(mid, n, seat, ITEMS, "critique")
        out = r.pm_call(cond, "room", "room_turns", {"meeting": mid, "phase": "critique", "wait_s": 30, "turns": [
            {"seat": "mechanics", "items": ITEMS, "prompt": "5-mechanics.md"}, {"seat": "electronics", "items": ITEMS, "prompt": "6-electronics.md"}]})
        need(not out.get("isError"), "the critique runs: %s" % mcp_client.result_text(out)[:300])

        print("5. options: a plain one passes, a fit claim with no stack-up is refused")
        def option(i, fit):
            return {"id": "%s-%d" % (ITEMS[0], i), "title": "Option %d" % i, "mechanics": ["nothing"], "electronics": ["nothing"], "costs": ["none"],
                    "risks": ["none known (dry run)"], "claims_fit": fit}
        base = {"meeting": mid, "folder": r.ex, "item": ITEMS[0], "recommendation": {"option": ITEMS[0] + "-1", "why": "dry run recommendation (the PM's)"}, "rests_on": [1, 2]}
        res = r.meeting_call(pm, "meeting.options", dict(base, options=[option(1, False), option(2, False)]))
        need(not res.get("isError"), "options recorded: %s" % mcp_client.result_text(res)[:300])
        res = r.meeting_call(pm, "meeting.options", dict(base, options=[option(1, True), option(2, False)]))
        need(res.get("isError"), "a fit claim with no stack_up action is refused: %s" % mcp_client.result_text(res)[:160])
        base2 = dict(base, item=ITEMS[1], recommendation={"option": ITEMS[1] + "-1", "why": "dry run"})
        res = r.meeting_call(pm, "meeting.options", dict(base2, options=[dict(option(1, False), id=ITEMS[1] + "-1"), dict(option(2, False), id=ITEMS[1] + "-2")]))
        need(not res.get("isError"), "options for the second item: %s" % mcp_client.result_text(res)[:300])

        print("6. a chair's call: the guard needs the PO's words, and a headless session has no chair")
        call = {"meeting": mid, "folder": r.ex, "item": ITEMS[0], "option": ITEMS[0] + "-1", "reason": "the PO's reason (PM restatement)", "said": PO_WORDS[ITEMS[0]]}
        r.meeting_call(pm, "meeting.decide", call, expect_deny=True)
        need("word for word" in r.denied_log[-1][1], "refused without the PO's words in the log: %s" % r.denied_log[-1][1])
        r.hook("UserPromptSubmit", {"prompt": "Tôi quyết: " + PO_WORDS[ITEMS[0]] + " nhé"})
        res = r.meeting_call(pm, "meeting.decide", call)
        text = mcp_client.result_text(res).lower()
        need(res.get("isError") and ("chair" in text), "the engine says the chair is needed: %s" % text[:200])
        pm.close()
        cond.close()

        print("7. the chair, played by the test (a second session: the person)")
        chair = r.spawn([cli, "mcp", "--headless", "--meeting-chair", "wfs", "--allow-path", r.ex])
        def ex(command, params):
            res = chair.call("execute", {"command": command, "params": dict(params, folder=r.ex)}, 120)
            need(not res.get("isError"), "%s: %s" % (command, mcp_client.result_text(res)[:160]))
            return structured(res)
        ex("meeting.agenda", {"meeting": mid, "approve": True, "said": "đồng ý chương trình"})
        ex("meeting.decide", {"meeting": mid, "item": ITEMS[0], "option": ITEMS[0] + "-1", "reason": "dry run", "said": PO_WORDS[ITEMS[0]]})
        ex("meeting.defer", {"meeting": mid, "item": ITEMS[1], "reason": "dry run", "said": PO_WORDS[ITEMS[1]]})
        ex("meeting.stop", {"meeting": mid, "reason": "dry run: the rest of the agenda is not played", "said": "dừng ở đây"})
        mins = ex("meeting.minutes", {"meeting": mid, "approve": True, "said": "duyệt biên bản"})
        chair.close()

        print("8. the records")
        # wfs_lab contracts checks the fixtures of a folder of schemas: lay the records out as fixtures beside a copy of the schemas
        lab_dir = os.path.join(r.tmp, "lab-contracts")
        os.makedirs(os.path.join(lab_dir, "fixtures", "valid"))
        for name in os.listdir(CONTRACTS):
            if name.endswith(".schema.json"):
                shutil.copy(os.path.join(CONTRACTS, name), lab_dir)
        mdir = os.path.join(r.ex, "meeting", mid)
        records = [("wireframe-meeting-agenda", "agenda.json"), ("wireframe-meeting-options", "options.json"), ("wireframe-meeting-decisions", "decisions.json")]
        records += [("wireframe-meeting-turn", os.path.join("turns", n)) for n in sorted(os.listdir(os.path.join(mdir, "turns")))]
        for i, (stem, rel) in enumerate(records):
            shutil.copy(os.path.join(mdir, rel), os.path.join(lab_dir, "fixtures", "valid", "%s.rec%d.json" % (stem, i)))
        lab = subprocess.run([sys.executable, "-m", "wfs_lab", "contracts", "--dir", lab_dir], cwd=os.path.join(REPO, "labs"),
                             capture_output=True, text=True, timeout=120, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        need(lab.stdout.strip().startswith("{"), "wfs_lab contracts answered JSON: " + (lab.stderr or lab.stdout)[-300:])
        rep = json.loads(lab.stdout)
        bad = [x for x in rep["results"] if not x["ok"]]
        need(rep["ok"] and rep["fixtures"] >= 8, "wfs_lab contracts: %d records, %d bad %s" % (rep["fixtures"], len(bad), bad[:2]))
        fresh = r.spawn([cli, "mcp", "--headless", "--allow-path", r.ex])
        res = fresh.call("execute", {"command": "meeting.agenda", "params": {"meeting": mid, "folder": r.ex}}, 60)
        info = structured(res)
        states = {i["id"]: i["state"] for i in info["items"]}
        need(states.get(ITEMS[0]) == "decided" and states.get(ITEMS[1]) == "deferred", "a fresh session reads the states back: %s" % states)
        fresh.close()
        mpath = os.path.join(r.ex, "meeting", mid, "minutes.md")
        need(os.path.isfile(mpath), "minutes.md exists")
        import hashlib
        raw = open(mpath, "rb").read()
        sha = hashlib.sha256(raw[:raw.index(b"## Approval")]).hexdigest()   # the approval covers the text before its own section
        line = raw[raw.index(b"## Approval"):].decode()
        need(sha in line, "the approval line holds the hash of the minutes text")
        want = (mins.get("minutes") or {}).get("sha256", "")
        need(want.replace("sha256:", "") == sha, "the minutes reply's hash matches the file's approved text")
        dec = json.load(open(os.path.join(r.ex, "meeting", mid, "decisions.json")))
        po_log = " ".join(e["text"] for e in ledger.read(ledger.room_po_log(r.room)))
        saids = [e.get("said") for e in dec["entries"] if e.get("said")]
        need(saids and PO_WORDS[ITEMS[0]] in saids, "the chair's said is on record")
        need(PO_WORDS[ITEMS[0]] in po_log, "the PM's decide call had its words verbatim in po-log.jsonl")
        turns = sorted(os.listdir(os.path.join(r.ex, "meeting", mid, "turns")))
        need(len(turns) >= 6, "turn records: %s" % turns)
        need(all(json.load(open(os.path.join(r.ex, "meeting", mid, "turns", t))).get("stand_in") for t in turns if not json.load(open(os.path.join(r.ex, "meeting", mid, "turns", t)))["seat"] == "moderator"), "seat turns say stand_in")
        led = ledger.read(ledger.room_ledger(r.room))
        need(any(e.get("command") == "meeting.options" for e in led), "the ledger holds the PM's calls")
        print("DRY RUN PASSED in %.0f s" % (time.time() - t0))
        return 0
    except Fail as e:
        print("DRY RUN FAILED:", e)
        return 1
    finally:
        if keep:
            print("kept", tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
