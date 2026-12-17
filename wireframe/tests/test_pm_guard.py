import json
import os

import common
import test_pm_hooks as ph
from pmlib import pguard

WFE, WFS = ph.WFE, ph.WFS


class GuardCase(ph.ProjectCase):
    def decide(self, tool, args=None, **kw):
        ev = self.event("PreToolUse", tool_name=tool, tool_input=args if args is not None else {})
        ev.update(kw)
        return pguard.decide(ev, self.proj, json.loads(ph.read(os.path.join(self.proj, "pm", "state.json"))))

    def denied(self, tool, args=None, **kw):
        d, why = self.decide(tool, args, **kw)
        self.assertEqual(d, "deny", "%s %s should be denied" % (tool, args))
        self.assertLessEqual(len(why), 600)
        return why

    def allowed(self, tool, args=None, **kw):
        d, why = self.decide(tool, args, **kw)
        self.assertEqual((d, why), (None, None), "%s %s should pass: %s" % (tool, args, why))

    def p(self, *parts):
        return os.path.join(self.proj, *parts)


class ProtectedFileTests(GuardCase):
    def test_the_pms_records_are_protected_even_with_the_guard_off(self):
        def check():
            for tool, args in (("Write", {"file_path": self.p("pm", "state.json"), "content": "{}"}),
                               ("Edit", {"file_path": self.p("pm", "ledger.jsonl"), "old_string": "a", "new_string": "b"}),
                               ("MultiEdit", {"file_path": self.p("pm", "jobs", "0123456789abcdef.json"), "edits": []}),
                               ("Write", {"file_path": self.p("pm", ".pending", "x"), "content": "1"}),
                               ("NotebookEdit", {"notebook_path": self.p("pm", "state.json"), "new_source": "x"}),
                               ("Write", {"file_path": "pm/state.json", "content": "{}"}),
                               ("Write", {"file_path": self.p("sub", "..", "pm", "state.json"), "content": "{}"})):
                self.assertIn("only bin/pm and the hooks write", self.denied(tool, args), (tool, args))

        check()
        self.ok("guard", "off", "--ledger-ref", self.say("guard off please"))
        check()

    def test_a_symlink_into_the_records_is_followed(self):
        os.symlink(self.p("pm", "state.json"), self.p("alias.json"))
        self.denied("Write", {"file_path": self.p("alias.json"), "content": "{}"})

    def test_a_bash_redirect_or_edit_into_the_records_is_denied_but_reading_is_not(self):
        for cmd in ('echo x > pm/state.json', 'echo x >> pm/ledger.jsonl', 'cat a | tee pm/state.json', "sed -i 's/a/b/' pm/state.json",
                    'cp /tmp/a pm/jobs/x.json', 'mv a pm/state.json', 'rm pm/ledger.jsonl', 'rm -rf pm/jobs', 'cd pm && echo 1 > ledger.jsonl',
                    "python3 -c \"open('pm/state.json','w')\"", 'echo 1 > pm/.pending/x'):
            self.assertIn("only bin/pm and the hooks write", self.denied("Bash", {"command": cmd}), cmd)
        for cmd in ("cat pm/state.json", "jq .phase pm/state.json", "wc -l pm/ledger.jsonl", "ls pm/jobs", "echo hello > /tmp/out.txt", "bin/pm status",
                    "grep -n state pm/constitution.md"):
            self.allowed("Bash", {"command": cmd})

    def test_the_protection_applies_with_the_guard_off(self):
        self.ok("guard", "off", "--ledger-ref", self.say("guard off please"))
        self.denied("Bash", {"command": "echo x > pm/state.json"})
        self.allowed("Write", {"file_path": self.p("src", "main.c"), "content": "int main(){}"})


