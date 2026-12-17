import json
import os
import subprocess
import sys

import common
from pmlib import usage
from roomlib import hooks, ledger

PM = os.path.join(common.PLUGIN, "bin", "pm")
WFE = "mcp__plugin_wireframe_wfe__"
WFS = "mcp__plugin_wireframe_wfs__"

# shapes recorded from the apps
WFE_CONSULT = {"job": 7, "status": "done", "usage": {"models": ["m"], "tool_calls": [{"tool": "a", "id": "1"}, {"tool": "b", "id": "2"}],
               "quota": {"exhausted": False}, "tokens": {"in": 1200, "cache_read": 300, "cache_write": 0, "out": 450}},
               "changed": True, "seconds": 12.4, "mode": "consult", "statement": "Done: the board is placed."}
WFE_PIPELINE = {"status": "reached", "seconds": 95.0, "tool_calls": [{"tool": "a"}, {"tool": "b"}, {"tool": "c"}], "result": "reached stage P5"}
WFE_RUNNING = {"job": 9, "running": True, "tool": "ask_penalty", "seconds": 30}
WFS_DONE = {"status": "done", "answer": "Finished.", "steps": 5, "design_changed": True,
            "tokens": {"input_tokens": 20, "output_tokens": 7, "cache_read_input_tokens": 3000}}
