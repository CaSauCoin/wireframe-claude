import json
import os
import time

import common
from roomlib import guard, hooks, ledger, policy

W = "mcp__plugin_wireframe-room_wfs__"
R = "mcp__plugin_wireframe-room_room__"


class GuardTests(common.TempCase):
    def setUp(self):
        super().setUp()
        self.cfg = self.make_room()

    def ev(self, tool, args=None, mode="default", **kw):
        d = {"hook_event_name": "PreToolUse", "cwd": self.room, "tool_name": tool, "tool_input": args or {}, "permission_mode": mode,
             "session_id": "s1"}
        d.update(kw)
        return d

    def dec(self, tool, args=None, **kw):
        return guard.decide(self.ev(tool, args, **kw), self.cfg, self.room)

    def denied(self, tool, args=None, **kw):
        d, why = self.dec(tool, args, **kw)
        self.assertEqual(d, "deny", "%s %s should be denied" % (tool, args))
        return why

    def po(self, text, t):
        ledger.append(ledger.room_po_log(self.room), {"at": "x", "t": t, "session_id": "s1", "text": text})

    def led(self, command, t, **kw):
        ledger.append(ledger.room_ledger(self.room), dict({"tool": "execute", "server": "wfs", "command": command, "t": t}, **kw))

    # rule 1
    def test_1_bypass_mode_refuses_room_tools_write_and_edit(self):
        for tool in (R + "room_state", W + "query", "Write", "Edit"):
            self.assertIn("bypass", self.denied(tool, {"file_path": self.room + "/a"}, mode="bypassPermissions"))
        self.assertEqual(self.dec(R + "room_state", mode="default")[0], "allow")
        self.assertEqual(self.dec("Write", {"file_path": self.room + "/summary.md"}, mode="acceptEdits"), (None, None))

    # rule 2
    def test_2_no_shell_no_subagents_no_notebooks(self):
        for tool in ("Bash", "Agent", "Task", "NotebookEdit"):
            self.denied(tool, {"command": "ls"})

    # rule 3
    def test_3_write_and_edit_stay_in_the_room(self):
        self.denied("Write", {"file_path": "/etc/x"})
        self.denied("Edit", {"file_path": os.path.join(self.room, "..", "evil")})
        self.denied("Write", {})
        os.symlink("/tmp", os.path.join(self.room, "out"))
        self.denied("Write", {"file_path": os.path.join(self.room, "out", "x")})
        self.assertEqual(self.dec("Edit", {"file_path": os.path.join(self.room, "meetings", "m1", "prompts", "p.md")}), (None, None))

    def test_3b_the_pm_cannot_write_the_room_records(self):
        r = self.room
        meet = os.path.join(r, "meetings", "m1")
        for d in ("raw", "standins", ".claude"):
            os.makedirs(os.path.join(meet if d == "raw" else r, d), exist_ok=True)
        for f in ("po-log.jsonl", "ledger.jsonl", "room.json", ".claude/settings.json", "meetings/m1/raw/1.json",
                  "meetings/m1/running.json", "meetings/m1/conductor.jsonl", "standins/a.md", "meetings/m1/notes.md",
                  "meetings/m1/prompts/x.txt", "meetings/m1/prompts/a b.md", "meetings/m1/prompts/%s.md" % ("a" * 101),
                  "meetings/m1/prompts/sub/a.md", "meetings/bad id/summary.md", "meetings/m1/prompts/.md"):
            for tool in ("Write", "Edit"):
                self.assertIn("prompts and summaries only", self.denied(tool, {"file_path": os.path.join(r, f)}), f)
        # a symlink in prompts/ or summary.md pointing at a record resolves to it and is denied
        for rec in ("po-log.jsonl", "ledger.jsonl", "room.json"):
            link = os.path.join(meet, "prompts", "link-%s.md" % rec.split(".")[0])
            os.symlink(os.path.join(r, rec), link)
            for tool in ("Write", "Edit"):
                self.assertIn("prompts and summaries only", self.denied(tool, {"file_path": link}), rec)
        os.symlink(os.path.join(r, "po-log.jsonl"), os.path.join(meet, "summary.md"))
        self.denied("Write", {"file_path": os.path.join(meet, "summary.md")})
        # a prompts folder that is itself a link elsewhere
        os.makedirs(os.path.join(self.tmp, "elsewhere"))
        os.makedirs(os.path.join(r, "meetings", "m2"))
        os.symlink(os.path.join(self.tmp, "elsewhere"), os.path.join(r, "meetings", "m2", "prompts"))
        self.denied("Write", {"file_path": os.path.join(r, "meetings", "m2", "prompts", "a.md")})

    def test_3c_prompts_and_summaries_are_writable(self):
        r = self.room
        for f in ("meetings/m1/prompts/1-mechanics.md", "meetings/m1/prompts/%s.md" % ("a" * 100), "meetings/m1/prompts/A_b-9.md",
                  "meetings/m1/summary.md", "summary.md", "meetings/new-meeting_2/prompts/p.md"):
            for tool in ("Write", "Edit"):
                self.assertEqual(self.dec(tool, {"file_path": os.path.join(r, f)}), (None, None), f)
        os.symlink(os.path.join(r, "meetings", "m1", "prompts", "1-mechanics.md"), os.path.join(r, "meetings", "m1", "prompts", "alias.md"))
        self.assertEqual(self.dec("Write", {"file_path": os.path.join(r, "meetings", "m1", "prompts", "alias.md")}), (None, None))

    # rule 4
    def test_4_the_persons_own_servers_are_denied(self):
        for s in ("wireframeshape", "wireframeshape-live", "wireframe"):
            self.denied("mcp__%s__execute" % s, {})
        self.assertEqual(self.dec("mcp__other__thing")[0], None)

    # rule 5 and the room server
    def test_5_room_tools_are_allowed(self):
        self.assertEqual(self.dec(R + "room_turns", {})[0], "allow")

    # rule 6
    def test_6_the_pm_never_asks_penalty(self):
        self.denied(W + "ask_penalty", {"task": "x"})

    # rule 7: the PM is refused meeting.turn in every form
    def test_7_meeting_turn_in_every_form_is_denied(self):
        p = {"meeting": "m1", "seat": "mechanics"}
        self.denied(W + "execute", {"command": "meeting.turn", "params": p})
        self.denied(W + "query", {"command": "meeting.turn", "params": p})
        self.denied(W + "batch", {"commands": [{"command": "meeting.agenda", "params": {}}, {"command": "meeting.turn", "params": p}]})
        self.denied(W + "batch", {"commands": [{"command": "execute", "params": {"command": "meeting.turn", "params": p}}]})
        self.denied(W + "batch", {"commands": [{"command": "query", "params": {"command": "execute", "params": {"command": "meeting.turn"}}}]})
        self.denied(W + "batch", {"path": "/x.json"})
        self.denied(W + "batch", {"commands": "nope"})
        self.denied(W + "batch", {"commands": [3]})
        self.denied(W + "execute", {"command": 5})
        self.assertEqual(self.dec(W + "execute", {"command": "meeting.agenda", "params": {"meeting": "m1"}}), (None, None))

    # rule 8
    def test_8_meeting_ask_is_denied_in_stage_1(self):
        self.assertIn("stage 1", self.denied(W + "execute", {"command": "meeting.ask", "params": {"question": "q"}}))

    # rule 9
    def test_9_chair_calls_need_the_pos_words_after_the_anchor(self):
        now = time.time()
        decide = {"command": "meeting.decide", "params": {"meeting": "m1", "item": "P1-W", "option": "P1-W-2", "said": "Chọn P1-W-2, vì tường dày"}}
        self.assertIn("anchor", self.denied(W + "execute", decide))           # options never shown
        self.led("meeting.options", now - 100, item="P1-W", meeting="m1")
        self.assertIn("word for word", self.denied(W + "execute", decide))    # PO never said it
        self.po("Chọn P1-W-2, vì tường dày", now - 200)                       # said BEFORE the anchor
        self.assertIn("word for word", self.denied(W + "execute", decide))
        self.po("ok, Chọn P1-W-2, vì tường dày nhé", now - 50)                # after: verbatim inside a longer line
        self.assertEqual(self.dec(W + "execute", decide), (None, None))
        no_said = {"command": "meeting.decide", "params": {"meeting": "m1", "item": "P1-W", "option": "x"}}
        self.assertIn("said", self.denied(W + "execute", no_said))
        for blank in ("", "   ", None, 5):
            self.denied(W + "execute", {"command": "meeting.decide", "params": {"item": "P1-W", "said": blank}})
        other = {"command": "meeting.decide", "params": {"meeting": "m1", "item": "SNS-L", "said": "Chọn P1-W-2, vì tường dày"}}
        self.assertIn("anchor", self.denied(W + "execute", other))             # another item has no options yet

    def test_9_each_kind_of_chair_call_is_recognised(self):
        self.assertTrue(all(guard.is_chair_call(c, {}) for c in guard.CHAIR_PLAIN))
        self.assertTrue(guard.is_chair_call("meeting.minutes", {"approve": True}))
        self.assertFalse(guard.is_chair_call("meeting.minutes", {"approve": False}))
        self.assertFalse(guard.is_chair_call("meeting.minutes", {}))
        for k, v in (("approve", True), ("repin", True), ("extend", {"wall_s": 1}), ("one_sided", ["A"])):
            self.assertTrue(guard.is_chair_call("meeting.agenda", {k: v}))
        self.assertFalse(guard.is_chair_call("meeting.agenda", {"extend": None}))
        self.assertTrue(guard.is_chair_call("meeting.revise", {"approve": True}))
        self.assertFalse(guard.is_chair_call("meeting.options", {}))

    def test_9_anchors_for_minutes_agenda_and_stop(self):
        now = time.time()
        for cmd, params, anchor in (("meeting.minutes", {"approve": True}, "meeting.minutes"), ("meeting.agenda", {"approve": True}, "meeting.start"),
                                    ("meeting.stop", {}, "meeting.start")):
            call = {"command": cmd, "params": dict(params, meeting="m1", said="duyệt hết")}
            self.assertIn("anchor", self.denied(W + "execute", call))
            self.led(anchor, now - 60)
            self.po("duyệt hết", now - 10)
            self.assertEqual(self.dec(W + "execute", call), (None, None))
            os.remove(ledger.room_ledger(self.room))
            os.remove(ledger.room_po_log(self.room))

    def test_9_a_chair_call_inside_a_batch_is_denied(self):
        self.denied(W + "batch", {"commands": [{"command": "meeting.agenda", "params": {}},
                                               {"command": "meeting.stop", "params": {"said": "dừng"}}]})

    # rule 10
    def test_10_writes_and_never_granted_commands_are_denied(self):
        for tool in ("set_parameter", "save", "undo", "redo", "open", "new_design", "export", "wfs_sync_to_wfe", "preferences", "quit_app"):
            self.denied(W + tool, {})
        for cmd in ("engine.describe", "ENGINE.DESCRIBE", " engine.describe ", "solid.extrude", "sketch.create", "file.save", "ui.click", "ui.meeting", "agent.grant.set", "prefs.set", "app.quit",
                    "plugin.run", "diagnostics.crash_report", "parameters.change", "wfe.result.publish"):
            self.denied(W + "execute", {"command": cmd, "params": {}})
            self.denied(W + "batch", {"commands": [{"command": cmd}]})
        self.denied(W + "batch", {"commands": [{"command": "execute", "params": {"command": "solid.extrude"}}]})
        for cmd in ("inspect.clearance", "inspect.measure", "document.revision", "engine.commands", "actions.list", "meeting.options", "meeting.agenda"):
            self.assertEqual(self.dec(W + "execute", {"command": cmd, "params": {}}), (None, None), cmd)

    def test_10_execute_follows_wfs_pinned_class_table(self):
        table = policy.load()
        self.assertGreater(len(table), 900)
        self.assertEqual(table["engine.describe"], "change")
        for cmd, cls in table.items():
            d, _ = self.dec(W + "execute", {"command": cmd, "params": {"said": "x"}})
            if cmd.startswith(guard.NEVER_PREFIXES):
                self.assertEqual(d, "deny", cmd)      # never the room's, even a read
            elif cls == "read" or cmd in policy.PM_RECORDS:
                self.assertIsNone(d, cmd)
            elif cls == "chair":
                self.assertEqual(d, "deny", cmd)      # no PO words in the log
            else:
                self.assertEqual(d, "deny", "%s (%s)" % (cmd, cls))
        self.denied(W + "execute", {"command": "no.such.command"})
        self.assertIn("unknown", self.denied(W + "execute", {"command": "no.such.command"}))

    def test_10_the_pinned_table_matches_its_hash_and_the_seat_pin(self):
        self.assertEqual(policy.digest(), open(policy.HASH).read().strip())
        self.assertEqual(policy.pins()["app_specific"]["command_classes_sha256"], policy.digest(),
                         "the pinned class table and data/wfs-seat.json moved apart: run `room refresh-policy --from-app` and review the guard")

    # rule 11
    def test_11_reads_have_no_decision(self):
        for tool in ("measure", "inspect_design", "look", "query", "version", "app_status"):
            self.assertEqual(self.dec(W + tool, {"command": "inspect.measure"}), (None, None))

    def test_the_pm_holds_nothing_outside_its_grant(self):
        """Security: whatever the tool, the PM cannot reach a seat's turn, a design write, drive_ui or a chair's call without the PO's words."""
        for cmd in ("meeting.turn", "ui.click", "ui.key", "ui.menu", "agent.grant.set", "app.quit", "prefs.set"):
            for tool in ("execute", "query"):
                self.denied(W + tool, {"command": cmd, "params": {"said": "x"}})

    def test_malformed_events_are_denied(self):
        self.denied(None)
        self.assertEqual(guard.decide({"tool_name": 5}, self.cfg, self.room)[0], "deny")
        d, _ = guard.decide({"tool_name": W + "execute", "tool_input": "str"}, self.cfg, self.room)
        self.assertIn(d, ("deny", None))


