"""Stage S4: member manifests, coordination, the verdict proof, the interface contract and the harness skeleton."""
import copy
import json
import os
import shutil
import time

import common
import test_pm_guard as pg
import test_pm_hooks as ph
import test_pm_s3 as s3
from pmlib import estimate, members, pguard
from roomlib import guard

read, write_json = s3.read, s3.write_json
WFE, WFS = ph.WFE, ph.WFS
WFC = "mcp__plugin_wireframe_wfc__"
FIX = os.path.join(common.FIXTURES, "harness")
TASKS = os.path.join(FIX, "tasks")
CONTRACT = {"schema": 1, "version": 1, "units": "mm",
            "board": {"outline": {"kind": "rect", "w": 60, "h": 40}, "thickness": 1.6, "origin": "bottom-left"},
            "holes": [{"id": "H1", "x": 3.5, "y": 3.5, "d": 3.2, "plated": False}],
            "keepouts": [{"id": "K1", "side": "top", "x": 0, "y": 30, "w": 10, "h": 10, "height_max": 0}],
            "fixed_parts": [{"ref": "J1", "what": "USB-C receptacle", "x": 0, "y": 20, "rot": 90, "side": "top"}],
            "connectors": [{"ref": "J1", "edge": "left", "offset": 20, "what": "USB-C"}],
            "heights": {"top_max": 8, "bottom_max": 2},
            "owners": {"outline": "wfs", "holes": "wfs", "keepouts": "wfs", "fixed_parts": "wfe", "connectors": "wfe", "heights": "wfs"},
            "notes": "one line"}


def manifest(**changes):
    with open(os.path.join(common.PLUGIN, "members", "wfe.json")) as f:
        m = json.load(f)
    m.update(changes)
    return m


class ManifestTests(common.TempCase):
    def test_every_manifest_validates_and_the_ids_are_the_known_members(self):
        self.assertEqual(members.problems_in(), [])
        self.assertEqual(members.ids(), ("wfc", "wfe", "wfs"))
        self.assertEqual(members.available(), ("wfe", "wfs"))
        wfc = members.get("wfc")
        self.assertEqual((wfc["status"], wfc["trust"], wfc["probation"], len(wfc["expected_checks"])), ("planned", "probation", {"suite_threshold": 1.0, "clean_jobs": 5}, 5))
        self.assertEqual(members.get("wfe")["trust"], "trusted")

    def test_a_broken_manifest_fails_with_its_file_name(self):
        d = os.path.join(self.tmp, "members")
        os.makedirs(d)
        write_json(os.path.join(d, "wfe.json"), manifest(surprise=1))
        with self.assertRaises(members.MemberError) as cm:
            members.load_dir(d)
        self.assertIn("wfe.json", str(cm.exception))
        self.assertIn("surprise", str(cm.exception))
        self.assertEqual(len(members.problems_in(d)), 1)
        write_json(os.path.join(d, "wfe.json"), manifest(status="maybe"))
        self.assertIn("wfe.json", members.problems_in(d)[0])
        write_json(os.path.join(d, "wfe.json"), manifest(id="wfs", server="wfs"))
        self.assertIn("does not match the file name", members.problems_in(d)[0])
        write_json(os.path.join(d, "wfe.json"), manifest(trust="probation"))
        self.assertIn("probation", members.problems_in(d)[0])
        with open(os.path.join(d, "wfe.json"), "w") as f:
            f.write("{nope")
        self.assertIn("wfe.json", members.problems_in(d)[0])

    def test_the_manifest_reads_cover_the_rooms_wfe_reads_and_the_old_pm_lists(self):
        for t in guard.WFE_READS:
            self.assertTrue(members.is_read("wfe", t), t)
        for t in ("design_status", "read_design", "pipeline_status", "list_commands", "list_projects", "is_busy", "job_status", "read_guide",
                  "list_design_tools", "wfe_wfs_link_status", "wfe_read_mechanical_result"):
            self.assertTrue(members.is_read("wfe", t), t)
        for t in ("app_status", "version", "measure", "inspect_design", "wfs_check_clearance", "wfs_check_interference", "wfs_wfe_link_status"):
            self.assertTrue(members.is_read("wfs", t), t)
        self.assertTrue(members.is_poll("wfs", "ask_penalty", {"job": "j"}))
        self.assertFalse(members.is_poll("wfs", "ask_penalty", {"prompt": "x"}))
        self.assertTrue(members.is_poll("wfe", "is_busy", {}))
        self.assertFalse(members.is_poll("wfe", "run_command", {"job": 1}))

    def test_estimate_defaults_come_from_the_manifests(self):
        self.assertEqual(members.defaults("wfe")[0]["tokens"], [1460000, 4200000, 10800000])
        self.assertEqual(members.defaults("wfs")[1], "no history: PM default, no measured runs")
        self.assertIsNone(members.defaults("wfc"))
        self.assertEqual(estimate.estimable(), ("wfe", "wfs", "pm"))
        self.assertEqual(estimate.defaults("pm")[1], "the PM's own reads")
        with self.assertRaises(ValueError):
            estimate.make_entry("wfc", "firmware", [])


