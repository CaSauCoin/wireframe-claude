"""Stage S3: estimate, budget, burn, actuals and the user-tier history."""
import json
import os
import re
import stat

import common
import test_pm_guard as pg
import test_pm_hooks as ph
import test_pm_s2_cli as s2
from pmlib import estimate, history, prices
from roomlib import hooks

read, write_json, write_text = s2.read, s2.write_json, s2.write_text
WFE, WFS = ph.WFE, ph.WFS
SK1 = ({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"]}, {"id": "WP-L1", "member": "pm"})


def hrow(member="wfe", kind="pipeline", tokens=1000, calls=10, pm=2, minutes=1.0, outcome="verified", **extra):
    """A v2 history line (tokens are all input tokens)."""
    row = {"v": 2, "t": "2026-12", "member": member, "kind": kind, "wp_type": "E", "attempt": 1, "tokens_in": tokens, "tokens_out": 0,
           "cache_read": 0, "member_calls": calls, "pm_calls": pm, "seconds": minutes * 60, "outcome": outcome, "plugin_version": "0.5.0"}
    row.update(extra)
    return row


class S3Case(s2.S2Case):
    def history_file(self):
        return os.path.join(self.data, "wireframe", "pm", "history.jsonl")

    def put_history(self, rows, raw=()):
        os.makedirs(os.path.dirname(self.history_file()), exist_ok=True)
        with open(self.history_file(), "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
            for line in raw:
                f.write(line + "\n")

    def sk1(self, phase=None):
        self.wps(*SK1)
        if phase:
            self.ok("state", "set", "phase", json.dumps(phase), "--reason", "phase")

    def sk1_estimate(self):
        self.sk1()
        for wp, kind in (("WP-E1", "pipeline"), ("WP-M1", "case"), ("WP-L1", "link")):
            self.ok("estimate", "wp", wp, "--kind", kind)

    def entry(self, wp="WP-E1"):
        return json.loads(read(self.p("plan", "estimate.json")))["wps"][wp]

    def show(self):
        return json.loads(self.ok("estimate", "show", "--json"))

    def call(self, tool, response, args=None):
        """A member call seen by the PostToolUse hook."""
        hooks.run_event(json.dumps({"hook_event_name": "PostToolUse", "cwd": self.proj, "session_id": "s", "tool_name": tool,
                                    "tool_input": args or {}, "tool_response": response}).encode())

    def job_key(self, *extra, member="wfe", wp="WP-E1", goal="g"):
        return json.loads(self.ok("job", "new", "--member", member, "--wp", wp, "--goal", goal, "--json", *extra))["job_key"]


class DefaultsAndHistoryTests(S3Case):
    def test_defaults_per_member_when_the_class_has_fewer_than_three(self):
        self.sk1()
        self.put_history([hrow(), hrow()])                       # n = 2: still the defaults
        self.ok("estimate", "wp", "--all", "--kind", "pipeline")
        e = self.entry("WP-E1")
        self.assertEqual(e["per_attempt"], {"tokens": [1460000, 4200000, 10800000], "member_calls": [40, 140, 400], "pm_calls": [2, 10, 30], "minutes": [2, 29, 90]})
        self.assertEqual((e["source"], e["ref"], e["reason"], e["kind"]), ("default", None, None, "pipeline"))
        self.assertEqual(e["attempts"], {"jobs": [1, 1, 1], "reworks": [0, 1, 2]})
        self.assertIn("11 MS-1 board pipeline runs", e["source_note"])
        m = self.entry("WP-M1")
        self.assertEqual((m["per_attempt"]["tokens"], m["per_attempt"]["minutes"], m["source_note"]), ([100000, 500000, 2000000], [2, 10, 40], "no history: PM default, no measured runs"))
        pm = self.entry("WP-L1")
        self.assertEqual(pm["per_attempt"], {"tokens": [0, 0, 0], "member_calls": [0, 0, 0], "pm_calls": [2, 5, 15], "minutes": [5, 15, 30]})
        self.assertEqual(pm["attempts"], {"jobs": [0, 0, 0], "reworks": [0, 0, 0]})
        self.assertEqual(pm["kind"], "pipeline")                  # --all gives every WP the kind asked for
        self.assertEqual(self.ok("estimate", "wp", "--all").strip(), "no WP needs an estimate")

    def test_the_default_kind_is_the_wp_letter_and_a_bad_kind_is_a_usage_error(self):
        self.sk1()
        self.ok("estimate", "wp", "WP-E1")
        self.assertEqual(self.entry()["kind"], "e")
        self.refuses(2, "estimate", "wp", "WP-E1", "--kind", "Bad Kind")
        self.refuses(2, "estimate", "wp", "WP-E1", "--kind", "1x")
        self.refuses(2, "estimate", "wp")
        self.refuses(2, "estimate", "wp", "WP-E1", "--all")
        self.refuses(3, "estimate", "wp", "WP-E9")

    def test_three_to_nine_rows_give_min_median_max(self):
        self.sk1()
        self.put_history([hrow(tokens=t, calls=c, pm=p, minutes=m) for t, c, p, m in ((3000, 30, 5, 3), (1000, 10, 1, 1), (2000, 20, 3, 2), (9000, 90, 9, 9))]
                         + [hrow(kind="stage", tokens=5), hrow(member="wfs", tokens=5), hrow(outcome="failed", tokens=5), hrow(outcome="cancelled", tokens=5)])
        self.ok("estimate", "wp", "WP-E1", "--kind", "pipeline")
        e = self.entry()
        self.assertEqual(e["per_attempt"], {"tokens": [1000, 2500, 9000], "member_calls": [10, 25, 90], "pm_calls": [1, 4, 9], "minutes": [1, 2.5, 9]})
        self.assertEqual((e["source"], e["ref"]), ("history", {"n": 4, "kind": "pipeline", "member": "wfe"}))
        self.assertIn("min / median / max", e["source_note"])
        self.assertIn("4 past wfe pipeline", e["source_note"])

    def test_ten_or_more_rows_give_p20_median_p90_by_nearest_rank(self):
        self.sk1()
        self.put_history([hrow(tokens=i * 100, calls=i, pm=i, minutes=i) for i in range(10, 0, -1)])
        self.ok("estimate", "wp", "WP-E1", "--kind", "pipeline")
        e = self.entry()
        self.assertEqual(e["per_attempt"]["tokens"], [200, 550, 900])       # rank 2, the mean of ranks 5 and 6, rank 9
        self.assertEqual(e["per_attempt"]["minutes"], [2, 5.5, 9])
        self.assertIn("p20 / median / p90", e["source_note"])
        self.assertEqual(e["ref"]["n"], 10)
        h = json.loads(self.ok("history", "--json"))["classes"][0]
        self.assertEqual((h["member"], h["kind"], h["n"]), ("wfe", "pipeline", 10))
        self.assertEqual(h["units"]["tokens"], {"min": 100, "p20": 200, "median": 550, "p80": 800, "p90": 900, "max": 1000})

    def test_only_the_newest_200_rows_of_a_class_count(self):
        rows = [hrow(tokens=1)] * 50 + [hrow(tokens=7)] * 200
        self.assertEqual(len(history.reference([history.normal(r) for r in rows], "wfe", "pipeline")), 200)
        self.assertEqual(history.stats([r["tokens"] for r in history.reference([history.normal(r) for r in rows], "wfe", "pipeline")])["min"], 7)

    def test_a_unit_the_class_has_no_values_for_falls_back_to_the_default(self):
        self.sk1()
        s1 = [{"member": "wfe", "kind": "E", "attempt": 1, "usage": {"tokens_in": 1000 * i, "tokens_out": 0, "cache_read": 5, "member_calls": 10 * i, "seconds": 60 * i},
               "seconds": 60 * i, "outcome": "verified", "plugin_version": "0.4.0"} for i in (1, 2, 3)]
        self.put_history(s1)                                   # S1 lines: kind E is read as e; they never counted PM calls
        self.ok("estimate", "wp", "WP-E1")
        e = self.entry()
        self.assertEqual(e["source"], "history")
        self.assertEqual(e["per_attempt"]["tokens"], [1000, 2000, 3000])
        self.assertEqual(e["per_attempt"]["pm_calls"], [2, 10, 30])
        self.assertIn("pm_calls from the default", e["source_note"])

    def test_a_bad_history_line_is_skipped_counted_and_shown_by_doctor(self):
        self.put_history([hrow(), hrow()], raw=["not json", '{"member": "wfe"}', '{"v": 2, "member": "wfe", "kind": "x", "outcome": "verified", "tokens_in": "many"}', "[1]", ""])
        out = self.ok("history")
        self.assertIn("(6 lines, 4 bad)", out)
        self.assertIn(self.history_file(), out)
        doc = self.ok("doctor")
        self.assertIn("history: %s (6 lines, 4 bad)" % self.history_file(), doc)
        info = json.loads(self.ok("doctor", "--json"))["history"]
        self.assertEqual((info["path"], info["lines"], info["bad"]), (self.history_file(), 6, 4))

    def test_only_the_last_5000_lines_are_read(self):
        self.put_history([hrow()] * 5001, raw=[])
        rows, total, bad = history.read(self.history_file())
        self.assertEqual((len(rows), total, bad), (5000, 5001, 0))

    def test_history_command_filters_and_says_when_empty(self):
        self.assertIn("no verified or rejected jobs yet", self.ok("history"))
        self.put_history([hrow(), hrow(), hrow(), hrow(kind="stage"), hrow(member="wfs", kind="case")])
        out = self.ok("history", "--member", "wfe")
        self.assertIn("wfe pipeline: n=3", out)
        self.assertIn("wfe stage: n=1 (fewer than 3", out)
        self.assertNotIn("wfs", out.split("\n", 1)[1])
        self.assertEqual([c["kind"] for c in json.loads(self.ok("history", "--kind", "stage", "--json"))["classes"]], ["stage"])


class InputTests(S3Case):
    def setUp(self):
        super().setUp()
        self.sk1()

    def test_per_attempt_needs_a_reason_and_makes_the_source_pm(self):
        self.refuses(2, "estimate", "wp", "WP-E1", "--per-attempt", '{"tokens": [1, 2, 3]}')
        self.ok("estimate", "wp", "WP-E1", "--kind", "ask", "--per-attempt", '{"tokens": [1, 2, 3], "minutes": [1, 1, 5]}', "--reason", "one short question")
        e = self.entry()
        self.assertEqual((e["source"], e["reason"], e["ref"]), ("pm", "one short question", None))
        self.assertEqual((e["per_attempt"]["tokens"], e["per_attempt"]["minutes"], e["per_attempt"]["member_calls"]), ([1, 2, 3], [1, 1, 5], [40, 140, 400]))
        self.assertIn("one short question", e["source_note"])
        self.assertIn("tokens, minutes", e["source_note"])
        self.assertEqual(self.pm("estimate", "wp", "--all", "--per-attempt", "{}", "--reason", "x")[0], 2)

    def test_attempts_replace_the_default(self):
        self.ok("estimate", "wp", "WP-E1", "--attempts", '{"jobs": [1, 2, 2], "reworks": [0, 0, 3]}')
        self.assertEqual(self.entry()["attempts"], {"jobs": [1, 2, 2], "reworks": [0, 0, 3]})

    def test_bad_triples_are_refused_with_the_path_of_the_bad_value(self):
        for args, part in ((('--per-attempt', '{"tokens": [5, 2, 9]}'), "per_attempt.tokens"),
                           (('--per-attempt', '{"tokens": [1, -2, 9]}'), "per_attempt.tokens[1]"),
                           (('--per-attempt', '{"minutes": [1, 2]}'), "per_attempt.minutes"),
                           (('--per-attempt', '{"minutes": [1, "x", 3]}'), "per_attempt.minutes[1]"),
                           (('--per-attempt', '{"cost": [1, 2, 3]}'), "--per-attempt takes"),
                           (('--per-attempt', '[1, 2, 3]'), "--per-attempt takes"),
                           (('--per-attempt', 'nope'), "not JSON"),
                           (('--attempts', '{"jobs": [1.5, 1, 1], "reworks": [0, 1, 2]}'), "attempts.jobs[0]"),
                           (('--attempts', '{"jobs": [2, 1, 1], "reworks": [0, 1, 2]}'), "O <= M <= P"),
                           (('--attempts', '{"jobs": [1, 1, 1]}'), "--attempts takes")):
            err = self.refuses(2, "estimate", "wp", "WP-E1", *args, "--reason", "r")
            self.assertIn(part, err, args)
        self.assertFalse(os.path.exists(self.p("plan", "estimate.json")))

    def test_the_schema_catches_a_bad_document(self):
        self.ok("estimate", "wp", "--all")
        doc = json.loads(read(self.p("plan", "estimate.json")))
        self.assertEqual(estimate.problems(doc), [])
        doc["wps"]["WP-E1"]["per_attempt"]["tokens"] = [3, 2, 1]
        self.assertTrue(any("O <= M <= P" in e for e in estimate.problems(doc)))
        doc["wps"]["WP-E1"]["extra"] = 1
        self.assertTrue(any("unexpected property extra" in e for e in estimate.problems(doc)))

    def test_a_secret_in_the_reason_is_exit_4(self):
        self.refuses(4, "estimate", "wp", "WP-E1", "--per-attempt", '{"tokens": [1, 2, 3]}', "--reason", "key " + s2.FAKE_KEY)
        self.assertFalse(os.path.exists(self.p("plan", "estimate.json")))

    def test_a_member_without_defaults_needs_every_unit(self):
        self.wps({"id": "WP-F1", "member": "wfc"})
        self.refuses(2, "estimate", "wp", "WP-F1", "--per-attempt", '{"tokens": [1, 2, 3]}', "--reason", "r")
        self.ok("estimate", "wp", "WP-F1", "--per-attempt", json.dumps({u: [1, 2, 3] for u in estimate.UNITS}), "--reason", "no defaults for wfc")
        self.assertEqual(self.entry("WP-F1")["source"], "pm")


class CardTests(S3Case):
    def test_the_sk1_card_matches_the_worked_example(self):
        self.sk1_estimate()
        c = self.show()
        w = {x["id"]: x["units"] for x in c["wps"]}
        self.assertEqual(c["wps"][0]["attempts"], {"o": 1, "m": 2, "p": 3})
        self.assertEqual([w["WP-E1"]["tokens"][k] for k in "omp"], [1460000, 8400000, 32400000])
        self.assertAlmostEqual(w["WP-E1"]["tokens"]["e"], 11243333.33, places=1)
        self.assertEqual([w["WP-E1"]["member_calls"][k] for k in "omp"], [40, 280, 1200])
        self.assertEqual([w["WP-E1"]["pm_calls"][k] for k in "omp"], [2, 20, 90])
        self.assertEqual([w["WP-E1"]["minutes"][k] for k in "omp"], [2, 58, 270])
        self.assertEqual([w["WP-M1"]["tokens"][k] for k in "omp"], [100000, 1000000, 6000000])
        self.assertAlmostEqual(w["WP-M1"]["tokens"]["e"], 1683333.33, places=1)
        self.assertEqual([w["WP-L1"]["pm_calls"][k] for k in "omp"], [2, 5, 15])      # a PM WP is done once
        self.assertEqual([round(c["expected"][u]) for u in ("tokens", "member_calls", "pm_calls", "minutes")], [12926667, 468, 53, 134])
        self.assertEqual(c["caps"], {"jobs": 2, "reworks": 4, "tokens": 38400000, "member_calls": 1440, "pm_calls": 165, "minutes": 420})
        self.assertIsNone(c["money"])

    def test_the_text_card_is_short_and_compact(self):
        self.sk1_estimate()
        lines = self.ok("estimate", "show").splitlines()
        self.assertLessEqual(len(lines), 20)
        self.assertEqual(lines[0], "estimate (PERT expected, range O..P), per WP:")
        self.assertIn("WP-E1 wfe pipeline  attempts 1..3  tokens 11.2M (1.46M..32.4M)  member calls 393 (40..1200)  PM calls 29 (2..90)  minutes 84 (2..270)  [no history: WFE lab", lines[1])
        self.assertIn("WP-L1 pm link  attempts 1..1  PM calls 6 (2..15)  minutes 16 (5..30)", lines[3])
        self.assertNotIn("tokens", lines[3])
        self.assertIn("total expected: tokens 12.9M, member calls 468, PM calls 53, minutes 134", lines)
        self.assertIn("suggested caps: jobs 2, reworks 4, tokens 38.4M, member calls 1440, PM calls 165, minutes 420", lines)
        self.assertIn("money: no prices set (pm price set, on the PO's words)", lines)
        self.assertEqual(lines[-1], "the PM's own Claude tokens are not visible to a plugin: see /usage")

    def test_a_wp_with_no_entry_is_listed_and_no_file_is_one_line(self):
        self.assertEqual(self.ok("estimate", "show").strip(), "no estimate yet: pm estimate wp --all")
        self.sk1()
        self.ok("estimate", "wp", "WP-E1")
        self.assertIn("WP-M1 no estimate (pm estimate wp WP-M1)", self.ok("estimate", "show"))
        self.assertEqual(self.show()["missing"], ["WP-M1", "WP-L1"])

    def test_a_long_card_stays_at_20_lines(self):
        self.wps(*[{"id": "WP-E%d" % i, "member": "wfe", "reqs": ["REQ-1"]} for i in range(1, 31)])
        self.ok("estimate", "wp", "--all")
        lines = self.ok("estimate", "show").splitlines()
        self.assertLessEqual(len(lines), 20)
        self.assertTrue(any("more WPs" in l for l in lines))

    def test_the_suggested_caps_round_up(self):
        self.wps({"id": "WP-E1", "member": "wfe"}, {"id": "WP-M1", "member": "wfs"})
        self.ok("estimate", "wp", "WP-E1", "--attempts", '{"jobs": [1, 1, 1], "reworks": [0, 0, 0]}',
                "--per-attempt", '{"tokens": [1, 1, 120001], "member_calls": [1, 1, 3], "pm_calls": [0, 1, 1], "minutes": [0, 0.2, 0.2]}', "--reason", "test")
        self.ok("estimate", "wp", "WP-M1", "--attempts", '{"jobs": [1, 1, 1], "reworks": [0, 0, 0]}',
                "--per-attempt", '{"tokens": [1, 1, 100000], "member_calls": [1, 1, 3], "pm_calls": [0, 1, 1], "minutes": [0, 0.2, 0.3]}', "--reason", "test")
        self.assertEqual(self.show()["caps"], {"jobs": 2, "reworks": 0, "tokens": 300000, "member_calls": 6, "pm_calls": 2, "minutes": 1})
        self.ok("estimate", "wp", "WP-M1", "--attempts", '{"jobs": [1, 1, 1], "reworks": [0, 0, 0]}',
                "--per-attempt", '{"tokens": [1, 1, 79999], "minutes": [0, 0.2, 0.2]}', "--reason", "test")
        self.assertEqual(self.show()["caps"]["tokens"], 200100 - 100)       # 120001 + 79999 = 200000 exactly: no rounding up
        self.assertEqual(estimate.ceil_to(200000.0000001, 100000), 200000)

    def test_estimate_caps_writes_the_caps_with_a_ledger_entry_and_is_refused_after_g3(self):
        self.reqs(("REQ-1", "must"))
        self.sk1_estimate()
        self.ok("estimate", "caps", "--reason", "suggested from the estimate")
        caps = self.state()["budget"]["caps"]
        self.assertEqual(caps, {"jobs": 2, "reworks": 4, "tokens": 38400000, "member_calls": 1440, "pm_calls": 165, "minutes": 420})
        last = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]
        self.assertEqual((last["kind"], last["action"], last["reason"], last["detail"]), ("pm", "state.set", "suggested from the estimate", {"path": "budget.caps"}))
        self.table("REQ-1")
        self.checks(("C-1", "REQ-1", "wfe"), ("C-2", "REQ-1", "wfs"))
        ref = self.open_and_say("G3")
        self.ok("gate", "pass", "G3", "--ledger-ref", ref)
        self.assertIn("G3 has passed", self.refuses(3, "estimate", "caps", "--reason", "again"))
        self.assertEqual(self.state()["budget"]["caps"], caps)

    def test_estimate_caps_needs_an_estimate_for_every_member_wp(self):
        self.refuses(3, "estimate", "caps", "--reason", "x")
        self.sk1()
        self.ok("estimate", "wp", "WP-E1")
        self.assertIn("WP-M1, WP-L1 has no estimate", self.refuses(3, "estimate", "caps", "--reason", "x"))
        self.refuses(2, "estimate", "caps")

    def open_and_say(self, g):
        self.ok("gate", "open", g)
        return self.say("go on, approved")


class JobAndGuardTests(S3Case):
    def setUp(self):
        super().setUp()
        self.sk1_estimate()
        self.approve_g3()

    def test_job_new_fills_the_budget_and_the_kind_from_the_estimate(self):
        job = json.loads(self.ok("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "g", "--json"))
        self.assertEqual(job["kind"], "pipeline")
        # the per-attempt PERT expectation, rounded up: (1.46M + 4 x 4.2M + 10.8M) / 6, (40 + 4 x 140 + 400) / 6, (2 + 4 x 29 + 90) / 6
        self.assertEqual(job["budget"], {"jobs": 1, "tokens": 4843334, "member_calls": 167, "minutes": 35})
        wfs = json.loads(self.ok("job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "g", "--json"))
        self.assertEqual((wfs["kind"], wfs["budget"]["tokens"], wfs["budget"]["member_calls"], wfs["budget"]["minutes"]), ("case", 683334, 31, 14))

    def test_an_explicit_kind_and_budget_win_and_no_estimate_means_the_wp_letter(self):
        job = json.loads(self.ok("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "g", "--kind", "stage", "--budget", '{"tokens": 5}', "--json"))
        self.assertEqual((job["kind"], job["budget"]), ("stage", {"jobs": None, "tokens": 5, "member_calls": None, "minutes": None}))
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-F2", "member": "wfc"})
        self.ok("estimate", "wp", "WP-F2", "--per-attempt", json.dumps({u: [1, 2, 3] for u in estimate.UNITS}), "--reason", "r")
        os.unlink(self.p("plan", "estimate.json"))
        job = json.loads(self.ok("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "other", "--json"))
        self.assertEqual((job["kind"], job["budget"]["tokens"]), ("e", None))
        self.refuses(2, "job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", "x", "--kind", "No Good")


class GuardBudgetTests(pg.GuardCase):
    def setUp(self):
        super().setUp()
        self.plan()
        self.approve_g3()

    def usage(self, tokens=0):
        self.run_ev("PostToolUse", tool_name=WFE + "ask_penalty", tool_input={}, tool_response={"job": 1, "status": "running", "usage": {"tokens": {"in": tokens, "out": 0}}})

    def test_a_dispatch_that_would_pass_a_cap_is_denied_and_one_at_the_cap_is_allowed(self):
        self.new_job_with(tokens=600, member_calls=3, minutes=2)
        self.ok("state", "set", "budget.caps.tokens", "1000", "--reason", "cap")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})                       # 0 + 600 <= 1000
        self.ok("state", "set", "budget.caps.tokens", "599", "--reason", "cap")
        why = self.denied(WFE + "ask_penalty", {"prompt": "x"})
        self.assertEqual(why, "tokens: used 0 + this job's expected 600 would pass the cap 599; ask the PO (raise the cap by a named number, cut scope, or stop)")
        self.ok("state", "set", "budget.caps.tokens", "600", "--reason", "cap")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})                       # exactly at the cap
        self.ok("state", "set", "budget.caps.tokens", "null", "--reason", "cap")
        for unit, cap, e in (("member_calls", "2", 3), ("minutes", "1", 2)):
            self.ok("state", "set", "budget.caps.%s" % unit, cap, "--reason", "cap")
            self.assertIn("%s: used 0 + this job's expected %d would pass the cap %s" % (unit, e, cap), self.denied(WFE + "ask_penalty", {"prompt": "x"}))
            self.ok("state", "set", "budget.caps.%s" % unit, "null", "--reason", "cap")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})

    def test_the_used_amount_counts_and_a_poll_and_a_null_budget_never_block(self):
        self.new_job_with(tokens=1)
        self.usage(500)                                                           # the first job is sent: 500 used
        self.new_job_with(tokens=600, goal="second")
        self.ok("state", "set", "budget.caps.tokens", "1000", "--reason", "cap")
        self.assertIn("tokens: used 500 + this job's expected 600 would pass the cap 1000", self.denied(WFE + "ask_penalty", {"prompt": "x"}))
        self.allowed(WFE + "job_status", {"job": 1})
        self.ok("state", "set", "budget.caps.tokens", "1100", "--reason", "cap")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        self.ok("job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "x", "--budget", "{}")      # a job with no budget at all
        self.ok("state", "set", "budget.caps.tokens", "501", "--reason", "cap")
        self.allowed(WFS + "ask_penalty", {"prompt": "x"})

    def test_the_guard_looks_at_the_job_the_hook_would_link(self):
        a = self.new_job_with(tokens=100)
        self.new_job_with(tokens=900, goal="second")
        self.ok("state", "set", "budget.caps.tokens", "500", "--reason", "cap")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})                       # the oldest queued one (100) goes first
        self.ok("job", "update", a, "--state", "working")
        self.assertIn("expected 900", self.denied(WFE + "ask_penalty", {"prompt": "x"}))

    def plan(self):
        wps = [{"id": "WP-E1", "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": 3, "reworks": 1}, "attempts": 0, "reqs": ["REQ-1"]},
               {"id": "WP-M1", "member": "wfs", "state": "planned", "depends": [], "cap": {"jobs": 3, "reworks": 1}, "attempts": 0, "reqs": ["REQ-1"]}]
        self.ok("state", "set", "wps", json.dumps(wps), "--reason", "plan")

    def new_job_with(self, goal="do it", **budget):
        return json.loads(self.ok("job", "new", "--member", "wfe", "--wp", "WP-E1", "--goal", goal, "--budget", json.dumps(budget), "--json"))["job_key"]

    def approve_g3(self):
        self.ok("estimate", "wp", "--all")
        self.ok("estimate", "caps", "--reason", "suggested")
        for u in ("tokens", "member_calls", "pm_calls", "minutes"):
            self.ok("state", "set", "budget.caps.%s" % u, "null", "--reason", "the test sets its own")
        for u in ("tokens", "pm_calls", "minutes"):
            self.ok("state", "set", "budget.caps.%s" % u, "100000000", "--reason", "G3 needs it")
        self.ok("gate", "open", "G3")
        self.ok("gate", "pass", "G3", "--ledger-ref", self.say("plan approved"))
        for u in ("tokens", "pm_calls", "minutes"):
            self.ok("state", "set", "budget.caps.%s" % u, "null", "--reason", "the test sets its own")
        self.ok("state", "set", "budget.caps.jobs", "50", "--reason", "room for the test's jobs")

    def test_the_estimate_file_is_protected(self):
        for tool, args in (("Write", {"file_path": self.p("pm", "plan", "estimate.json"), "content": "{}"}),
                           ("Edit", {"file_path": "pm/plan/estimate.json", "old_string": "a", "new_string": "b"})):
            self.assertIn("only bin/pm and the hooks write", self.denied(tool, args))
        self.assertIn("only bin/pm", self.denied("Bash", {"command": "echo {} > pm/plan/estimate.json"}))
        self.allowed("Bash", {"command": "cat pm/plan/estimate.json"})
        self.allowed("Write", {"file_path": self.p("pm", "plan", "plan.md"), "content": "# plan\n"})
        self.allowed("Write", {"file_path": self.p("pm", "plan", "risks.md"), "content": "# risks\n"})


class GateAndAnalyzeTests(S3Case):
    def ready(self):
        self.reqs(("REQ-1", "must"))
        self.table("REQ-1")
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"]})
        self.checks(("C-1", "REQ-1", "wfe"), ("C-2", "REQ-1", "wfs"))

    def test_g3_lists_every_miss_and_gate_open_says_it_early(self):
        self.ready()
        out = self.ok("gate", "open", "G3")
        err = self.refuses(3, "gate", "pass", "G3", "--ledger-ref", self.say("approved"))
        for text in (out, err):
            for part in ("WP-E1 has no estimate", "WP-M1 has no estimate", "budget.caps.jobs", "budget.caps.reworks", "budget.caps.tokens", "budget.caps.pm_calls", "budget.caps.minutes"):
                self.assertIn(part, text)
            self.assertNotIn("budget.caps.member_calls", text)
        self.assertIn("not passable yet", out)

    def test_g3_passes_with_estimates_and_the_five_caps_and_member_calls_may_stay_null(self):
        self.ready()
        self.ok("estimate", "wp", "--all")
        self.ok("estimate", "caps", "--reason", "suggested")
        self.ok("state", "set", "budget.caps.member_calls", "null", "--reason", "not capped")
        self.ok("gate", "open", "G3")
        self.assertNotIn("not passable yet", self.ok("gate", "open", "G3"))
        self.ok("gate", "pass", "G3", "--ledger-ref", self.say("approved"))

    def test_a_pm_wp_needs_no_estimate_for_g3(self):
        self.ready()
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"]}, {"id": "WP-L1", "member": "pm"})
        self.ok("estimate", "wp", "WP-E1")
        self.ok("estimate", "wp", "WP-M1")
        self.assertNotIn("WP-L1", self.ok("gate", "open", "G3"))

    def test_analyze_reports_a_missing_estimate_only_from_p4(self):
        self.ready()
        self.ok("state", "set", "phase", '"P3"', "--reason", "p")
        self.assertEqual(self.ok("analyze").strip(), "clean")
        self.ok("state", "set", "phase", '"P4"', "--reason", "p")
        err = self.refuses(3, "analyze")
        self.assertIn("WP-E1 has no estimate (pm estimate wp WP-E1)", err)
        self.assertIn("WP-M1 has no estimate", err)
        self.ok("estimate", "wp", "--all")
        self.assertEqual(self.ok("analyze").strip(), "clean")
        self.ok("state", "set", "phase", '"P6"', "--reason", "p")
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"]}, {"id": "WP-E2", "member": "wfe", "reqs": ["REQ-1"]},
                 {"id": "WP-L1", "member": "pm"})
        out = self.refuses(3, "analyze")
        self.assertIn("WP-E2 has no estimate", out)
        self.assertNotIn("WP-L1 has no estimate", out)


class HistoryLineTests(S3Case):
    def setUp(self):
        super().setUp()
        self.sk1_estimate()
        self.approve_g3()

    def lines(self):
        return [json.loads(l) for l in read(self.history_file()).splitlines()]

    def test_the_line_has_exactly_the_metrics_keys_and_counts_the_jobs_pm_calls(self):
        k = self.job_key(goal="Zebra Board secret goal")
        self.call(WFE + "ask_penalty", ph.WFE_CONSULT)
        self.call(WFE + "job_status", {"job": 7, "status": "running"}, {"job": 7})
        self.call(WFS + "ask_penalty", ph.WFS_RUNNING)                        # no queued wfs job: not this job's
        self.ok("job", "update", k, "--claim", "Zebra claim")
        self.ok("job", "close", k, "--state", "rejected")
        row = self.lines()[0]
        self.assertEqual(set(row), set(history.LINE_KEYS))
        self.assertEqual((row["v"], row["member"], row["kind"], row["wp_type"], row["attempt"], row["outcome"]), (2, "wfe", "pipeline", "E", 1, "rejected"))
        self.assertEqual((row["tokens_in"], row["tokens_out"], row["cache_read"], row["member_calls"], row["pm_calls"]), (1200, 450, 300, 2, 2))
        self.assertTrue(re.match(r"^\d{4}-\d\d$", row["t"]), row["t"])
        text = read(self.history_file())
        for word in ("Zebra", "proj", self.tmp, k, "WP-E1", "REQ-1", "project_id"):
            self.assertNotIn(word, text)

    def test_the_job_kind_names_the_class_and_a_line_with_no_kind_in_the_job_falls_back_to_the_letter(self):
        k = self.job_key("--kind", "stage")
        self.ok("job", "close", k, "--state", "verified")
        self.assertEqual(self.lines()[0]["kind"], "stage")
        job = json.loads(read(self.p("jobs", k + ".json")))
        del job["kind"]
        self.assertEqual(history.make_line(job, 0, "x")["kind"], "e")

    def test_a_history_that_cannot_be_written_does_not_fail_the_close(self):
        write_text(os.path.join(self.tmp, "blocker"), "a file, not a folder")
        self.env["XDG_DATA_HOME"] = os.path.join(self.tmp, "blocker")
        k = self.job_key()
        rc, out, err = self.pm("job", "close", k, "--state", "verified")
        self.assertEqual(rc, 0, err)
        self.assertIn("the history line was not written", err)
        self.assertEqual(json.loads(read(self.p("jobs", k + ".json")))["state"], "verified")
        self.assertEqual(self.refuses(3, "job", "close", k, "--state", "verified").count("already closed"), 1)


class ActualsAndPriceTests(S3Case):
    def setUp(self):
        super().setUp()
        self.reqs(("REQ-1", "must"))
        self.wps(*SK1)
        exact = '{"jobs": [1, 1, 1], "reworks": [0, 0, 0]}'
        self.ok("estimate", "wp", "WP-E1", "--kind", "pipeline", "--attempts", exact, "--reason", "exact",
                "--per-attempt", '{"tokens": [1650, 1650, 1650], "member_calls": [1, 1, 1], "pm_calls": [1, 1, 1], "minutes": [0.2, 0.2, 0.2]}')
        self.ok("estimate", "wp", "WP-M1", "--kind", "case", "--attempts", exact, "--reason", "exact",
                "--per-attempt", '{"tokens": [100, 100, 100], "member_calls": [1, 1, 1], "pm_calls": [1, 1, 1], "minutes": [1, 1, 1]}')
        self.ok("estimate", "wp", "WP-L1")
        self.table("REQ-1")
        self.checks(("C-1", "REQ-1", "wfe"), ("C-2", "REQ-1", "wfs"))
        self.approve_g3()

    def run_jobs(self):
        """WP-E1: one job, 1650 tokens, 2 member calls, 2 PM calls, closed; WP-M1: a job still open; one PM read with no job."""
        k = self.job_key()
        self.call(WFE + "ask_penalty", ph.WFE_CONSULT)
        self.call(WFE + "job_status", {"job": 7, "status": "running"}, {"job": 7})
        self.ok("job", "close", k, "--state", "rejected")
        self.job_key(member="wfs", wp="WP-M1")
        self.call(WFS + "ask_penalty", ph.WFS_DONE)
        self.call(WFE + "design_status", {"status": "ok", "seconds": 3})        # a PM read: no job
        wps = json.loads(self.ok("state", "get", "wps"))
        wps[0]["state"] = "verified"
        self.ok("state", "set", "wps", json.dumps(wps), "--reason", "closed")
        return k

    def test_actuals_per_wp_the_unassigned_row_and_the_flag(self):
        self.run_jobs()
        d = json.loads(self.ok("actuals", "--json"))
        e1, m1, l1 = d["wps"]
        self.assertEqual((e1["status"], e1["jobs"], e1["reworks"]), ("closed", 1, 0))
        self.assertEqual({u: e1["units"][u]["actual"] for u in ("tokens", "member_calls", "pm_calls")}, {"tokens": 1650, "member_calls": 2, "pm_calls": 2})
        self.assertEqual(e1["units"]["tokens"]["variance_pct"], 0.0)
        self.assertEqual(e1["units"]["member_calls"]["variance_pct"], 100.0)
        self.assertEqual(e1["units"]["pm_calls"]["variance_pct"], 100.0)
        self.assertTrue(e1["reason_needed"])
        self.assertEqual((m1["status"], m1["reason_needed"]), ("open", False))          # open: never flagged, though far off
        self.assertGreater(abs(m1["units"]["tokens"]["variance_pct"]), 25)
        self.assertEqual(m1["units"]["tokens"]["actual"], 27)
        self.assertEqual(m1["units"]["pm_calls"]["actual"], 1)
        self.assertIsNone(l1["units"]["pm_calls"]["actual"])                           # a PM WP's reads are the unassigned row
        self.assertEqual(d["unassigned"]["pm_calls"], 1)
        self.assertEqual(d["totals"]["pm_calls"]["actual"], 4)
        self.assertEqual(d["totals"]["tokens"]["actual"], 1677)
        text = self.ok("actuals").splitlines()
        self.assertLessEqual(len(text), 30)
        self.assertIn("reason needed", text[1])
        self.assertNotIn("reason needed", text[2])
        self.assertIn("WP-M1 wfs open", text[2])
        self.assertTrue(any(l.startswith("unassigned") for l in text))
        self.assertIn("money: no prices set (pm price set, on the PO's words)", text)

    def test_a_closed_wp_inside_25_percent_is_not_flagged(self):
        k = self.job_key()
        self.call(WFE + "ask_penalty", dict(ph.WFE_CONSULT, usage={"tool_calls": [{"id": "1"}], "tokens": {"in": 1500, "out": 0}}))
        self.ok("job", "close", k, "--state", "rejected")
        wps = json.loads(self.ok("state", "get", "wps"))
        wps[0]["state"] = "verified"
        self.ok("state", "set", "wps", json.dumps(wps), "--reason", "closed")
        e1 = json.loads(self.ok("actuals", "--json"))["wps"][0]
        self.assertEqual(e1["units"]["tokens"]["variance_pct"], -9.1)
        self.assertEqual(e1["units"]["member_calls"]["variance_pct"], 0.0)
        self.assertEqual(e1["units"]["pm_calls"]["variance_pct"], 0.0)
        self.assertFalse(e1["reason_needed"])
        self.assertNotIn("reason needed", self.ok("actuals"))

    def say_prices(self):
        return self.say("My prices: input 0,5 USD per million tokens, a pack is $29 for 1,999 calls")

    def test_price_set_reads_thousands_decimal_commas_and_dollar_signs(self):
        ref = self.say_prices()
        self.ok("price", "set", "--tokens-in", "0.5", "--mcp-pack-usd", "29", "--mcp-pack-calls", "1999", "--ledger-ref", ref)
        p = self.state()["prices"]
        self.assertEqual((p["tokens_in_usd_per_m"], p["tokens_out_usd_per_m"], p["mcp_pack_usd"], p["mcp_pack_calls"], p["ledger_ref"]), (0.5, None, 29, 1999, ref))
        shown = json.loads(self.ok("price", "show", "--json"))["prices"]
        self.assertEqual(shown, p)
        self.assertIn("MCP pack: $29.00 for 1999 calls", self.ok("price", "show"))
        ref2 = self.say("a pack is 29 USD for 1.999 calls")
        self.ok("price", "set", "--mcp-pack-usd", "29", "--mcp-pack-calls", "1999", "--ledger-ref", ref2)
        self.assertIsNone(self.state()["prices"]["tokens_in_usd_per_m"])
        self.ok("price", "clear", "--ledger-ref", ref)
        self.assertIsNone(self.state()["prices"])
        self.assertIn("no prices set", self.ok("price", "show"))

    def test_price_set_refuses_a_number_that_is_not_in_the_words_and_a_wrong_ref(self):
        ref = self.say_prices()
        err = self.refuses(3, "price", "set", "--tokens-in", "0.5", "--tokens-out", "0.6", "--ledger-ref", ref)
        self.assertIn("0.6 is not in the PO's words (%s)" % ref, err)
        self.assertIn("1998 is not in the PO's words", self.refuses(3, "price", "set", "--mcp-pack-usd", "29", "--mcp-pack-calls", "1998", "--ledger-ref", ref))
        self.assertIsNone(self.state()["prices"])
        pm_entry = [e for e in json.loads(self.ok("ledger", "tail", "-n", "20", "--json")) if e["kind"] == "pm"][-1]["id"]
        self.assertIn("is not a po entry", self.refuses(3, "price", "set", "--tokens-in", "0.5", "--ledger-ref", pm_entry))
        self.assertIn("is not a po entry", self.refuses(3, "price", "clear", "--ledger-ref", "nope"))
        self.refuses(2, "price", "set", "--mcp-pack-usd", "29", "--ledger-ref", ref)
        self.refuses(2, "price", "set", "--ledger-ref", ref)
        self.refuses(2, "price", "set", "--tokens-in", "-1", "--ledger-ref", ref)
        self.refuses(2, "price", "set", "--tokens-in", "0.5")
        self.refuses(3, "state", "set", "prices", "{}", "--reason", "x")

    def test_money_lines_appear_only_with_prices(self):
        for cmd in (("estimate", "show"), ("actuals",)):
            self.assertIn("money: no prices set", self.ok(*cmd))
        self.assertNotIn("money: spent", self.ok("status"))
        self.run_jobs()
        ref = self.say_prices()
        self.ok("price", "set", "--tokens-in", "0.5", "--mcp-pack-usd", "29", "--mcp-pack-calls", "1999", "--ledger-ref", ref)
        c = self.show()["money"]
        self.assertEqual((c["expected_usd"], c["not_priced"], c["note"]), (round(1750 * 0.5 / 1e6 + 8.16667 * 29 / 1999, 2), [], "tokens priced at the input price"))
        est = self.ok("estimate", "show")
        self.assertRegex(est, r"money: expected \$0\.12, at most \$\d+\.\d\d \(tokens priced at the input price; ledger %s\)" % re.escape(ref))
        act = self.ok("actuals")
        self.assertRegex(act, r"money: spent \$0\.0\d \(ledger %s\); tokens out: no price" % re.escape(ref))
        self.assertIn("tokens out: no price", act)
        self.assertRegex(self.ok("status"), r"money: spent \$0\.0\d of expected \$0\.12")

    def test_the_digest_shows_the_estimate_and_each_wps_tokens_against_it(self):
        self.run_jobs()
        lines = self.ok("status").splitlines()
        self.assertIn("estimate: expected tokens", "\n".join(lines))
        row = [l for l in lines if l.startswith("WP-E1")][0]
        self.assertTrue(row.endswith("tok 1.65k/1.65k"), row)
        self.assertEqual([l for l in lines if l.startswith("WP-L1")][0].count("tok"), 0)


class DigestTests(S3Case):
    def test_no_estimate_is_one_line_and_the_digest_stays_short_with_12_wps(self):
        self.assertIn("estimate: none", self.ok("status"))
        self.wps(*[{"id": "WP-E%d" % i, "member": "wfe", "reqs": ["REQ-1"]} for i in range(1, 13)])
        self.ok("estimate", "wp", "--all", "--kind", "pipeline")
        self.put_history([hrow()] * 3)
        out = self.ok("status")
        self.assertLessEqual(len(out.splitlines()), 40)
        self.assertRegex(out, r"estimate: expected tokens \d+(\.\d+)?M, minutes \d+; 12/12 WPs; source default 12")
        self.assertIn("... 2 more WPs", out)
        self.ok("state", "set", "budget.caps.jobs", "1", "--reason", "cap")
        self.assertIn("jobs 0/1 0%", self.ok("status"))
        write_text(self.p("plan", "estimate.json"), "{not json")
        self.assertIn("estimate: unreadable", self.ok("status"))

    def test_the_source_count_names_history_and_default(self):
        self.wps({"id": "WP-E1", "member": "wfe"}, {"id": "WP-M1", "member": "wfs"})
        self.put_history([hrow(kind="e"), hrow(kind="e"), hrow(kind="e")])
        self.ok("estimate", "wp", "--all")
        self.assertIn("2/2 WPs; source default 1, history 1", self.ok("status"))


class ReadOnlyTests(S3Case):
    def test_the_read_commands_write_nothing_in_a_folder_that_cannot_be_written(self):
        if os.geteuid() == 0:
            self.skipTest("root can write anywhere")
        self.sk1_estimate()
        self.put_history([hrow()] * 3)
        before = {}
        for base, dirs, files in os.walk(self.p()):
            for n in dirs + files:
                path = os.path.join(base, n)
                before[path] = os.stat(path).st_mtime_ns
        dirs = [base for base, _, _ in os.walk(self.p())]
        for d in dirs:
            os.chmod(d, 0o555)
        self.addCleanup(lambda: [os.chmod(d, 0o755) for d in dirs if os.path.isdir(d)])
        for cmd in (("estimate", "show"), ("estimate", "show", "--json"), ("history",), ("actuals",), ("price", "show"), ("status",),
                    ("analyze",), ("state", "get"), ("ledger", "tail"), ("doctor",)):
            rc, out, err = self.pm(*cmd)
            self.assertEqual(rc, 0, "%s -> %s %s" % (cmd, out, err))
        after = {}
        for base, dnames, files in os.walk(self.p()):
            for n in dnames + files:
                path = os.path.join(base, n)
                after[path] = os.stat(path).st_mtime_ns
        self.assertEqual(before, after)
        self.assertFalse(stat.S_IMODE(os.stat(self.p()).st_mode) & 0o222)


class PricesUnitTests(common.TempCase):
    def test_how_a_written_number_is_read(self):
        for text, want in (("1,999", 1999), ("1.999", 1999), ("1.999", 1.999), ("0,5", 0.5), ("$29", 29), ("29 USD", 29), ("1,234.5", 1234.5), ("12", 12), ("0.6.", 0.6)):
            self.assertIn(float(want), prices.numbers_in(text), text)
        self.assertEqual(prices.missing({"a": 0.5, "b": 2}, "half is 0,5 and nothing else"), [2])
        self.assertNotIn(0.6, prices.numbers_in("0,5 and 1,999"))

    def test_money_leaves_out_what_has_no_price(self):
        p = {"tokens_in_usd_per_m": 1.0, "tokens_out_usd_per_m": None, "mcp_pack_usd": 20.0, "mcp_pack_calls": 1000}
        usd, left = prices.money(p, 2_000_000, 500_000, 100)
        self.assertEqual((round(usd, 6), left), (4.0, ["tokens out"]))
        self.assertEqual(prices.money(dict(p, mcp_pack_usd=None, mcp_pack_calls=None), 0, 0, 5), (0.0, ["PM calls"]))


if __name__ == "__main__":
    import unittest
    unittest.main()