class S2ProtectedTests(GuardCase):
    def test_hlr_and_gates_are_protected_even_with_the_guard_off(self):
        def check():
            for tool, args in (("Write", {"file_path": self.p("pm", "hlr", "001-2026-12-17.md"), "content": "x"}),
                               ("Edit", {"file_path": self.p("pm", "gates", "G1-01.md"), "old_string": "a", "new_string": "b"}),
                               ("MultiEdit", {"file_path": self.p("pm", "gates", "G3-02.md"), "edits": []}),
                               ("Write", {"file_path": "pm/hlr/002-x.md", "content": "x"}),
                               ("Write", {"file_path": self.p("pm", "hlr"), "content": "x"}),
                               ("Bash", {"command": "echo x > pm/hlr/001-2026-12-17.md"}),
                               ("Bash", {"command": "rm pm/gates/G1-01.md"}),
                               ("Bash", {"command": "sed -i 's/a/b/' ./pm/hlr/001.md"}),
                               ("Bash", {"command": "cp /tmp/a pm/gates/G2-01.md"})):
                self.assertIn("only bin/pm and the hooks write", self.denied(tool, args), (tool, args))

        check()
        self.ok("guard", "off", "--ledger-ref", self.say("guard off please"))
        check()

    def test_a_symlink_into_hlr_is_followed(self):
        os.symlink(self.p("pm", "hlr"), self.p("alias"))
        self.denied("Write", {"file_path": self.p("alias", "001.md"), "content": "x"})

    def test_reading_them_and_the_bare_words_are_fine_and_the_models_own_files_stay_free(self):
        for cmd in ("cat pm/hlr/001-2026-12-17.md", "ls pm/gates", "echo hlr gates > /tmp/out.txt", "grep gates notes.md", "echo x > pm/concept/C1.md"):
            self.allowed("Bash", {"command": cmd})
        for rel in ("concept/C1.md", "concept/C1.system.json", "concept/trade.json", "spec/checks.json", "research/analysis.md", "plan/plan.md"):
            self.allowed("Write", {"file_path": self.p("pm", *rel.split("/")), "content": "text"})
        self.allowed("Write", {"file_path": self.p("pm", "hlrnotes.md"), "content": "text"})


class WriteRuleTests(GuardCase):
    def test_writes_outside_pm_are_denied_inside_are_allowed(self):
        for tool, key in (("Write", "content"), ("Edit", "new_string")):
            self.allowed(tool, {"file_path": self.p("pm", "plan", "plan.md"), key: "text"})
            self.assertIn("only under pm/", self.denied(tool, {"file_path": self.p("src", "a.c"), key: "text"}))
            self.denied(tool, {"file_path": os.path.join(self.tmp, "elsewhere.txt"), key: "text"})
        self.allowed("Write", {"file_path": "pm/spec/requirements.md", "content": "REQ-1"})
        self.denied("Write", {"file_path": "../outside.md", "content": "x"})
        self.denied("Write", {"content": "x"})
        self.denied("NotebookEdit", {"notebook_path": self.p("n.ipynb"), "new_source": "x"})

    def test_a_secret_in_a_pm_write_is_denied_for_every_write_tool(self):
        key = "sk-ant-" + "x" * 30
        f = self.p("pm", "research", "analysis.md")
        self.assertIn("remove the secret", self.denied("Write", {"file_path": f, "content": "key: " + key}))
        self.denied("Edit", {"file_path": f, "old_string": "a", "new_string": "Bearer " + "k" * 20})
        self.denied("MultiEdit", {"file_path": f, "edits": [{"old_string": "a", "new_string": "fine"}, {"old_string": "b", "new_string": key}]})
        self.allowed("Write", {"file_path": f, "content": "the key is stored in an environment variable"})

    def test_guard_off_allows_other_writes_and_tools(self):
        self.ok("guard", "off", "--ledger-ref", self.say("guard off please"))
        self.allowed("Write", {"file_path": self.p("src", "a.c"), "content": "x"})
        self.allowed("Write", {"file_path": self.p("pm", "a.md"), "content": "sk-ant-" + "x" * 30})
        self.allowed(WFE + "call_tool", {})
        self.allowed(WFS + "execute", {"command": "app.quit"})
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})