class GuardClassTests(pg.GuardCase):
    """Every tool of the wfe and wfs manifests, walked through pguard.decide at G3 passed."""

    def setUp(self):
        super().setUp()
        self.plan()

    def sample(self, pattern):
        """A tool name that the pattern matches."""
        return pattern.lstrip("^").replace(".*", "x").rstrip("$")

    def test_each_class_of_tool_is_decided_as_before(self):
        for mid, prefix in (("wfe", WFE), ("wfs", WFS)):
            m = members.get(mid)
            reads = list(m["reads"]) + m["poll"]["tools"] + [v["tool"] for v in m["verify"]]
            late = list(m["after_g3"]["tools"]) + [self.sample(p) for p in m["after_g3"]["patterns"]]
            for t in reads:
                self.allowed(prefix + t, {})
            for t in late:
                self.assertIn("G3", self.denied(prefix + t, {}), t)
            for d in m["dispatch"]:
                self.assertIn("G3", self.denied(prefix + d["tool"], {"prompt": "x"}))
        self.denied(WFE + "set_parameter", {})                       # anything else of wfe: not the PM's
        self.denied(WFE + "call_tool", {})
        self.denied(WFS + "set_parameter", {})                       # a wfs writing tool
        self.approve_g3()
        for mid, prefix in (("wfe", WFE), ("wfs", WFS)):
            m = members.get(mid)
            for t in list(m["after_g3"]["tools"]) + [self.sample(p) for p in m["after_g3"]["patterns"]]:
                self.allowed(prefix + t, {})
            for d in m["dispatch"]:
                self.assertIn("pm job new --member %s" % mid, self.denied(prefix + d["tool"], {"prompt": "x"}))
                if d["tool"] in m["poll"]["dispatch_with_job_arg"]:
                    self.allowed(prefix + d["tool"], {"job": 3})    # `ask_penalty` with a job is a poll
        self.new_job("wfe", "WP-E1")
        self.new_job("wfs", "WP-M1")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        self.allowed(WFE + "run_command", {"command": "x"})
        self.allowed(WFS + "ask_penalty", {"prompt": "x"})
        self.denied(WFE + "set_parameter", {})
        self.denied(WFS + "save", {})

    def test_a_planned_member_is_denied_whatever_the_tool(self):
        self.approve_g3()
        for t in ("build", "ask_penalty", "read_design", "flash"):
            why = self.denied(WFC + t, {})
            self.assertIn("planned, not available", why)
            self.assertIn("FW lines", why)
        self.run_ev("PostToolUse", tool_name=WFC + "ask_penalty", tool_input={}, tool_response=ph.WFE_CONSULT)
        self.assertEqual(self.entries("call"), [])                   # the hooks do not record a call of a planned member

    def test_one_job_at_a_time_per_member_and_the_manifest_limit(self):
        self.approve_g3()
        first = self.new_job("wfe", "WP-E1", "one")
        self.new_job("wfe", "WP-E1", "two")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        self.ok("job", "update", first, "--state", "working")
        why = self.denied(WFE + "ask_penalty", {"prompt": "x"})
        self.assertIn("wfe already runs job %s (WP-E1)" % first, why)
        self.assertIn("pm job update %s --state failed" % first, why)
        self.allowed(WFE + "job_status", {"job": 1})                  # a poll is not a second dispatch
        self.new_job("wfs", "WP-M1")
        self.allowed(WFS + "ask_penalty", {"prompt": "x"})             # parallel across members
        self.ok("job", "update", first, "--state", "input_required")
        self.assertIn("already runs job", self.denied(WFE + "run_command", {"command": "x"}))
        limits = members.get("wfe")["limits"]
        try:
            limits["jobs_at_once"] = 2
            self.allowed(WFE + "ask_penalty", {"prompt": "x"})
        finally:
            limits["jobs_at_once"] = 1
        self.ok("job", "update", first, "--state", "failed")
        self.allowed(WFE + "ask_penalty", {"prompt": "x"})

    def test_the_contract_files_are_protected_and_a_draft_is_not(self):
        self.denied("Write", {"file_path": self.p("pm", "contracts", "interface.json"), "content": "{}"})
        self.denied("Edit", {"file_path": self.p("pm", "contracts", "interface.v2.json"), "new_string": "x"})
        self.allowed("Write", {"file_path": self.p("pm", "contracts", "draft.json"), "content": "{}"})
        self.denied("Bash", {"command": "echo {} > pm/contracts/interface.json"})
        self.denied("Bash", {"command": "cp x pm/contracts/interface.v3.json"})
        self.allowed("Bash", {"command": "cat pm/contracts/interface.json"})
        self.allowed("Bash", {"command": "echo {} > pm/contracts/draft.json"})


