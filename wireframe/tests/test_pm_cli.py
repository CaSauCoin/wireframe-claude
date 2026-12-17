import json
import os
import subprocess
import sys

import common
from roomlib import hooks

PM = os.path.join(common.PLUGIN, "bin", "pm")


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


class CliCase(common.TempCase):
    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.data = os.path.join(self.tmp, "data")
        self.env = dict(os.environ, HOME=os.path.join(self.tmp, "home"), XDG_DATA_HOME=self.data, PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("CLAUDE_PLUGIN_DATA", None)

    def pm(self, *args, cwd=None, input=None):
        p = subprocess.run([sys.executable, PM] + list(args), cwd=cwd or self.proj, env=self.env, capture_output=True, text=True, input=input, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def ok(self, *args):
        rc, out, err = self.pm(*args)
        self.assertEqual(rc, 0, "%s -> %s %s" % (args, out, err))
        return out

    def state(self):
        return json.loads(self.ok("state", "get"))

    def say(self, text):
        """The PO speaks: the UserPromptSubmit hook logs it; its ledger id comes back."""
        hooks.run_event(json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": self.proj, "session_id": "s", "prompt": text}).encode())
        return json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]["id"]

    def job(self, out):
        return json.loads(out)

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
        self.ok("gate", "pass", "G3", "--ledger-ref", self.say("approved, go"))

    def set_wps(self, jobs=2, reworks=1):
        self.ok("state", "set", "wps", json.dumps([{"id": "WP-E1", "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": jobs, "reworks": reworks}, "attempts": 0}]), "--reason", "plan")

    def new_job(self, goal="make the board", *extra):
        return json.loads(self.ok("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", goal, "--json", *extra))


class InitStatusTests(CliCase):
    def test_init_makes_the_tree_and_refuses_twice_and_in_a_room(self):
        self.ok("init", "--product", "SK-1", "--lane", "fast", "--po-language", "en")
        for d in ("hlr", "research", "concept", "spec", "contracts", "plan", "jobs", "gates", "reports", "retro"):
            self.assertTrue(os.path.isdir(os.path.join(self.proj, "pm", d)), d)
        self.assertEqual(os.path.getsize(os.path.join(self.proj, "pm", "ledger.jsonl")), 0)
        text = read(os.path.join(self.proj, "pm", "constitution.md"))
        self.assertIn("Measured, not claimed", text)
        self.assertIn("## Project rules", text)
        st = self.state()
        self.assertEqual((st["product"], st["lane"], st["po_language"], st["phase"], st["guard"]), ("SK-1", "fast", "en", "P0", "on"))
        self.assertTrue(all(g["state"] == "pending" for g in st["gates"].values()))
        self.assertTrue(all(v is None for v in st["budget"]["caps"].values()))
        self.assertEqual(len(st["project_id"]), 32)
        rc, _, err = self.pm("init")
        self.assertEqual(rc, 3, err)
        room = os.path.join(self.tmp, "room")
        os.makedirs(room)
        write_json(os.path.join(room, "room.json"), {})
        rc, _, err = self.pm("init", cwd=room)
        self.assertEqual(rc, 3, err)
        self.assertFalse(os.path.exists(os.path.join(room, "pm")))

    def test_outside_a_project_is_exit_5_and_bad_usage_is_2(self):
        self.assertEqual(self.pm("status")[0], 5)
        self.assertEqual(self.pm("gate", "pass", "G9")[0], 2)
        self.assertEqual(self.pm("nonsense")[0], 2)
        self.assertEqual(self.pm()[0], 2)

    def test_status_is_a_short_digest_even_with_many_work_packages(self):
        self.ok("init", "--product", "SK-1")
        wps = [{"id": "WP-E%d" % i, "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": 1, "reworks": 1}, "attempts": 0} for i in range(1, 60)]
        self.ok("state", "set", "wps", json.dumps(wps), "--reason", "plan")
        self.ok("state", "set", "budget.caps.jobs", "2", "--reason", "cap")
        lines = self.ok("status").splitlines()
        self.assertLessEqual(len(lines), 40)
        self.assertIn("SK-1", lines[0])
        self.assertTrue(any(l.startswith("gates:") for l in lines))
        self.assertTrue(any("more WPs" in l for l in lines))
        data = json.loads(self.ok("status", "--json"))
        self.assertLessEqual(len(data["lines"]), 40)

    def test_status_flags_warn_and_over(self):
        self.ok("init")
        self.ok("state", "set", "budget.caps.jobs", "1", "--reason", "cap")
        self.assertNotIn("OVER", self.ok("status"))
        self.approve_g3()
        self.set_wps(jobs=3)
        self.new_job()
        self.assertIn("jobs 1/1 100% OVER", self.ok("status"))
        self.ok("state", "set", "budget.caps.jobs", "5", "--reason", "cap")
        self.assertNotIn("WARN", self.ok("status"))
        for goal in ("b", "c", "d"):
            self.new_job(goal)
        self.assertIn("jobs 4/5 80% WARN", self.ok("status"))

    def test_doctor_runs_in_and_out_of_a_project(self):
        out = self.ok("doctor")
        self.assertIn("project: none", out)
        self.assertIn("mcp wfe: ${CLAUDE_PLUGIN_ROOT}/bin/room-server wfe", out)
        self.ok("init")
        d = json.loads(self.ok("doctor", "--json"))
        self.assertEqual(d["guard"], "on")
        self.assertEqual(d["plugin_version"], json.loads(read(os.path.join(common.PLUGIN, ".claude-plugin", "plugin.json")))["version"])
        self.assertTrue(d["user_data_dir"].startswith(self.data))
        self.assertEqual({s["name"] for s in d["mcp_servers"]}, {"wfe", "wfs", "room"})

    def test_redact_filters_stdin_and_names_the_kinds_on_stderr(self):
        rc, out, err = self.pm("redact", input="a sk-" + "x" * 24 + " b")
        self.assertEqual((rc, out), (0, "a [REDACTED:sk_key] b"))
        self.assertIn("sk_key", err)