class PreToolHookTests(common.TempCase):
    def test_pre_tool_use_hook_output_shape_and_fail_closed(self):
        self.make_room()
        ev = {"hook_event_name": "PreToolUse", "cwd": self.room, "tool_name": "Bash", "tool_input": {"command": "ls"}, "permission_mode": "default"}
        out = hooks.run_event(json.dumps(ev).encode(), "PreToolUse")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        # malformed stdin, in a room: denied
        cwd = os.getcwd()
        os.chdir(self.room)
        try:
            for raw in (b"not json", b"[1,2]", b"\xff\xfe", b"[" * 500):
                out = hooks.run_event(raw, "PreToolUse")
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", raw)
        finally:
            os.chdir(cwd)

    def test_no_room_json_no_output(self):
        ev = {"hook_event_name": "PreToolUse", "cwd": self.tmp, "tool_name": "Bash", "tool_input": {}}
        self.assertIsNone(hooks.run_event(json.dumps(ev).encode(), "PreToolUse"))
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            self.assertIsNone(hooks.run_event(b"garbage", "PreToolUse"))
        finally:
            os.chdir(cwd)

    def test_a_crash_inside_the_guard_denies(self):
        self.make_room()
        original = guard.decide
        guard.decide = lambda *a: 1 / 0
        try:
            ev = {"hook_event_name": "PreToolUse", "cwd": self.room, "tool_name": "Read", "tool_input": {}}
            out = hooks.run_event(json.dumps(ev).encode(), "PreToolUse")
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        finally:
            guard.decide = original


if __name__ == "__main__":
    import unittest
    unittest.main()