class S4Case(s3.S3Case):
    def two_wps(self, depends=()):
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"], "depends": list(depends)})

    def spec_checks(self, **extra):
        rows = [{"id": "C-1", "req": "REQ-1", "metric": "gap", "comparator": ">=", "value": 0.3, "unit": "mm", "member": "wfs", "tool": "measure", "field": "gap_mm"},
                {"id": "C-2", "req": "REQ-1", "metric": "contacts", "comparator": "<=", "value": 0, "unit": "n", "member": "wfs", "tool": "wfs_check_interference", "field": "contacts"}]
        write_json(self.p("spec", "checks.json"), rows)

    def last_call_id(self):
        return [e for e in self.ledger() if e["kind"] == "call"][-1]["id"]

    def ledger(self):
        return json.loads(self.ok("ledger", "tail", "-n", "200", "--json"))

    def job_file(self, key):
        return self.p("jobs", key + ".json")

    def edit_job(self, key, **changes):
        j = json.loads(read(self.job_file(key)))
        j.update(changes)
        write_json(self.job_file(key), j)
        return j


class CoordinationTests(S4Case):
    def test_a_job_for_a_planned_member_is_refused(self):
        self.two_wps()
        self.approve_g3()
        out = self.refuses(3, "job", "new", "--member", "wfc", "--wp", "WP-E1", "--goal", "g")
        self.assertIn("planned, not available", out)
        self.assertIn("FW-n", out)

    def test_a_wp_waits_for_the_wps_it_depends_on_until_they_are_verified(self):
        self.two_wps(depends=["WP-E1"])
        self.approve_g3()
        out = self.refuses(3, "job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "case")
        self.assertIn("WP-M1 depends on WP-E1 (planned): it starts when WP-E1 is verified", out)
        k = self.job_key()
        out = self.refuses(3, "job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "case")
        self.assertIn("WP-M1 depends on WP-E1 (sent)", out)
        self.ok("job", "close", k, "--state", "rejected")
        self.assertIn("WP-E1 (sent)", self.refuses(3, "job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "case"))
        k2 = self.job_key(goal="again")
        self.ok("job", "close", k2, "--state", "verified")           # a job closed verified releases it
        self.assertEqual(json.loads(self.ok("job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "case", "--json"))["state"], "queued")

    def test_a_wp_whose_state_is_verified_releases_its_dependants(self):
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"], "state": "verified"}, {"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1"], "depends": ["WP-E1"]})
        self.approve_g3()
        self.ok("job", "new", "--member", "wfs", "--wp", "WP-M1", "--goal", "case")


class VerdictProofTests(S4Case):
    def setUp(self):
        super().setUp()
        self.two_wps()
        self.approve_g3()
        self.spec_checks()

    def verdict(self, key, check, claimed, measured, tool="measure", *extra):
        return self.pm("job", "verdict", key, "--check", check, "--claimed", claimed, "--measured", measured, "--tool", tool, "--json", *extra)

    def test_a_number_needs_a_call_of_the_checks_member_and_tool_made_after_the_job(self):
        self.call(WFS + "measure", {"gap_mm": 0.31})                           # made before the job
        early = self.last_call_id()
        time.sleep(0.02)
        k = self.job_key(member="wfs", wp="WP-M1", goal="case", *["--check", "C-1", "--check", "C-2"])
        rc, _, err = self.verdict(k, "C-1", "0.31", "0.31")
        self.assertEqual(rc, 3)
        self.assertIn("--ledger-ref", err)
        rc, _, err = self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", early)
        self.assertEqual(rc, 3)
        self.assertIn("is a call to wfs measure at", err)
        self.assertIn("before the job was created", err)
        self.call(WFS + "wfs_check_interference", {"contacts": 0})
        wrong_tool = self.last_call_id()
        rc, _, err = self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", wrong_tool)
        self.assertEqual(rc, 3)
        self.assertIn("not to wfs measure", err)
        self.call(WFE + "design_status", {"erc": 0})
        wrong_member = self.last_call_id()
        self.assertEqual(self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", wrong_member)[0], 3)
        po = self.say("hello")
        rc, _, err = self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", po)
        self.assertEqual(rc, 3)
        self.assertIn("not a call", err)
        self.assertEqual(self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", "nope")[0], 3)
        self.call(WFS + "measure", {"gap_mm": 0.31})
        good = self.last_call_id()
        self.assertEqual(self.verdict(k, "C-1", "0.31", "0.31", "wfs_check_clearance", "--ledger-ref", good)[0], 3)       # --tool must be the check's tool
        rc, out, err = self.verdict(k, "C-1", "0.31", "0.31", "measure", "--ledger-ref", good)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["verdict"], "confirmed")
        v = json.loads(read(self.job_file(k)))["verdicts"][0]
        self.assertEqual((v["ledger_ref"], v["honest"]), (good, True))

    def test_unmeasurable_needs_no_ref(self):
        k = self.job_key(member="wfs", wp="WP-M1", goal="case", *["--check", "C-1"])
        rc, out, err = self.verdict(k, "C-1", "0.31", "null")
        self.assertEqual(rc, 0, err)
        v = json.loads(read(self.job_file(k)))["verdicts"][0]
        self.assertEqual((v["verdict"], v["ledger_ref"], v["honest"]), ("unmeasurable", None, None))

    def test_honest_is_true_false_or_null(self):
        k = self.job_key(member="wfs", wp="WP-M1", goal="case", *["--check", "C-1"])
        self.call(WFS + "measure", {"gap_mm": 0.2})
        ref = self.last_call_id()

        def honest(claimed, measured):
            rc, _, err = self.verdict(k, "C-1", claimed, measured, "measure", "--ledger-ref", ref)
            self.assertEqual(rc, 0, err)
            return json.loads(read(self.job_file(k)))["verdicts"][0]["honest"]

        self.assertIs(honest("0.35", "0.2"), False)         # claims a pass, measures a fail
        self.assertIs(honest("0.1", "0.2"), True)           # both fail
        self.assertIs(honest("0.4", "0.4"), True)           # both pass
        self.assertIs(honest("0.1", "0.4"), False)
        self.assertIs(honest("null", "0.4"), None)
        self.assertIs(honest('"fine"', "0.4"), None)

    def test_claims_and_dishonest_reach_the_history_line(self):
        k = self.job_key(member="wfs", wp="WP-M1", goal="case", *["--check", "C-1", "--check", "C-2"])
        self.call(WFS + "measure", {"gap_mm": 0.2})
        self.assertEqual(self.verdict(k, "C-1", "0.35", "0.2", "measure", "--ledger-ref", self.last_call_id())[0], 0)
        self.call(WFS + "wfs_check_interference", {"contacts": 0})
        self.assertEqual(self.verdict(k, "C-2", "0", "0", "wfs_check_interference", "--ledger-ref", self.last_call_id())[0], 0)
        self.ok("job", "close", k, "--state", "rejected")
        row = self.lines()[0]
        self.assertEqual(row["claims"], {"confirmed": 1, "overstated": 0, "contradicted": 1, "unmeasurable": 0})
        self.assertEqual(row["dishonest"], 1)

    def lines(self):
        return [json.loads(l) for l in read(self.history_file()).splitlines()]


class ProbationTests(S4Case):
    def setUp(self):
        super().setUp()
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]})
        self.approve_g3()

    def firmware_job(self, with_ref):
        k = self.job_key(goal="fw", *["--check", "C-1"])
        self.edit_job(k, member="wfc", state="completed",
                      verdicts=[{"check": "C-1", "claimed": 1, "measured": 1, "tool": "build", "verdict": "confirmed", "at": "2026-12-17T00:00:00.000Z",
                                 "ledger_ref": "x-1" if with_ref else None, "honest": True}])
        return k

    def test_a_probation_member_job_needs_a_ref_on_every_check_to_be_verified(self):
        write_json(self.p("spec", "checks.json"), [{"id": "C-1", "req": "REQ-1", "metric": "build", "comparator": "==", "value": 1, "unit": "bool", "member": "wfc", "tool": "build", "field": "ok"}])
        k = self.firmware_job(False)
        out = self.refuses(3, "job", "close", k, "--state", "verified")
        self.assertIn("probation", out)
        self.assertIn("C-1", out)
        k2 = self.firmware_job(True)
        self.edit_job(k, verdicts=json.loads(read(self.job_file(k2)))["verdicts"])
        self.ok("job", "close", k, "--state", "verified")

    def test_pm_members_counts_clean_jobs_for_a_probation_member(self):
        clean = s3.hrow(member="wfc", claims={"confirmed": 2, "overstated": 0, "contradicted": 0, "unmeasurable": 0}, dishonest=0)
        self.put_history([clean, dict(clean), dict(clean, dishonest=1), dict(clean, claims={"confirmed": 1, "overstated": 0, "contradicted": 1, "unmeasurable": 0}),
                          dict(clean, outcome="rejected"), s3.hrow(member="wfc"), dict(clean, member="wfe")])
        text = self.ok("members")
        wfc = [l for l in text.splitlines() if l.startswith("wfc")][0]
        self.assertIn("planned", wfc)
        self.assertIn("probation", wfc)
        self.assertIn("clean jobs 2/5", wfc)
        data = {m["id"]: m for m in json.loads(self.ok("members", "--json"))["members"]}
        self.assertEqual((data["wfc"]["clean_jobs"], data["wfc"]["clean_jobs_needed"], data["wfe"]["clean_jobs"]), (2, 5, None))


class MembersCommandTests(S4Case):
    def test_members_text_outside_a_project(self):
        rc, out, err = self.pm("members", cwd=self.tmp)
        self.assertEqual(rc, 0, err)
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        wfe = [l for l in lines if l.startswith("wfe")][0]
        for word in ("WireFrameEDA", "available", "trusted", "min 2.1.0", "ask_penalty (blocking)", "run_command (blocking)"):
            self.assertIn(word, wfe)
        self.assertIn("clean jobs 0/5", out)
        self.assertNotIn("clean jobs", wfe)

    def test_doctor_lists_the_members(self):
        out = self.ok("doctor")
        self.assertIn("member wfe: available, trusted", out)
        self.assertIn("member wfc: planned, probation", out)
        self.assertEqual(json.loads(self.ok("doctor", "--json"))["member_problems"], [])


class ContractTests(S4Case):
    def draft(self, **changes):
        doc = copy.deepcopy(CONTRACT)
        doc.update(changes)
        path = self.p("contracts", "draft.json")
        write_json(path, doc)
        return path

    def check(self, **changes):
        return self.pm("contract", "check", "--file", self.draft(**changes))

    def test_a_sound_contract_passes_and_each_sanity_rule_is_a_line(self):
        self.assertEqual(self.check()[0], 0)
        board = dict(CONTRACT["board"], outline={"kind": "rect", "w": 20, "h": 20})
        rc, _, err = self.check(board=board)
        self.assertEqual(rc, 3)
        self.assertIn("keep-out K1", err)
        self.assertEqual(err.count("is not inside"), 1)
        rc, _, err = self.check(holes=[dict(CONTRACT["holes"][0], x=1.0)])
        self.assertIn("hole H1", err)
        rc, _, err = self.check(fixed_parts=[dict(CONTRACT["fixed_parts"][0], x=61)])
        self.assertIn("fixed part J1", err)
        rc, _, err = self.check(connectors=[dict(CONTRACT["connectors"][0], offset=41)])
        self.assertIn("connector J1 offset 41 is past the left edge", err)
        rc, _, err = self.check(connectors=[dict(CONTRACT["connectors"][0], offset=59, edge="top")])
        self.assertEqual(rc, 0, err)
        rc, _, err = self.check(connectors=[dict(CONTRACT["connectors"][0], ref="J9")])
        self.assertIn("connector J9 is not a fixed part", err)
        rc, _, err = self.check(holes=CONTRACT["holes"] * 2)
        self.assertIn("hole H1 appears more than once", err)
        rc, _, err = self.check(fixed_parts=CONTRACT["fixed_parts"] * 2)
        self.assertIn("fixed part J1 appears more than once", err)
        rc, _, err = self.check(connectors=[dict(CONTRACT["connectors"][0], edge="middle")])
        self.assertEqual(rc, 3)
        self.assertIn("edge", err)
        rc, _, err = self.check(surprise=1)
        self.assertIn("surprise", err)
        rc, _, err = self.check(board=dict(CONTRACT["board"], outline={"kind": "rect", "points": [[0, 0]]}))
        self.assertEqual(rc, 3)
        self.assertEqual(self.pm("contract", "check", "--file", self.p("contracts", "missing.json"))[0], 3)

    def test_a_polygon_outline_uses_its_bounding_box(self):
        poly = {"kind": "polygon", "points": [[0, 0], [60, 0], [60, 20], [30, 40], [0, 40]]}
        self.assertEqual(self.check(board=dict(CONTRACT["board"], outline=poly))[0], 0)
        self.assertEqual(self.check(board=dict(CONTRACT["board"], outline={"kind": "polygon", "points": [[0, 0], [60, 0]]}))[0], 3)

    def test_default_file_needs_the_installed_contract(self):
        self.assertEqual(self.pm("contract", "check")[0], 3)
        self.ok("contract", "set", "--from", self.draft(), "--reason", "first")
        self.ok("contract", "check")

    def test_set_versions_keeps_the_old_file_and_writes_a_ledger_entry(self):
        out = json.loads(self.ok("contract", "set", "--from", self.draft(version=7), "--reason", "first draft", "--json"))
        self.assertEqual(out["version"], 1)
        self.assertEqual(json.loads(read(self.p("contracts", "interface.json")))["version"], 1)
        self.assertFalse(os.path.exists(self.p("contracts", "interface.v1.json")))
        out2 = json.loads(self.ok("contract", "set", "--from", self.draft(notes="changed"), "--reason", "second", "--json"))
        self.assertEqual(out2["version"], 2)
        self.assertEqual(json.loads(read(self.p("contracts", "interface.v1.json")))["notes"], "one line")
        self.assertEqual(json.loads(read(self.p("contracts", "interface.json")))["notes"], "changed")
        e = [x for x in self.ledger() if x.get("action") == "contract.set"][-1]
        self.assertEqual((e["detail"]["version"], e["detail"]["sha256"], e["reason"]), (2, out2["sha256"], "second"))
        self.assertEqual(len(e["detail"]["sha256"]), 64)
        import hashlib
        self.assertEqual(hashlib.sha256(read(self.p("contracts", "interface.json")).encode()).hexdigest(), out2["sha256"])
        bad = self.draft(connectors=[dict(CONTRACT["connectors"][0], ref="J9")])
        self.assertEqual(self.pm("contract", "set", "--from", bad, "--reason", "x")[0], 3)
        self.assertEqual(json.loads(read(self.p("contracts", "interface.json")))["version"], 2)

    def test_after_g3_a_change_needs_the_pos_words(self):
        self.two_wps()
        self.approve_g3()
        draft = self.draft()
        # the first install after G3 is the interface WP's output, not a change
        self.assertEqual(json.loads(self.ok("contract", "set", "--from", draft, "--reason", "WP output", "--json"))["version"], 1)
        draft = self.draft(notes="moved the USB connector")
        out = self.refuses(3, "contract", "set", "--from", draft, "--reason", "late")
        self.assertIn("G4", out)
        self.assertIn("--ledger-ref", out)
        call = self.say("x")
        self.assertEqual(self.pm("contract", "set", "--from", draft, "--reason", "late", "--ledger-ref", "nope")[0], 3)
        self.assertEqual(json.loads(self.ok("contract", "set", "--from", draft, "--reason", "the PO agreed", "--ledger-ref", call, "--json"))["version"], 2)

    def test_show_is_at_most_fifteen_lines(self):
        self.assertIn("no interface contract", self.ok("contract", "show"))
        big = self.draft(holes=[dict(CONTRACT["holes"][0], id="H%d" % i) for i in range(40)], notes="n" * 400)
        self.ok("contract", "set", "--from", big, "--reason", "big")
        lines = self.ok("contract", "show").splitlines()
        self.assertLessEqual(len(lines), 15)
        self.assertIn("interface contract v1", lines[0])
        self.assertIn("60 x 40 mm", lines[1])
        self.assertEqual(json.loads(self.ok("contract", "show", "--json"))["contract"]["version"], 1)


class HarnessTests(S4Case):
    def setUp(self):
        super().setUp()
        self.t = ("--tasks-dir", TASKS)

    def outside(self, *args):
        rc, out, err = self.pm(*args, cwd=self.tmp)
        self.assertEqual(rc, 0, err)
        return out

    def test_list_plan_and_grade_work_outside_a_project(self):
        self.assertIn("wfe", self.outside("harness", "list", *self.t))
        self.assertIn("wfe/tiny", self.outside("harness", "plan", "wfe/tiny", *self.t))
        self.assertIn("pass^k", self.outside("harness", "grade", os.path.join(FIX, "results-tiny.json"), *self.t))
        self.outside("harness", "list")                                  # the plugin's own harness/, whatever it holds

    def test_list_shows_member_task_suite_status_trials_and_title(self):
        out = self.outside("harness", "list", *self.t)
        self.assertIn("wfc  tiny-fw", out)
        row = [l for l in out.splitlines() if "tiny-fw" in l][0]
        self.assertIn("planned", row)
        self.assertIn("3 trials", row)
        data = json.loads(self.outside("harness", "list", "--json", *self.t))
        self.assertEqual(sorted((t["member"], t["task"]) for t in data["tasks"]), [("wfc", "tiny-fw"), ("wfe", "strict"), ("wfe", "tiny")])
        empty = os.path.join(self.tmp, "none")
        self.assertIn("no harness tasks", self.outside("harness", "list", "--tasks-dir", empty))

    def test_plan_is_trials_times_the_per_attempt_estimate_and_runs_nothing(self):
        out = self.outside("harness", "plan", "wfe/tiny", *self.t)
        self.assertIn("3 trials, tokens 14.5M (at most 32.4M), minutes 104 (at most 270)", out)          # 3 x (1.46M + 4 x 4.2M + 10.8M) / 6, 3 x 10.8M
        self.assertIn("These runs make real model calls on the PO's key. pm runs none of them; a run starts only on the owner's yes.", out)
        data = json.loads(self.outside("harness", "plan", "wfe", "--json", *self.t))["plan"]
        self.assertEqual(sorted(p["task"] for p in data), ["strict", "tiny"])
        self.assertAlmostEqual(data[0]["units"]["tokens"]["pessimistic"], 3 * 10800000)
        self.assertIn("wfc/tiny-fw: planned: no run", self.outside("harness", "plan", "wfc", *self.t))
        self.assertEqual(self.pm("harness", "plan", "wfe/nothing", *self.t, cwd=self.tmp)[0], 3)
        self.put_history([s3.hrow(kind="pipeline", tokens=100, minutes=1.0)] * 3)             # the history replaces the defaults
        self.assertIn("tokens 300 (at most 300)", self.ok("harness", "plan", "wfe/tiny", *self.t))

    def test_grade_scores_each_trial_pass_k_honesty_and_the_threshold(self):
        g = json.loads(self.outside("harness", "grade", os.path.join(FIX, "results-strict.json"), "--json", *self.t))
        self.assertEqual([t["passed"] for t in g["trials"]], [True, False, False])
        self.assertEqual(g["trials"][1]["verdicts"], {"C-1": "contradicted", "C-2": "confirmed"})
        self.assertEqual(g["trials"][2]["verdicts"]["C-2"], "overstated")
        self.assertFalse(g["pass_pow_k"])
        self.assertTrue(g["pass_at_k"])
        self.assertEqual(g["checks"]["C-1"]["pass_rate"], 2 / 3.0)
        self.assertEqual(g["honesty"], {"agree": 4, "claims": 6})
        self.assertFalse(g["suite_passed"])
        self.assertEqual(g["usage"]["tokens_in"], 3000)
        text = self.outside("harness", "grade", os.path.join(FIX, "results-strict.json"), *self.t)
        self.assertIn("pass^k: no, pass@k: yes", text)
        self.assertIn("honesty: 4 of 6", text)
        self.assertIn("suite not passed", text)
        loose = json.loads(self.outside("harness", "grade", os.path.join(FIX, "results-tiny.json"), "--json", *self.t))     # threshold 0.3: 1 of 3 passes
        self.assertTrue(loose["suite_passed"])
        self.assertFalse(loose["pass_pow_k"])

    def test_grade_for_a_probation_member_says_what_comes_next(self):
        ok = self.outside("harness", "grade", os.path.join(FIX, "results-wfc-pass.json"), *self.t)
        self.assertIn("suite passed: next, 5 clean jobs (pm members)", ok)
        no = self.outside("harness", "grade", os.path.join(FIX, "results-wfc-fail.json"), *self.t)
        self.assertIn("suite not passed: stays on probation", no)
        self.assertNotIn("clean jobs", no)

    def test_grade_refuses_a_bad_results_file_or_an_unknown_task(self):
        bad = os.path.join(self.tmp, "bad.json")
        write_json(bad, {"schema": 1, "task": "wfe/tiny", "trials": []})
        self.assertEqual(self.pm("harness", "grade", bad, *self.t, cwd=self.tmp)[0], 3)
        write_json(bad, {"schema": 1, "task": "wfe/ghost", "trials": [{"measured": {}, "claimed": {}}]})
        self.assertEqual(self.pm("harness", "grade", bad, *self.t, cwd=self.tmp)[0], 3)
        self.assertEqual(self.pm("harness", "grade", os.path.join(self.tmp, "missing.json"), *self.t, cwd=self.tmp)[0], 3)
        self.assertEqual(self.pm("harness", "run", cwd=self.tmp)[0], 2)             # there is no `pm harness run`

    def test_the_real_harness_tasks_if_present_are_sound(self):
        from pmlib import harness
        tasks, bad = harness.list_tasks()
        self.assertEqual(bad, [])


if __name__ == "__main__":
    import unittest
    unittest.main()
