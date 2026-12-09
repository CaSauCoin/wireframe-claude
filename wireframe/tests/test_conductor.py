import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import common
import fake_seat
from roomlib import config, conductor, ledger, mcp_client, mcp_server, policy, seat_client

CONDUCTOR = os.path.join(common.PLUGIN, "bin", "room-conductor")
PROMPT_J = "Items:\nP1-W. the wall\n"
PROMPT_P = "Items:\nSNS-L. the land\n"


class ConductorBase(common.TempCase):
    """Both seats on fake lanes: WireFrameEDA's on an AF_UNIX socket (fake_seat.FakeSeat), WFS's through the fake CLI's
    `seat` subcommand (stdio). `script` drives the electronics lane, `wfs` the mechanics lane (default: the same)."""

    def start(self, script=None, wfs=None, **over):
        self.cfg = self.make_room(**over)
        os.environ["FAKE_ITEMS"] = "P1-W,SNS-L"
        script = script or {}
        os.environ["FAKE_SEAT_WFS"] = json.dumps(script if wfs is None else wfs)
        self.fake = fake_seat.FakeSeat(self.cfg["wfe"]["socket"], "wfe", os.path.join(self.tmp, "wfe-seat"), script)
        self.addCleanup(self.fake.close)
        self.c = conductor.Conductor(self.cfg)
        self.addCleanup(self.c.close)
        self.prompt("1-m.md", PROMPT_J)
        self.prompt("1-e.md", PROMPT_P)

    def both(self, wait_s=20, phase="requirements"):
        return self.c.room_turns({"meeting": "m1", "phase": phase, "wait_s": wait_s, "turns": [
            {"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"},
            {"seat": "electronics", "items": ["SNS-L"], "prompt": "1-e.md"}]})

    def wait_all(self, limit=30):
        out = []
        end = time.time() + limit
        while time.time() < end:
            r = self.c.room_wait({"meeting": "m1", "wait_s": 2})
            out += r["recorded"]
            if not r["running"]:
                return out
        self.fail("turns did not end")

    def recorded(self):
        return self.fake_lines("turns.jsonl")

    def wfs_requests(self):
        p = os.path.join(self.fake_dir, "seat-wfs", "requests.jsonl")
        return [json.loads(x) for x in open(p)] if os.path.exists(p) else []

    def asked(self, requests, tool="ask_penalty"):
        return [q for q in requests if q["tool"] == tool]