WFS_RUNNING = {"status": "running", "job": "j-3"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ProjectCase(common.TempCase):
    """A scratch PM project made by `pm init`, and the events a hook is given in it."""

    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.env = dict(os.environ, HOME=os.path.join(self.tmp, "home"), XDG_DATA_HOME=os.path.join(self.tmp, "data"), PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("CLAUDE_PLUGIN_DATA", None)
        self.ok("init", "--product", "SK-1")

    def pm(self, *args):
        p = subprocess.run([sys.executable, PM] + list(args), cwd=self.proj, env=self.env, capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def ok(self, *args):
        rc, out, err = self.pm(*args)
        self.assertEqual(rc, 0, "%s -> %s %s" % (args, out, err))
        return out

    def event(self, name, **kw):
        ev = {"hook_event_name": name, "cwd": self.proj, "session_id": "s1"}
        ev.update(kw)
        return ev

    def run_ev(self, name, **kw):
        return hooks.run_event(json.dumps(self.event(name, **kw)).encode("utf-8"))

    def say(self, text):
        self.run_ev("UserPromptSubmit", prompt=text)
        return self.entries()[-1]["id"]

    def entries(self, kind=None):
        return [e for e in ledger.read(os.path.join(self.proj, "pm", "ledger.jsonl")) if kind is None or e["kind"] == kind]

    def state(self):
        return json.loads(self.ok("state", "get"))

    def approve_g3(self):
        wps = self.state()["wps"]
        if any(not w.get("reqs") for w in wps):
            for w in wps:
                w.setdefault("reqs", ["REQ-1"])
            self.ok("state", "set", "wps", json.dumps(wps), "--reason", "the plan serves a requirement")
        caps = self.state()["budget"]["caps"]
        for u in ("jobs", "reworks"):
            if caps[u] is None:
                self.ok("state", "set", "budget.caps." + u, "50", "--reason", "caps for the test")
        for u, n in (("tokens", "1000000000"), ("pm_calls", "100000"), ("minutes", "100000")):      # G3 needs these caps too
            if caps[u] is None:
                self.ok("state", "set", "budget.caps." + u, n, "--reason", "caps for the test")
        self.ok("estimate", "wp", "--all")                                                           # and an estimate for each member WP
        self.ok("gate", "open", "G3")
        self.ok("gate", "pass", "G3", "--ledger-ref", self.say("plan approved"))

    def plan(self, jobs=3, reworks=1):
        wps = [{"id": "WP-E1", "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": jobs, "reworks": reworks}, "attempts": 0},
               {"id": "WP-M1", "member": "wfs", "state": "planned", "depends": [], "cap": {"jobs": jobs, "reworks": reworks}, "attempts": 0}]
        self.ok("state", "set", "wps", json.dumps(wps), "--reason", "plan")

    def new_job(self, member="wfe", wp="WP-E1", goal="do it"):
        return json.loads(self.ok("job", "new", "--member", member, "--wp", wp, "--goal", goal, "--json"))["job_key"]

    def job(self, key):
        return json.loads(read(os.path.join(self.proj, "pm", "jobs", key + ".json")))


class UsageTests(common.TempCase):
    def test_each_recorded_shape(self):
        u = usage.extract(WFE_CONSULT)
        self.assertEqual((u["tokens_in"], u["tokens_out"], u["cache_read"], u["member_calls"], u["app_seconds"], u["app_job"]), (1200, 450, 300, 2, 12.4, 7))
        self.assertEqual((u["status"], u["final"], u["text"]), ("done", True, "Done: the board is placed."))
        u = usage.extract(WFE_PIPELINE)
        self.assertEqual((u["tokens_in"], u["member_calls"], u["app_seconds"], u["final"], u["text"]), (None, 3, 95.0, True, "reached stage P5"))
        u = usage.extract(WFE_RUNNING)
        self.assertEqual((u["app_job"], u["final"], u["member_calls"], u["tokens_in"]), (9, False, None, None))
        u = usage.extract(WFS_DONE)
        self.assertEqual((u["tokens_in"], u["tokens_out"], u["cache_read"], u["member_calls"], u["final"], u["text"]), (20, 7, 3000, 5, True, "Finished."))
        u = usage.extract(WFS_RUNNING)
        self.assertEqual((u["app_job"], u["final"], u["status"]), ("j-3", False, "running"))

    def test_the_same_reply_in_every_form(self):
        for form in (WFS_DONE, json.dumps(WFS_DONE), [{"type": "text", "text": json.dumps(WFS_DONE)}],
                     {"content": [{"type": "text", "text": json.dumps(WFS_DONE)}]}, {"structuredContent": WFS_DONE}):
            self.assertEqual(usage.extract(form)["tokens_out"], 7, form)

    def test_other_token_keys_and_a_count_of_calls(self):
        u = usage.extract({"usage": {"prompt_tokens": 5, "completion_tokens": 6, "cached_tokens": 1}, "tool_calls": 4})
        self.assertEqual((u["tokens_in"], u["tokens_out"], u["cache_read"], u["member_calls"]), (5, 6, 1, 4))
        u = usage.extract({"tokens": {"input": 2, "output": 3}})
        self.assertEqual((u["tokens_in"], u["tokens_out"]), (2, 3))

    def test_missing_or_hostile_values_are_none_and_it_never_raises(self):
        for bad in (None, 5, "not json", "[1,2]", [], [{"type": "image"}], {"usage": "x", "tokens": {"in": "many", "out": True}}, {"seconds": "soon", "job": True}):
            u = usage.extract(bad)
            self.assertIsNone(u["tokens_in"], bad)
            self.assertFalse(u["final"], bad)
            self.assertIsNone(u["app_seconds"])
            self.assertIsNone(u["app_job"])
        self.assertIsNone(usage.extract("{" * 100000)["tokens_in"])


class ProjectHookTests(ProjectCase):
    def test_a_prompt_is_logged_with_its_hash_and_a_pasted_key_is_redacted(self):
        key = "sk-ant-" + "x" * 30
        out = self.run_ev("UserPromptSubmit", prompt="use this key %s for the board" % key)
        self.assertIsNone(out)
        e = self.entries("po")[0]
        self.assertEqual(e["text"], "use this key [REDACTED:sk_key] for the board")
        self.assertEqual(len(e["sha256"]), 64)
        self.assertEqual(e["chars"], len("use this key %s for the board" % key))
        self.assertEqual((e["session_id"], len(e["id"].split("-")[0]), len(e["id"].split("-")[1])), ("s1", 13, 6))
        self.assertNotIn(key, read(os.path.join(self.proj, "pm", "ledger.jsonl")))

    def test_a_harness_notification_is_not_the_po(self):
        self.run_ev("UserPromptSubmit", prompt="<task-notification>done</task-notification>")
        self.assertEqual(self.entries("po"), [])

    def test_a_dispatch_links_to_the_queued_job_then_a_poll_completes_it(self):
        self.approve_g3()
        self.plan()
        key = self.new_job()
        other = self.new_job("wfs", "WP-M1", "shape it")
        self.run_ev("PostToolUse", tool_name=WFE + "ask_penalty", tool_input={"prompt": "place the board"}, tool_use_id="t1", tool_response=WFE_RUNNING)
        j = self.job(key)
        self.assertEqual((j["state"], j["app_job"]), ("working", 9))
        self.assertIsNotNone(j["times"]["started"])
        self.assertEqual(self.job(other)["state"], "queued")
        self.run_ev("PostToolUse", tool_name=WFE + "job_status", tool_input={"job": 9}, tool_use_id="t2", tool_response=WFE_CONSULT)
        j = self.job(key)
        self.assertEqual(j["state"], "completed")
        self.assertEqual(j["claim"], "Done: the board is placed.")
        self.assertEqual((j["usage"]["tokens_in"], j["usage"]["tokens_out"], j["usage"]["cache_read"], j["usage"]["member_calls"]), (1200, 450, 300, 2))
        calls = self.entries("call")
        self.assertEqual([c["job_key"] for c in calls], [key, key])
        self.assertEqual((calls[0]["server"], calls[0]["tool"], calls[0]["member"], calls[0]["app_job"], calls[0]["status"]), ("wfe", "ask_penalty", "wfe", 9, None))
        self.assertEqual(calls[1]["usage"], {"tokens_in": 1200, "tokens_out": 450, "cache_read": 300, "member_calls": 2, "app_seconds": 12.4})
        self.assertEqual(calls[1]["seconds"], 12.4)
        self.assertEqual(len(calls[0]["args_sha256"]), 64)
        used = self.state()["budget"]["used"]
        self.assertEqual((used["tokens"], used["member_calls"], used["pm_calls"]), (1650, 2, 2))

    def test_a_blocking_dispatch_and_the_wfs_flow(self):
        self.approve_g3()
        self.plan()
        k1 = self.new_job()
        self.run_ev("PostToolUse", tool_name=WFE + "run_command", tool_input={"command": "x"}, tool_response=[{"type": "text", "text": json.dumps(WFE_PIPELINE)}])
        j = self.job(k1)
        self.assertEqual((j["state"], j["claim"], j["usage"]["member_calls"]), ("completed", "reached stage P5", 3))
        k2 = self.new_job("wfs", "WP-M1", "shape it")
        self.run_ev("PostToolUse", tool_name=WFS + "ask_penalty", tool_input={"prompt": "x"}, tool_response=json.dumps(WFS_RUNNING))
        self.assertEqual((self.job(k2)["state"], self.job(k2)["app_job"]), ("working", "j-3"))
        self.run_ev("PostToolUse", tool_name=WFS + "ask_penalty", tool_input={"job": "j-3", "wait_s": 60}, tool_response=WFS_DONE)
        j = self.job(k2)
        self.assertEqual((j["state"], j["claim"], j["usage"]["tokens_in"], j["usage"]["member_calls"]), ("completed", "Finished.", 20, 5))

    def test_a_failed_result_fails_the_job_and_a_claim_is_redacted_and_cut(self):
        self.approve_g3()
        self.plan()
        k = self.new_job()
        text = "ghp_" + "a" * 30 + " " + "y" * 6000
        self.run_ev("PostToolUse", tool_name=WFE + "ask_penalty", tool_input={}, tool_response={"status": "failed", "result": text, "job": 3})
        j = self.job(k)
        self.assertEqual(j["state"], "failed")
        self.assertTrue(j["claim"].startswith("[REDACTED:github_token]"))
        self.assertEqual(len(j["claim"]), 4000)

    def test_a_call_with_no_queued_job_is_still_logged_and_other_tools_are_not(self):
        self.run_ev("PostToolUse", tool_name=WFE + "design_status", tool_input={"secret_arg": "hunter2-value"}, tool_response=WFE_RUNNING)
        self.run_ev("PostToolUse", tool_name="Read", tool_input={"file_path": "x"})
        self.run_ev("PostToolUse", tool_name="mcp__plugin_wireframe_room__room_state", tool_input={})
        calls = self.entries("call")
        self.assertEqual(len(calls), 1)
        self.assertIsNone(calls[0]["job_key"])
        self.assertNotIn("hunter2", read(os.path.join(self.proj, "pm", "ledger.jsonl")))

    def test_seconds_come_from_the_pretooluse_mark_else_from_the_app(self):
        ev = dict(tool_name=WFE + "design_status", tool_input={}, tool_use_id="toolu_abc")
        self.assertIsNone(self.run_ev("PreToolUse", **ev))
        mark = os.path.join(self.proj, "pm", ".pending", "toolu_abc")
        self.assertTrue(os.path.isfile(mark))
        self.run_ev("PostToolUse", tool_response={"seconds": 99.0}, **ev)
        self.assertFalse(os.path.exists(mark))
        s = self.entries("call")[0]["seconds"]
        self.assertTrue(0 <= s < 30, s)
        self.run_ev("PostToolUse", tool_response={"seconds": 99.0}, tool_name=WFE + "design_status", tool_input={}, tool_use_id="toolu_none")
        self.assertEqual(self.entries("call")[1]["seconds"], 99.0)
        self.run_ev("PreToolUse", tool_name=WFE + "design_status", tool_input={}, tool_use_id="../../escape")
        self.assertEqual(os.listdir(os.path.join(self.proj, "pm", ".pending")), [])

    def test_only_member_tools_leave_a_mark_and_old_marks_are_swept(self):
        pending = os.path.join(self.proj, "pm", ".pending")
        self.assertIsNone(self.run_ev("PreToolUse", tool_name="Read", tool_input={"file_path": "x"}, tool_use_id="t_read"))
        self.run_ev("PreToolUse", tool_name="mcp__plugin_wireframe_room__room_state", tool_input={}, tool_use_id="t_room")
        self.assertFalse(os.path.exists(os.path.join(pending, "t_read")))
        self.assertFalse(os.path.exists(os.path.join(pending, "t_room")))
        os.makedirs(pending, exist_ok=True)
        stale = os.path.join(pending, "t_stale")
        with open(stale, "w") as f:
            f.write("1.0\n")
        os.utime(stale, (1.0, 1.0))
        self.run_ev("PreToolUse", tool_name=WFE + "design_status", tool_input={}, tool_use_id="t_new")
        self.assertEqual(os.listdir(pending), ["t_new"])

    def test_a_denied_call_leaves_no_mark(self):
        out = self.run_ev("PreToolUse", tool_name=WFE + "call_tool", tool_input={}, tool_use_id="t9")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse(os.path.exists(os.path.join(self.proj, "pm", ".pending", "t9")))

    def test_session_start_and_pre_compact_give_at_most_ten_lines(self):
        self.ok("state", "set", "wps", json.dumps([{"id": "WP-E%d" % i, "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": 1, "reworks": 1}, "attempts": 0} for i in range(30)]), "--reason", "p")
        for name in ("SessionStart", "PreCompact"):
            out = self.run_ev(name, source="compact")
            h = out["hookSpecificOutput"]
            self.assertEqual(h["hookEventName"], name)
            lines = h["additionalContext"].splitlines()
            self.assertLessEqual(len(lines), 10)
            self.assertEqual(lines[0], "PM project (%s)." % name)
            self.assertIn("SK-1", lines[1])

    def test_a_subfolder_of_the_project_is_the_project(self):
        sub = os.path.join(self.proj, "a", "b")
        os.makedirs(sub)
        hooks.run_event(json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": sub, "prompt": "hi from below"}).encode())
        self.assertEqual(self.entries("po")[0]["text"], "hi from below")

    def test_a_broken_state_denies_pre_tool_use_and_lets_other_events_go_on(self):
        with open(os.path.join(self.proj, "pm", "state.json"), "w") as f:
            f.write("{nope")
        out = self.run_ev("PreToolUse", tool_name="Read", tool_input={"file_path": "x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("project guard failed", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.run_ev("PostToolUse", tool_name=WFE + "design_status", tool_input={}, tool_response={}))


class OtherFolderTests(common.TempCase):
    def test_a_room_folder_behaves_as_before(self):
        self.make_room()
        text = "Chọn P1-W-2, vì tường dày 0,8 mm"
        out = hooks.run_event(json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": self.room, "session_id": "s9", "prompt": text}).encode())
        self.assertIsNone(out)
        self.assertEqual(ledger.read(ledger.room_po_log(self.room))[-1]["text"], text)
        self.assertFalse(os.path.exists(os.path.join(self.room, "pm")))

    def test_a_folder_with_a_room_json_is_never_a_project(self):
        self.make_room()
        os.makedirs(os.path.join(self.room, "pm"))
        with open(os.path.join(self.room, "pm", "state.json"), "w") as f:
            f.write("{}")
        out = hooks.run_event(json.dumps({"hook_event_name": "PreToolUse", "cwd": self.room, "tool_name": WFE + "call_tool", "tool_input": {}}).encode())
        self.assertNotIn("project guard", json.dumps(out))
        self.assertFalse(os.path.exists(os.path.join(self.room, "pm", "ledger.jsonl")))

    def test_a_folder_with_neither_returns_none_for_every_event(self):
        for event in hooks.HANDLERS:
            ev = {"hook_event_name": event, "cwd": self.tmp, "tool_name": WFE + "call_tool", "tool_input": {}, "prompt": "x"}
            self.assertIsNone(hooks.run_event(json.dumps(ev).encode()), event)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_the_command_line_hook_runs_in_a_project(self):
        proj = os.path.join(self.tmp, "p")
        os.makedirs(proj)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        subprocess.run([sys.executable, PM, "init"], cwd=proj, env=env, check=True, capture_output=True)
        p = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "hooks", "room_hook"), "SessionStart"], cwd=proj, env=env, capture_output=True, timeout=30,
                           input=json.dumps({"hook_event_name": "SessionStart", "cwd": proj}).encode())
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("PM project (SessionStart).", json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    import unittest
    unittest.main()