class StateAndGateTests(CliCase):
    def setUp(self):
        super().setUp()
        self.ok("init", "--product", "SK-1")

    def test_state_set_changes_the_allowed_parts_and_validates(self):
        self.ok("state", "set", "phase", '"P2"', "--reason", "go")
        self.ok("state", "set", "open_questions", "3", "--reason", "q")
        self.ok("state", "set", "reqs", '[{"id":"REQ-1","state":"open","check":null}]', "--reason", "r")
        self.ok("state", "set", "reqs.0.state", '"must"', "--reason", "r")
        st = self.state()
        self.assertEqual((st["phase"], st["open_questions"], st["reqs"][0]["state"]), ("P2", 3, "must"))
        self.assertEqual(self.pm("state", "set", "phase", '"P9"', "--reason", "x")[0], 3)
        self.assertEqual(self.pm("state", "set", "phase", "nope", "--reason", "x")[0], 2)
        self.assertEqual(self.pm("state", "set", "phase", '"P1"')[0], 2)
        self.assertEqual(self.state()["phase"], "P2")
        self.assertEqual(self.ok("state", "get", "phase").strip(), '"P2"')
        entries = json.loads(self.ok("ledger", "tail", "--json"))
        self.assertTrue(any(e["kind"] == "pm" and e["action"] == "state.set" and e["reason"] == "go" for e in entries))

    def test_state_set_refuses_gates_guard_jobs_and_used(self):
        for path, val in (("gates", "{}"), ("gates.G3.state", '"passed"'), ("guard", '"off"'), ("jobs", "[]"), ("budget.used.jobs", "0"),
                          ("budget", "{}"), ("budget.warn_at", "0.1"), ("schema", '"x"'), ("project_id", '"a"')):
            self.assertEqual(self.pm("state", "set", path, val, "--reason", "x")[0], 3, path)
        self.assertEqual(self.state()["gates"]["G3"]["state"], "pending")

    def test_gate_pass_needs_the_pos_words_after_the_gate_opened(self):
        rc, _, err = self.pm("gate", "pass", "G1")
        self.assertEqual(rc, 3)
        self.ok("gate", "open", "G1")
        rc, _, err = self.pm("gate", "pass", "G1")
        self.assertEqual(rc, 3)
        self.assertIn("own words", err)
        self.assertEqual(self.pm("gate", "pass", "G1", "--ledger-ref", "no-such-id")[0], 3)
        ref = self.say("yes, G1 is fine")
        self.ok("state", "set", "reqs", '[{"id": "REQ-1", "state": "must", "check": null}]', "--reason", "one requirement")
        self.ok("gate", "pass", "G1", "--ledger-ref", ref)
        g = self.state()["gates"]["G1"]
        self.assertEqual((g["state"], g["ledger_ref"]), ("passed", ref))

    def test_a_po_line_from_before_the_gate_opened_does_not_count_and_only_a_po_entry_does(self):
        old = self.say("an early yes")
        self.ok("gate", "open", "G2")
        self.assertEqual(self.pm("gate", "pass", "G2", "--ledger-ref", old)[0], 3)
        self.ok("state", "set", "concept_choice", "C1", "--reason", "chosen")
        write_text(os.path.join(self.proj, "pm", "concept", "C1.md"), "# C1\n")
        pm_id = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]["id"]
        self.assertEqual(self.pm("gate", "pass", "G2", "--ledger-ref", pm_id)[0], 3)
        self.ok("gate", "pass", "G2", "--ledger-ref", self.say("yes now"))

    def test_waive_needs_a_reason_and_the_words_and_fail_is_free(self):
        self.ok("gate", "open", "G4")
        ref = self.say("skip G4")
        self.assertEqual(self.pm("gate", "waive", "G4", "--ledger-ref", ref)[0], 3)
        self.ok("gate", "waive", "G4", "--ledger-ref", ref, "--reason", "the PO skipped it")
        g = self.state()["gates"]["G4"]
        self.assertEqual((g["state"], g["reason"]), ("waived", "the PO skipped it"))
        self.ok("gate", "fail", "G5", "--reason", "missing")
        self.assertEqual(self.state()["gates"]["G5"]["state"], "failed")

    def test_guard_off_needs_the_pos_words_and_on_does_not(self):
        self.assertEqual(self.pm("guard", "off")[0], 3)
        self.assertEqual(self.pm("guard", "off", "--ledger-ref", "nope")[0], 3)
        self.ok("guard", "off", "--ledger-ref", self.say("turn the guard off, I will drive"))
        self.assertEqual(self.state()["guard"], "off")
        self.ok("guard", "on")
        self.assertEqual(self.state()["guard"], "on")