class ConductorTests(ConductorBase):
    def test_the_requirement_round_runs_both_seats_and_records_each_from_its_apps_reply(self):
        self.start({"polls": 1})
        r = self.both()
        lines = r["recorded"] + self.wait_all()
        self.assertEqual([l["n"] for l in lines], [1, 2])
        self.assertEqual([l["seat"] for l in lines], ["mechanics", "electronics"])
        recs = self.recorded()
        self.assertEqual([x["seat"] for x in recs], ["mechanics", "electronics"])
        m, e = recs
        self.assertFalse(m["stand_in"])
        self.assertEqual(m["statement"]["seat"], "mechanics")
        self.assertEqual(m["tool_calls"], [{"tool": "measure", "failed": False, "id": "c1"}])
        self.assertEqual(m["job"], 1)
        self.assertEqual(e["statement"]["seat"], "electronics")
        self.assertEqual(e["tool_calls"], [{"tool": "measure", "failed": False, "id": "c1"}])
        self.assertEqual(e["tokens"], {"in": 1000, "cache_read": 10, "cache_write": 0, "out": 200})
        self.assertEqual(e["wfe_revision"], "7")
        self.assertNotIn("job", e)
        self.assertIn("Items:", m["prompt"])
        self.assertTrue(os.path.exists(os.path.join(self.room, "meetings", "m1", "raw", "1.json")))
        self.assertEqual(len(lines[0]["raw_sha256"]), 64)
        self.assertEqual(lines[0]["numbers"], {"engine": 1, "tool": 0, "brief": 0, "recall": 0})
        self.assertEqual(lines[1]["numbers"]["tool"], 1)

    def test_room_turns_asks_both_seats_on_their_lanes(self):
        self.start({"polls": 1})
        self.both()
        self.wait_all()
        for requests, seat, n in ((self.wfs_requests(), "mechanics", 1), (self.fake.requests(), "electronics", 2)):
            starts = [q["args"] for q in self.asked(requests) if "task" in q["args"]]
            self.assertEqual(len(starts), 1, seat)
            self.assertEqual(starts[0]["mode"], "consult")
            self.assertEqual(starts[0]["meeting"], {"meeting_id": "m1", "turn": n, "phase": "requirements", "items": ["P1-W" if n == 1 else "SNS-L"], "seat": seat})
            self.assertLessEqual(starts[0]["wait_s"], 50)
            polls = [q["args"] for q in self.asked(requests) if "job" in q["args"]]
            self.assertTrue(polls and all(p["wait_s"] <= 50 for p in polls), seat)
            self.assertEqual({q["client"] for q in requests}, {"wireframeshape-meeting"})

    def test_who_connects_with_what_name_and_scope(self):
        """Security: the seats hold nothing but their lanes; only the recorder records; the PM-side tools never ask."""
        self.start()
        self.both()
        self.wait_all()
        clients = {c["client"]["name"]: c["argv"] for c in self.fake_lines("clients.jsonl")}
        self.assertEqual(set(clients), {"seat-lane", "wireframe-room-recorder"})
        scope = lambda argv: argv[argv.index("--scope") + 1]
        self.assertEqual(clients["seat-lane"], [common.FAKE_WFS, "--meeting-lane", "--connect", "127.0.0.1:7878"])
        self.assertEqual(scope(clients["wireframe-room-recorder"]), "read_project,meeting_records")
        calls = self.fake_lines("calls.jsonl")
        for c in calls:
            self.assertNotEqual(c["tool"], "ask_penalty")
            if c["tool"] == "execute" and c["args"].get("command") == "meeting.turn":
                self.assertEqual(c["client"], "wireframe-room-recorder")
        for argv in clients.values():
            self.assertNotIn("--meeting-chair", argv)
        # a lane is asked only with the protocol's tools
        for requests in (self.wfs_requests(), self.fake.requests()):
            self.assertTrue({q["tool"] for q in requests} <= set(seat_client.LANE_TOOLS))

    def test_a_turn_ending_first_waits_for_the_one_before_it(self):
        self.start({"polls": 0}, wfs={"polls": 6, "tick": 0.3})     # the mechanics turn is started first and ends last
        self.both(wait_s=0)
        time.sleep(0.8)
        r = self.c.room_wait({"meeting": "m1", "wait_s": 0})
        self.assertEqual(r["recorded"], [])                       # the electronics turn ended first but is not recorded
        self.assertEqual([t["n"] for t in r["running"]], [1])
        self.assertEqual(self.recorded(), [])
        lines = self.wait_all()
        self.assertEqual([l["n"] for l in lines], [1, 2])
        self.assertEqual([x["seat"] for x in self.recorded()], ["mechanics", "electronics"])

    def test_a_turn_limit_cuts_and_stops(self):
        self.start({"hang": True}, budget={"turn_s": 1})
        self.both(wait_s=0)
        lines = self.wait_all()
        by = {l["seat"]: l for l in lines}
        self.assertEqual(by["mechanics"]["status"], "cancelled")
        self.assertEqual(by["electronics"]["status"], "cancelled")
        recs = {x["seat"]: x for x in self.recorded()}
        self.assertIn("cut at its limit", recs["mechanics"]["note"])
        self.assertIn("cut at its limit", recs["electronics"]["note"])
        for requests in (self.wfs_requests(), self.fake.requests()):
            stops = self.asked(requests, "stop")
            self.assertEqual(len(stops), 1, "each lane's job is stopped once, by its job")
            self.assertEqual(stops[0]["args"], {"job": 1})

    def test_room_stop_cancels_with_the_reason(self):
        self.start({"hang": True})
        self.both(wait_s=0)
        time.sleep(0.5)
        self.assertEqual(self.c.room_stop({"meeting": "m1", "why": "the PO said stop"})["stopping"], [1, 2])
        self.wait_all()
        for x in self.recorded():
            self.assertEqual(x["status"], "cancelled")
            self.assertIn("the PO said stop", x["note"])
        self.assertEqual(len(self.asked(self.wfs_requests(), "stop")), 1)

    def test_a_quota_is_recorded_so_the_meeting_stops(self):
        self.start({"quota": True})
        lines = self.both()["recorded"] + self.wait_all()
        recs = {x["seat"]: x for x in self.recorded()}
        self.assertTrue(recs["mechanics"]["quota_spent"])
        self.assertTrue(recs["electronics"]["quota_spent"])
        self.assertTrue(all(l["quota_spent"] for l in lines))

    def test_a_turn_that_changed_the_design_is_refused_and_escalated(self):
        self.start({"changed": True})
        lines = {l["seat"]: l for l in self.both()["recorded"] + self.wait_all()}
        self.assertEqual(lines["mechanics"]["status"], "refused")
        self.assertTrue(lines["mechanics"]["escalate"])
        self.assertTrue(lines["electronics"]["escalate"])

    def test_after_a_restart_the_conductor_reattaches_from_running_json(self):
        self.start({"polls": 3, "tick": 0.4}, wfs={"polls": 4, "tick": 0.4})
        self.both(wait_s=0)
        time.sleep(1.2)
        run = json.load(open(os.path.join(self.room, "meetings", "m1", "running.json")))
        self.assertTrue(all(t["job"] is not None for t in run["turns"]), run)
        self.c.close()                                         # Claude desktop restarted: the first conductor is gone
        self.c = conductor.Conductor(self.cfg)
        self.addCleanup(self.c.close)
        lines = self.wait_all()
        self.assertEqual([l["n"] for l in lines], [1, 2])
        self.assertEqual(self.recorded()[0]["job"], run["turns"][0]["job"])
        starts = [q for q in self.asked(self.wfs_requests()) if "task" in q["args"]]
        self.assertEqual(len(starts), 1, "the restarted conductor polled the job, it did not ask again")

    def test_a_turn_without_a_job_handle_after_a_restart_is_failed_not_guessed(self):
        self.start()
        m = self.c._meeting("m1")
        m.save_running({"turns": [{"n": 1, "seat": "mechanics", "phase": "requirements", "items": ["P1-W"], "prompt_file": os.path.join(m.dir, "prompts", "1-m.md"),
                                   "started_t": time.time(), "started_at": "2026-12-01T00:00:00Z", "status": "running", "job": None}]})
        lines = self.wait_all()
        self.assertEqual(lines[0]["status"], "failed")

    def test_the_recorder_still_records_with_the_mechanics_job(self):
        self.start()
        self.c.room_turns({"meeting": "m1", "phase": "stack_up", "wait_s": 20, "turns": [{"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"}]})
        self.wait_all() if not self.recorded() else self.c.room_wait({"meeting": "m1", "wait_s": 1})
        rec = self.recorded()[0]
        self.assertEqual((rec["phase"], rec["job"]), ("stack_up", 1))
        q = [c for c in self.fake_lines("calls.jsonl") if c["args"].get("command") == "actions.list"]
        self.assertEqual(q[0]["args"]["params"]["actor"], "penalty:job-1")
        self.assertEqual(q[0]["tool"], "query")

    def test_the_gates(self):
        self.start()
        base = {"meeting": "m1", "phase": "requirements", "wait_s": 0}
        one = {"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"}
        with self.assertRaises(mcp_server.ToolError) as cx:
            self.c.room_turns(dict(base, turns=[one]))
        self.assertIn("both seats", str(cx.exception))
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_turns(dict(base, phase="check", turns=[one]))
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_turns(dict(base, phase="critique", turns=[dict(one, items=["NOPE"])]))
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_turns(dict(base, phase="critique", turns=[dict(one, items=[])]))
        for bad in ("../../etc/hostname", "/etc/hostname", "missing.md", "../prompts/../../../../etc/hostname"):
            with self.assertRaises(mcp_server.ToolError, msg=bad):
                self.c.room_turns(dict(base, phase="critique", turns=[dict(one, prompt=bad)]))
        self.prompt("big.md", "x" * 20_001)
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_turns(dict(base, phase="critique", turns=[dict(one, prompt="big.md")]))
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_turns(dict(base, phase="critique", turns=[one, one]))

    def test_a_closed_meeting_takes_no_turns(self):
        self.start()
        os.environ["FAKE_STATE"] = "closed"
        with self.assertRaises(mcp_server.ToolError) as cx:
            self.c.room_turns({"meeting": "m1", "phase": "critique", "wait_s": 0, "turns": [{"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"}]})
        self.assertIn("not open", str(cx.exception))

    def test_an_absent_seat_is_not_asked_and_the_other_may_speak_alone(self):
        self.start()
        os.environ["FAKE_ABSENT"] = "electronics"
        self.c.close()
        self.c = conductor.Conductor(self.cfg)
        self.addCleanup(self.c.close)
        one = {"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"}
        self.c.room_turns({"meeting": "m1", "phase": "requirements", "wait_s": 0, "turns": [one]})
        self.wait_all()
        with self.assertRaises(mcp_server.ToolError) as cx:
            self.c.room_turns({"meeting": "m1", "phase": "critique", "wait_s": 0, "turns": [{"seat": "electronics", "items": ["SNS-L"], "prompt": "1-e.md"}]})
        self.assertIn("absent", str(cx.exception))

    def test_a_seat_already_speaking_is_refused(self):
        self.start({"hang": True})
        self.both(wait_s=0)
        with self.assertRaises(mcp_server.ToolError) as cx:
            self.c.room_turns({"meeting": "m1", "phase": "critique", "wait_s": 0, "turns": [{"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"}]})
        self.assertIn("speaking", str(cx.exception))
        self.c.room_stop({"meeting": "m1", "why": "end of test"})
        self.wait_all()

    def test_room_check_takes_its_calls_from_the_ledger_and_waits_for_running_turns(self):
        self.start({"hang": True})
        self.both(wait_s=0)
        st = {"schema_version": "1.4", "seat": "moderator", "items": [{"item": "P1-W", "requirements": []}], "changed": "nothing"}
        arg = {"meeting": "m1", "items": ["P1-W"], "statement": st, "note": "checked"}
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_check(arg)
        self.c.room_stop({"meeting": "m1", "why": "x"})
        self.wait_all()
        for tool, cmd in (("measure", None), ("query", "inspect.clearance"), ("execute", "meeting.options"), ("look", None), ("ask_penalty", None)):
            ledger.append_ledger(self.room, {"tool": tool, "server": "wfs", "command": cmd, "t": time.time() + 1})
        ledger.append_ledger(self.room, {"tool": "room_read", "server": "room", "seat": "electronics", "seat_tool": "design_status", "at_conductor": True, "t": time.time() + 1})
        ledger.append_ledger(self.room, {"tool": "room_read", "server": "room", "seat": "electronics", "seat_tool": "read_design", "t": time.time() + 1})  # the hook's duplicate
        self.c.clock = lambda: time.time() + 5
        self.c.room_check(arg)
        rec = self.recorded()[-1]
        self.assertEqual((rec["seat"], rec["phase"]), ("moderator", "check"))
        self.assertEqual([c["tool"] for c in rec["tool_calls"]], ["measure", "inspect.clearance", "look", "design_status"])
        with self.assertRaises(mcp_server.ToolError):
            self.c.room_check(dict(arg, statement={"seat": "mechanics"}))

    def test_room_read_reaches_either_seat_and_is_in_the_ledger(self):
        self.start()
        out = self.c.room_read({"seat": "electronics", "tool": "design_status"})
        self.assertEqual(out["structured"]["revision"], "7")
        out = self.c.room_read({"seat": "mechanics", "tool": "read_guide", "args": {"topic": "seat_rules"}})
        self.assertEqual(out["seat"], "mechanics")
        self.assertEqual(self.c.room_read({"seat": "mechanics", "tool": "command_classes"})["tool"], "command_classes")
        for seat, tool in (("electronics", "command_classes"), ("mechanics", "pipeline_status"), ("electronics", "submit_bom"), ("mechanics", "execute")):
            with self.assertRaises(mcp_server.ToolError, msg=(seat, tool)):
                self.c.room_read({"seat": seat, "tool": tool})
        self.assertEqual([q["tool"] for q in self.fake.requests() if q["tool"] != "seat_describe"], ["design_status"])
        self.assertEqual([q["tool"] for q in self.wfs_requests() if q["tool"] != "seat_describe"], ["read_guide", "command_classes"])
        rows = [r for r in ledger.read(ledger.room_ledger(self.room)) if r.get("tool") == "room_read"]
        self.assertEqual([(r["seat"], r["seat_tool"], r["at_conductor"]) for r in rows],
                         [("electronics", "design_status", True), ("mechanics", "read_guide", True), ("mechanics", "command_classes", True)])

    def test_a_seat_that_waits_for_the_allow_is_absent_and_told_where_to_press(self):
        self.start({"pending": True}, wfs={})
        lines = {l["seat"]: l for l in self.both()["recorded"] + self.wait_all()}
        self.assertEqual(lines["electronics"]["status"], "absent")
        self.assertIn("press Allow", lines["electronics"]["needs_allow"])
        self.assertTrue(lines["electronics"]["escalate"])
        self.assertEqual(lines["mechanics"]["status"], "done")
        rec = {x["seat"]: x for x in self.recorded()}
        self.assertEqual(rec["electronics"]["status"], "absent")
        self.assertIn("needs_allow", rec["electronics"]["note"])
        self.assertTrue(self.c.allow_threads["electronics"].is_alive(), "the Allow wait keeps the app's card on screen")
        self.assertNotIn("mechanics", self.c.allow_threads)

    def test_an_unreachable_lane_makes_the_seat_absent(self):
        self.start()
        self.c.close()
        self.fake.close()
        self.c = conductor.Conductor(self.cfg)
        self.addCleanup(self.c.close)
        first = self.c.room_turns({"meeting": "m1", "phase": "critique", "wait_s": 0, "turns": [{"seat": "electronics", "items": ["SNS-L"], "prompt": "1-e.md"}]})
        line = (first["recorded"] + self.wait_all())[0]       # an unreachable lane ends the turn at once: it may be recorded by room_turns itself
        self.assertEqual((line["status"], line.get("escalate")), ("absent", True))
        self.assertIn("unreachable", self.recorded()[0]["note"])

    def test_room_state_names_where_to_allow_for_each_seat(self):
        self.start({"pending": True}, wfs={"pending": True, "describe": {"allow_where": "the WFS card"}})
        s = self.c.room_state({})
        mech, elec = s["seats"]["mechanics"], s["seats"]["electronics"]
        self.assertEqual((mech["allow"], elec["allow"]), ("pending", "pending"))
        self.assertIn("the WFS card", mech["po_action"])
        self.assertIn("meeting card in WireFrame's AI panel", elec["po_action"])
        self.assertEqual((elec["describe"], mech["describe"]), ("app", "app"))
        for seat in ("mechanics", "electronics"):
            with self.assertRaises(mcp_server.ToolError) as cx:
                self.c.room_read({"seat": seat, "tool": "design_status"})
            self.assertIn("Allow", str(cx.exception))

    def test_room_state_pins_wireframeeda_and_a_moved_pin_only_warns(self):
        self.start({"describe": {"app_version": "2.1.0", "seat_rules_sha256": "33130428c456aab13ff0c11b7b845db5b42fd1cf1c16dbc4e985b6a899211a25"}})
        elec = self.c.room_state({})["seats"]["electronics"]
        self.assertEqual(elec["pins"], {"app_version": "same", "seat_rules": "same"})
        self.assertTrue(elec["reachable"] and elec["compatible"])
        self.c.close()
        self.start({"describe": {"app_version": "2.2.0", "seat_rules_sha256": "e" * 64}})
        elec = self.c.room_state({})["seats"]["electronics"]
        self.assertEqual(elec["pins"], {"app_version": "changed", "seat_rules": "changed"})
        self.assertTrue(elec["reachable"] and elec["compatible"], "a moved pin never stops the seat")

    def test_room_state_reports_a_stale_class_table(self):
        self.start(wfs={"describe": {"app_specific": {"command_classes_sha256": "c" * 64, "chair_calls": []}}})
        pins = self.c.room_state({})["seats"]["mechanics"]["pins"]
        self.assertEqual((pins["classes"], pins["chair_rule"]), ("stale", "changed"))
        fresh = {"command_classes_sha256": policy.digest(), "chair_calls": policy.pins()["app_specific"]["chair_calls"]}
        self.start(wfs={"describe": {"app_specific": fresh}})
        self.assertEqual(self.c.room_state({})["seats"]["mechanics"]["pins"]["classes"], "fresh")

    def test_an_incompatible_lane_runs_no_turn(self):
        self.start(wfs={"describe": {"protocol": "2.0"}})
        lines = {l["seat"]: l for l in self.both()["recorded"] + self.wait_all()}
        self.assertEqual((lines["mechanics"]["status"], lines["mechanics"]["escalate"]), ("absent", True))
        self.assertIn("incompatible", self.recorded()[0]["note"])
        self.assertEqual(self.asked(self.wfs_requests()), [])
        self.assertEqual(lines["electronics"]["status"], "done")

    def test_a_busy_seat_is_escalated_with_its_job(self):
        self.start(wfs={"busy": True})
        lines = {l["seat"]: l for l in self.both()["recorded"] + self.wait_all()}
        self.assertEqual((lines["mechanics"]["status"], lines["mechanics"]["escalate"]), ("failed", True))
        self.assertIn("job 9", self.recorded()[0]["note"])

    def test_a_second_lane_client_makes_the_seat_absent_with_the_holders_words(self):
        self.start({"one_client": True})
        holder = mcp_client.McpClient("wireframeshape-meeting")
        holder.connect_socket(self.cfg["wfe"]["socket"])
        self.addCleanup(holder.close)
        lines = {l["seat"]: l for l in self.both()["recorded"] + self.wait_all()}
        self.assertEqual(lines["electronics"]["status"], "absent")
        self.assertIn("already connected", self.recorded()[-1]["note"])
        self.assertIn("lane_held", self.recorded()[-1]["note"])

    def test_every_seat_prompt_says_answer_in_english(self):
        self.start({"polls": 0})
        self.prompt("1-m.md", "Items:\nP1-W. the wall\n")
        self.prompt("1-e.md", "Items:\nSNS-L. the land\n(already) answer in english please\n")
        self.both()
        self.wait_all()
        recs = {x["seat"]: x for x in self.recorded()}
        for seat in ("mechanics", "electronics"):
            self.assertIn("answer in english", recs[seat]["prompt"].lower(), seat)
        self.assertEqual(recs["electronics"]["prompt"].lower().count("answer in english"), 1)      # not added twice
        sent = [q["args"]["task"] for q in self.asked(self.wfs_requests()) if "task" in q["args"]]
        self.assertIn("Answer in English.", sent[0])
        sent = [q["args"]["task"] for q in self.asked(self.fake.requests()) if "task" in q["args"]]
        self.assertIn("answer in english", sent[0].lower())

    def test_room_state_reports_both_apps(self):
        self.start()
        s = self.c.room_state({})
        self.assertTrue(s["wfs"]["reachable"])
        self.assertEqual(s["wfs"]["mode"], "app")
        for seat in ("mechanics", "electronics"):
            st = s["seats"][seat]
            self.assertTrue(st["reachable"] and st["compatible"], seat)
            self.assertEqual((st["allow"], st["protocol"]), ("allowed", "1.0"))
            self.assertNotIn("po_action", st)
        self.assertEqual(s["turns_in_flight"], [])
        self.assertEqual([q["tool"] for q in self.fake.requests()], ["seat_describe"], "no counted is_busy probe")

    def test_dry_run_is_refused_when_the_build_is_not_headless(self):
        self.start(dryrun=True)
        with self.assertRaises(mcp_server.ToolError) as cx:
            self.both()
        self.assertIn("dry run refused", str(cx.exception))

    def test_dry_run_uses_labelled_stand_ins(self):
        self.start(dryrun=True)
        os.environ["FAKE_MODE"] = "headless"
        os.makedirs(os.path.join(self.room, "standins"))
        st = {"schema_version": "1.4", "seat": "mechanics", "items": [{"item": "P1-W", "requirements": ["x"]}], "changed": "nothing"}
        json.dump({"answer": "stand-in", "statement": st}, open(os.path.join(self.room, "standins", "mechanics.json"), "w"))
        self.c.close()
        self.c = conductor.Conductor(self.cfg)
        self.addCleanup(self.c.close)
        self.c.room_turns({"meeting": "m1", "phase": "requirements", "wait_s": 0, "turns": [{"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md"},
                                                                                             {"seat": "electronics", "items": ["SNS-L"], "prompt": "1-e.md"}]})
        self.wait_all()
        recs = self.recorded()
        self.assertTrue(all(r["stand_in"] for r in recs))
        self.assertEqual(recs[0]["statement"], st)
        self.assertEqual(self.fake.requests(), [])             # WireFrameEDA is never touched in a dry run
        self.assertEqual(self.c.seats, {})