class WfeToolTests(GuardCase):
    def test_reads_are_allowed(self):
        for t in ("design_status", "read_design", "pipeline_status", "list_commands", "list_projects", "is_busy", "job_status", "read_guide",
                  "list_design_tools", "wfe_wfs_link_status", "wfe_read_mechanical_result", "read_transcript", "read_skill"):
            self.allowed(WFE + t, {})

    def test_every_other_wfe_tool_is_denied_with_what_to_do_instead(self):
        for t in ("call_tool", "submit_schematic", "submit_pcb", "edit_schematic", "open_project", "new_project", "close_project", "stop", "pipeline_begin",
                  "pipeline_finish", "pipeline_rollback", "pipeline_request_change", "something_new_and_unknown"):
            why = self.denied(WFE + t, {})
            self.assertIn("pm job new", why, t)

    def test_write_brief_and_the_link_tools_wait_for_g3(self):
        tools = ("write_brief", "wfe_link_lock", "wfe_link_unlock", "wfe_export_bom", "wfe_import_snapshot", "wfe_publish", "wfe_publish_board", "wfe_meeting_request")
        for t in tools:
            self.assertIn("G3", self.denied(WFE + t, {}), t)
        self.approve_g3()
        for t in tools:
            self.allowed(WFE + t, {})
        self.denied(WFE + "call_tool", {})

    def test_a_waived_g3_counts_like_a_passed_one(self):
        self.ok("gate", "open", "G3")
        self.ok("gate", "waive", "G3", "--ledger-ref", self.say("skip the plan gate"), "--reason", "the PO waived it")
        self.allowed(WFE + "write_brief", {})


class WfsToolTests(GuardCase):
    def test_reads_and_a_read_only_execute_are_allowed(self):
        for t in ("app_status", "version", "measure", "inspect_design", "wfs_check_clearance", "wfs_check_interference", "wfs_wfe_link_status"):
            self.allowed(WFS + t, {})
        self.allowed(WFS + "query", {"command": "anything", "params": {}})
        read_cmd = next(c for c, k in sorted(self.table().items()) if k == "read")
        self.allowed(WFS + "execute", {"command": read_cmd, "params": {}})
        self.allowed(WFS + "batch", {"commands": [{"command": read_cmd}, {"command": read_cmd.upper()}]})

    def table(self):
        from roomlib import policy
        return policy.load()

    def test_a_write_an_unknown_command_a_never_prefix_and_a_path_batch_are_denied(self):
        t = self.table()
        write_cmd = next(c for c, k in sorted(t.items()) if k not in ("read", "chair") and not c.startswith(("ui.", "app.", "prefs.", "plugin.", "diagnostics.", "agent.")))
        self.assertIn("pm job new", self.denied(WFS + "execute", {"command": write_cmd, "params": {}}))
        self.denied(WFS + "execute", {"command": "no.such.command"})
        self.denied(WFS + "execute", {"command": "ui.click"})
        self.denied(WFS + "execute", {"command": "agent.run"})
        self.denied(WFS + "execute", {"command": "meeting.decide", "params": {"said": "x"}})
        self.denied(WFS + "execute", {"command": "meeting.start"})
        self.denied(WFS + "batch", {"path": "/tmp/x.json"})
        self.denied(WFS + "batch", {"commands": [{"command": "app.quit"}]})
        self.denied(WFS + "query", {"command": "prefs.set"})
        self.denied(WFS + "execute", {})
        for tool in ("set_parameter", "save", "undo", "open", "new_design", "export", "quit_app", "preferences", "design_switch", "insert_component"):
            self.denied(WFS + tool, {})

    def test_wfs_link_tools_wait_for_g3(self):
        for t in ("link_lock", "link_unlock", "wfs_sync_to_wfe", "wfs_import_wfe_snapshot"):
            self.assertIn("G3", self.denied(WFS + t, {}), t)
        self.approve_g3()
        for t in ("link_lock", "wfs_sync_to_wfe"):
            self.allowed(WFS + t, {})