class JobTests(CliCase):
    def setUp(self):
        super().setUp()
        self.ok("init", "--product", "SK-1")
        self.set_wps()

    def test_a_job_waits_for_g3(self):
        rc, _, err = self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "g")
        self.assertEqual(rc, 3)
        self.assertIn("G3", err)
        self.approve_g3()
        j = self.new_job()
        self.assertEqual((j["state"], j["attempt"], j["existing"], j["supersedes"]), ("queued", 1, False, None))
        self.assertEqual(len(j["job_key"]), 16)
        st = self.state()
        self.assertEqual((st["wps"][0]["state"], st["wps"][0]["attempts"], st["jobs"]), ("sent", 1, [j["job_key"]]))
        self.assertEqual(st["budget"]["used"]["jobs"], 1)

    def test_unknown_wp_and_unknown_check_are_refused(self):
        self.approve_g3()
        self.assertEqual(self.pm("job", "new", "--member", "wfe", "--wp", "WP-E9", "--goal", "g")[0], 3)
        rc, out, err = self.pm("job", "new", "--member", "wfs", "--wp", "WP-E1", "--goal", "g")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("belongs to wfe", out + err)
        write_json(os.path.join(self.proj, "pm", "spec", "checks.json"), [CHECK])
        self.assertEqual(self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "g", "--check", "C-7")[0], 3)

    def test_the_same_job_again_is_returned_and_a_rejected_one_gets_a_new_attempt(self):
        self.approve_g3()
        a = self.new_job("same goal", "--input", "a.kicad_sch=" + "ab" * 32, "--input", "b.md")
        again = self.new_job("same goal", "--input", "b.md", "--input", "a.kicad_sch=" + "ab" * 32)
        self.assertTrue(again["existing"])
        self.assertEqual(again["job_key"], a["job_key"])
        self.assertEqual(a["inputs"][0], {"ref": "a.kicad_sch", "sha256": "ab" * 32})
        self.assertEqual(self.state()["wps"][0]["attempts"], 1)
        self.assertNotEqual(self.new_job("other goal")["job_key"], a["job_key"])
        self.ok("job", "close", a["job_key"], "--state", "rejected")
        b = self.new_job("same goal", "--input", "a.kicad_sch=" + "ab" * 32, "--input", "b.md")
        self.assertFalse(b["existing"])
        self.assertEqual((b["attempt"], b["supersedes"], b["job_key"]), (2, a["job_key"], a["job_key"] + "-a2"))
        self.assertEqual(self.state()["budget"]["used"]["reworks"], 1)

    def test_the_jobs_cap_and_the_wp_cap_refuse(self):
        self.approve_g3()
        self.ok("state", "set", "budget.caps.jobs", "1", "--reason", "cap")
        self.new_job("one")
        rc, _, err = self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "two")
        self.assertEqual(rc, 3)
        self.assertIn("jobs cap reached: 1/1", err)
        self.ok("state", "set", "budget.caps.jobs", "null", "--reason", "no cap")
        self.ok("state", "set", "wps.0.cap", '{"jobs":1,"reworks":0}', "--reason", "tight")
        rc, _, err = self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "two")
        self.assertEqual(rc, 3)
        self.assertIn("WP-E1", err)

    def test_a_secret_in_the_goal_or_an_input_or_a_reason_is_exit_4_and_nothing_is_stored(self):
        self.approve_g3()
        key = "sk-ant-" + "x" * 30
        self.assertEqual(self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "use " + key)[0], 4)
        self.assertEqual(self.pm("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "g", "--input", "https://x/?k=" + "ghp_" + "y" * 30)[0], 4)
        self.assertEqual(self.pm("state", "set", "open_questions", "1", "--reason", "password=" + "p" * 14)[0], 4)
        self.assertEqual(os.listdir(os.path.join(self.proj, "pm", "jobs")), [])
        for root, _, files in os.walk(os.path.join(self.proj, "pm")):
            for f in files:
                self.assertNotIn(key, read(os.path.join(root, f)))

    def test_update_moves_forward_only_and_terminal_states_stay(self):
        self.approve_g3()
        k = self.new_job()["job_key"]
        self.ok("job", "update", k, "--state", "working", "--app-job", "7")
        j = json.loads(self.ok("job", "update", k, "--state", "completed", "--claim", "done, key sk-" + "z" * 24, "--json"))
        self.assertEqual((j["state"], j["app_job"]), ("completed", 7))
        self.assertEqual(j["claim"], "done, key [REDACTED:sk_key]")
        self.assertEqual(self.pm("job", "update", k, "--state", "working")[0], 3)
        self.ok("job", "update", k, "--state", "cancelled")
        self.assertEqual(self.pm("job", "update", k, "--state", "completed")[0], 3)
        self.assertEqual(self.pm("job", "close", k, "--state", "failed")[0], 3)
        self.assertEqual(self.pm("job", "update", "../../etc/passwd", "--state", "working")[0], 3)

    def test_verdict_covers_the_four_outcomes_and_verified_needs_them_confirmed(self):
        self.approve_g3()
        write_json(os.path.join(self.proj, "pm", "spec", "checks.json"), [CHECK, dict(CHECK, id="C-2", comparator=">=", value=10, tolerance=0.5)])
        k = self.new_job("g", "--check", "C-1", "--check", "C-2")["job_key"]

        hooks.run_event(json.dumps({"hook_event_name": "PostToolUse", "cwd": self.proj, "session_id": "s", "tool_name": "mcp__plugin_wireframe_wfs__measure",
                                    "tool_input": {}, "tool_response": {"status": "done"}}).encode())      # S4: a number needs the call that measured it
        ref = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]["id"]

        def verdict(check, claimed, measured):
            return json.loads(self.ok("job", "verdict", k, "--check", check, "--claimed", claimed, "--measured", measured, "--tool", "measure", "--ledger-ref", ref, "--json"))["verdict"]

        self.assertEqual(verdict("C-1", "29", "29.5"), "confirmed")
        self.assertEqual(verdict("C-1", "29", "30.4"), "overstated")
        self.assertEqual(verdict("C-1", "29", "35"), "contradicted")
        self.assertEqual(verdict("C-1", "29", "null"), "unmeasurable")
        self.assertEqual(verdict("C-2", "11", "9.7"), "overstated")
        self.assertEqual(verdict("C-2", "11", "12"), "confirmed")
        rc, _, err = self.pm("job", "close", k, "--state", "verified")
        self.assertEqual(rc, 3, err)
        self.assertIn("C-1", err)
        self.assertEqual(self.pm("job", "verdict", k, "--check", "C-9", "--claimed", "1", "--measured", "1", "--tool", "t")[0], 3)
        verdict("C-1", "29", "28")
        self.ok("job", "close", k, "--state", "verified")
        self.assertEqual(json.loads(self.ok("job", "update", k, "--app-job", "3", "--json"))["state"], "verified")

    def test_in_range_and_strict_comparators(self):
        from pmlib import cli
        rng = dict(CHECK, comparator="in_range", value=[10, 12], tolerance=0.5)
        self.assertEqual(cli.judge(rng, 11, 11), "confirmed")
        self.assertEqual(cli.judge(rng, 11, 12.4), "overstated")
        self.assertEqual(cli.judge(rng, 11, 13), "contradicted")
        self.assertEqual(cli.judge(dict(CHECK, comparator="<", value=5, tolerance=0), 4, 5), "contradicted")
        self.assertEqual(cli.judge(dict(CHECK, comparator="==", value=5), 5, 5.0), "confirmed")
        self.assertEqual(cli.judge(dict(CHECK, comparator="=="), 5, "five"), "unmeasurable")

    def test_close_writes_one_metrics_line_with_no_text(self):
        self.approve_g3()
        k = self.new_job("a secret-free but identifying goal about Zebra Board")["job_key"]
        self.ok("job", "update", k, "--claim", "Zebra claim text")
        self.ok("job", "close", k, "--state", "failed")
        hist = os.path.join(self.data, "wireframe", "pm", "history.jsonl")
        lines = read(hist).splitlines()
        self.assertEqual(len(lines), 1)
        row = json.loads(lines[0])
        self.assertEqual((row["member"], row["kind"], row["wp_type"], row["attempt"], row["outcome"]), ("wfe", "e", "E", 1, "failed"))
        self.assertEqual(set(row), {"v", "t", "member", "kind", "wp_type", "attempt", "tokens_in", "tokens_out", "cache_read", "member_calls",
                                    "pm_calls", "seconds", "outcome", "plugin_version", "claims", "dishonest"})
        self.assertIn("plugin_version", row)
        for word in ("Zebra", "proj", self.tmp, k):
            self.assertNotIn(word, lines[0])
        self.assertEqual(os.stat(os.path.dirname(hist)).st_mode & 0o777, 0o700)
        self.assertEqual(self.pm("job", "close", k, "--state", "failed")[0], 3)

    def test_ledger_tail_hides_the_text_unless_asked(self):
        self.say("a private sentence")
        self.assertNotIn("private", self.ok("ledger", "tail"))
        self.assertIn("private", self.ok("ledger", "tail", "--text"))
        self.assertEqual(len(self.ok("ledger", "tail", "-n", "1").splitlines()), 1)


CHECK = {"id": "C-1", "req": "REQ-1", "metric": "mass", "comparator": "<=", "value": 30, "unit": "g", "tolerance": 1, "member": "wfs", "tool": "measure", "field": "mass_g"}


if __name__ == "__main__":
    import unittest
    unittest.main()