class RefreshTests(ConductorBase):
    """`room refresh-policy --from-app` against a fake WFS lane, writing only into a temp copy of data/."""

    def setUp(self):
        super().setUp()
        self.data = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(common.PLUGIN, "data"), self.data)
        self.table = "meeting.agenda meeting_records\nquery read\nsketch.create change\nmeeting.decide chair\nui.appBarCustomize change\n"

    def room_cli(self, *extra, script=None, table=None):
        table = table or self.table
        self.start(wfs=dict({"table": table, "describe": {"app_version": "9.9.9", "seat_rules_sha256": "d" * 64, "app_specific": {
            "command_classes_sha256": hashlib.sha256(table.encode()).hexdigest(),
            "chair_calls": [{"command": "meeting.decide"}, {"command": "meeting.stop"}]}}}, **(script or {})))
        env = dict(os.environ, WIREFRAME_ROOM_DIR=self.room)
        return subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room"), "refresh-policy", "--from-app", "--data", self.data] + list(extra),
                              env=env, capture_output=True, text=True, timeout=60)

    def test_refresh_from_the_app_writes_the_three_pins(self):
        before = open(os.path.join(common.PLUGIN, "data", "policy_classes.txt"), "rb").read()
        r = self.room_cli()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(open(os.path.join(self.data, "policy_classes.txt"), "rb").read(), self.table.encode())
        want = hashlib.sha256(self.table.encode()).hexdigest()
        self.assertEqual(open(os.path.join(self.data, "policy_classes.sha256")).read().strip(), want)
        pins = json.load(open(os.path.join(self.data, "wfs-seat.json")))
        self.assertEqual((pins["protocol"], pins["app_version"], pins["seat_rules_sha256"]), ("1.0", "9.9.9", "d" * 64))
        self.assertEqual(pins["app_specific"], {"command_classes_sha256": want, "chair_calls": [{"command": "meeting.decide"}, {"command": "meeting.stop"}]})
        for word in ("added", "removed", "re-classed", "chair rule: CHANGED"):
            self.assertIn(word, r.stdout)
        self.assertIn("rows added: 1 (query)", r.stdout)               # the vendored table has no `query` row
        self.assertRegex(r.stdout, r"rows removed: \d{3,}")
        self.assertEqual(open(os.path.join(common.PLUGIN, "data", "policy_classes.txt"), "rb").read(), before, "the plugin's own data/ is untouched")
        again = self.room_cli()                                          # the same table again: nothing changes
        self.assertIn("rows added: 0", again.stdout)
        self.assertIn("rows removed: 0", again.stdout)
        self.assertIn("chair rule: unchanged", again.stdout)
        moved = self.room_cli(table=self.table.replace("query read", "query change"))
        self.assertIn("rows re-classed: 1 (query read -> change)", moved.stdout)

    def test_refresh_refuses_a_table_whose_hash_does_not_match(self):
        before = {n: open(os.path.join(self.data, n), "rb").read() for n in os.listdir(self.data) if os.path.isfile(os.path.join(self.data, n))}
        for script in ({"table_sha": "e" * 64}, {"describe": {"app_specific": {"command_classes_sha256": "f" * 64, "chair_calls": []}}}):
            r = self.room_cli(script=script)
            self.assertEqual(r.returncode, 1, script)
            self.assertIn("hash does not match", r.stderr)
        r = self.room_cli(script={"table": "query read\nbroken row here\n"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("not `<command id> <class>`", r.stderr)
        self.assertEqual({n: open(os.path.join(self.data, n), "rb").read() for n in before}, before, "nothing was written")

    def test_refresh_refuses_a_lane_that_is_not_allowed_yet_and_says_where_to_press(self):
        r = self.room_cli(script={"pending": True})
        self.assertEqual(r.returncode, 1)
        self.assertIn("press Allow", r.stderr)
        self.assertEqual(open(os.path.join(self.data, "policy_classes.txt"), "rb").read(), open(os.path.join(common.PLUGIN, "data", "policy_classes.txt"), "rb").read())

    def test_the_old_form_with_a_source_file_is_gone(self):
        r = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room"), "refresh-policy", "somewhere/old-table.txt"], capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0)


class ServerOverPipesTests(common.TempCase):
    def open(self):
        self.make_room()
        env = dict(os.environ, WIREFRAME_ROOM_DIR=self.room)
        c = mcp_client.McpClient("test-pm")
        c.start_process([sys.executable, CONDUCTOR], env=env)
        self.addCleanup(c.close)
        return c

    def test_the_tool_table_and_annotations(self):
        c = self.open()
        tools = {t["name"]: t for t in c.list_tools()}
        self.assertEqual(set(tools), {"room_state", "room_turns", "room_wait", "room_stop", "room_check", "room_read"})
        for t in tools.values():
            self.assertFalse(t["inputSchema"].get("additionalProperties"), t["name"])
        for name in ("room_state", "room_read"):
            self.assertTrue(tools[name]["annotations"]["readOnlyHint"], name)
        # room_wait records finished turns with meeting.turn: a write, never declared read-only.
        self.assertFalse(tools["room_wait"]["annotations"]["readOnlyHint"])
        self.assertFalse(tools["room_stop"]["annotations"]["readOnlyHint"])
        self.assertFalse(tools["room_turns"]["annotations"]["readOnlyHint"])
        # no tool takes a free command, a path to run, or a chair's call
        flat = json.dumps([t["inputSchema"] for t in tools.values()])
        for word in ("command", "said", "decide", "chair", "scope"):
            self.assertNotIn('"%s"' % word, flat)

    def test_every_tool_with_hostile_arguments_answers_a_tool_error_and_the_server_stays_up(self):
        c = self.open()
        hostile = [None, [], "x", 5, {"meeting": 5}, {"unknown": 1}, {"meeting": "../../x", "phase": "requirements", "turns": []},
                   {"meeting": "m1", "phase": "nope", "turns": []}, {"meeting": "m1", "why": ""}, {"tool": "call_tool"}, {"seat": "chair", "tool": "design_status"}, {"seat": "mechanics", "tool": "execute"},
                   {"meeting": "m1", "items": "x", "statement": 3, "note": 4}, {"meeting": "m" * 1000}, {"meeting": "m1", "wait_s": 999},
                   {"meeting": "m1", "phase": "requirements", "turns": [{"seat": "x"}] * 5}, {"meeting": "m1", "phase": "requirements", "turns": [None]}]
        for name in ("room_state", "room_turns", "room_wait", "room_stop", "room_check", "room_read"):
            for h in hostile:
                if name == "room_state" and (h is None or h == {}):
                    continue
                try:
                    r = c.call(name, h if isinstance(h, dict) or h is None else {"x": h}, 60)
                except mcp_client.McpError as e:  # a JSON-RPC level error is also an answer
                    self.assertNotIn("closed", str(e))
                    continue
                self.assertTrue(r.get("isError") or name == "room_state", (name, h, r))
        self.assertIn("room_state", [t["name"] for t in c.list_tools()])    # still up
        r = c.call("nope", {})
        self.assertTrue(r["isError"])
        # raw garbage on the wire does not end the server either
        c._send({"jsonrpc": "2.0", "id": 999, "method": "tools/call", "params": "str"})
        os.write(c._w, b"{not json\n")
        os.write(c._w, b"[" * 200 + b"\n")
        for _ in range(3):                       # the server answers each bad frame with an id-less error line and goes on
            self.assertIn(b"error", c._r.readline(10))
        self.assertIn("room_state", [t["name"] for t in c.list_tools()])

    def test_meeting_chair_in_room_json_is_refused_and_the_server_says_why(self):
        self.make_room()
        raw = json.load(open(os.path.join(self.room, "room.json")))
        raw["wfs"]["server"] = "wfs-mcp-server --meeting-chair wfs"
        json.dump(raw, open(os.path.join(self.room, "room.json"), "w"))
        c = mcp_client.McpClient("test-pm")
        c.start_process([sys.executable, CONDUCTOR], env=dict(os.environ, WIREFRAME_ROOM_DIR=self.room))
        self.addCleanup(c.close)
        r = c.call("room_state", {})
        self.assertTrue(r["isError"])
        self.assertIn("meeting-chair", mcp_client.result_text(r))
        # and room-server starts no WFS program: it serves no tools and says why, in the handshake and on stderr
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
        for kind in ("wfs", "wfe"):
            p = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room-server"), kind, "--room", self.room],
                               input="".join(json.dumps(m) + "\n" for m in msgs), capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0)
            out = [json.loads(x) for x in p.stdout.splitlines()]
            self.assertIn("meeting-chair", out[0]["result"]["instructions"])
            self.assertEqual(out[1]["result"]["tools"], [])
            self.assertIn("meeting-chair", p.stderr)
        self.assertEqual(self.fake_lines("clients.jsonl"), [])


class RoomServerTests(common.TempCase):
    def test_room_server_execs_the_scoped_pm_server(self):
        self.make_room()
        c = mcp_client.McpClient("pm-probe")
        c.start_process([sys.executable, os.path.join(common.PLUGIN, "bin", "room-server"), "wfs", "--room", self.room])
        self.addCleanup(c.close)
        r = c.call("version", {})
        self.assertEqual(json.loads(mcp_client.result_text(r))["mode"], "app")
        argv = self.fake_lines("clients.jsonl")[-1]["argv"]
        self.assertEqual(argv[argv.index("--scope") + 1], config.SCOPE_PM)
        self.assertNotIn("--meeting-chair", argv)
        self.assertIn(self.cfg_exchange(), argv)

    def cfg_exchange(self):
        return config.load(self.room)["exchange"]


if __name__ == "__main__":
    import unittest
    unittest.main()