class DispatchTests(GuardCase):
    def test_a_dispatch_needs_g3_then_a_queued_job_then_room_under_the_caps(self):
        for tool, member in ((WFE + "ask_penalty", "wfe"), (WFE + "run_command", "wfe"), (WFS + "ask_penalty", "wfs")):
            self.assertIn("G3", self.denied(tool, {"prompt": "x"}))
        self.approve_g3()
        self.plan()
        self.assertIn("pm job new --member wfe", self.denied(WFE + "ask_penalty", {"prompt": "x"}))
        self.new_job("wfe", "WP-E1")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        self.allowed(WFE + "run_command", {"command": "x"})
        self.assertIn("pm job new --member wfs", self.denied(WFS + "ask_penalty", {"prompt": "x"}))
        self.new_job("wfs", "WP-M1")
        self.allowed(WFS + "ask_penalty", {"prompt": "x"})

    def test_a_job_already_working_is_not_a_queued_one(self):
        self.approve_g3()
        self.plan()
        k = self.new_job()
        self.ok("job", "update", k, "--state", "working")
        self.assertIn("create the job first", self.denied(WFE + "ask_penalty", {"prompt": "x"}))

    def test_a_cap_reached_denies_every_dispatch_but_not_a_poll(self):
        self.approve_g3()
        self.plan()
        self.new_job()
        self.new_job("wfe", "WP-E1", "second")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        self.ok("state", "set", "budget.caps.tokens", "1000", "--reason", "cap")
        self.run_ev("PostToolUse", tool_name=WFE + "ask_penalty", tool_input={}, tool_response=ph.WFE_CONSULT)
        why = self.denied(WFE + "ask_penalty", {"prompt": "x"})
        self.assertIn("tokens cap reached: 1650/1000; ask the PO", why)
        self.denied(WFE + "run_command", {"command": "x"})
        self.allowed(WFE + "job_status", {"job": 7})
        self.allowed(WFE + "is_busy", {})
        self.allowed(WFS + "ask_penalty", {"job": "j-3", "wait_s": 60})
        self.allowed(WFE + "design_status", {})
        self.ok("state", "set", "budget.caps.tokens", "null", "--reason", "lifted")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})

    def test_every_unit_of_the_caps_is_checked(self):
        self.approve_g3()
        self.plan()
        self.new_job()
        self.new_job("wfe", "WP-E1", "second")
        self.run_ev("PostToolUse", tool_name=WFE + "ask_penalty", tool_input={}, tool_response=ph.WFE_CONSULT)
        for unit, cap in (("member_calls", "2"), ("pm_calls", "1"), ("minutes", "0")):
            self.ok("state", "set", "budget.caps.%s" % unit, cap, "--reason", "cap")
            self.assertIn("%s cap reached" % unit, self.denied(WFE + "ask_penalty", {"prompt": "x"}), unit)
            self.ok("state", "set", "budget.caps.%s" % unit, "null", "--reason", "lifted")
        self.ok("state", "set", "budget.caps.jobs", "2", "--reason", "cap")      # the jobs already made are counted: the queued one must still go
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})


class OtherRuleTests(GuardCase):
    def test_room_tools(self):
        R = "mcp__plugin_wireframe_room__"
        self.allowed(R + "room_state", {})
        self.allowed(R + "wireframe_check", {})
        self.assertIn("PO's", self.denied(R + "wireframe_setup", {}))

    def test_everything_else_has_no_decision(self):
        self.allowed("Read", {"file_path": "/etc/hosts"})
        self.allowed("Grep", {"pattern": "x"})
        self.allowed("Bash", {"command": "ls"})
        self.allowed("mcp__other__thing", {})
        self.allowed("mcp__plugin_other_x__tool", {})

    def test_a_malformed_event_is_denied(self):
        d, _ = pguard.decide({"tool_input": {}}, self.proj, json.loads(ph.read(os.path.join(self.proj, "pm", "state.json"))))
        self.assertEqual(d, "deny")

    def test_a_deny_is_logged_and_the_hook_output_carries_the_reason(self):
        out = self.run_ev("PreToolUse", tool_name=WFE + "call_tool", tool_input={"secret_arg": "hunter2-value"})
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("pm job new", h["permissionDecisionReason"])
        d = self.entries("deny")
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["tool"], d[0]["reason"]), (WFE + "call_tool", h["permissionDecisionReason"]))
        self.assertNotIn("hunter2", ph.read(self.p("pm", "ledger.jsonl")))
        self.assertIsNone(self.run_ev("PreToolUse", tool_name=WFE + "design_status", tool_input={}))


if __name__ == "__main__":
    import unittest
    unittest.main()
