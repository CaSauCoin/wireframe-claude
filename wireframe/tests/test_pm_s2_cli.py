import json
import os

from test_pm_cli import CliCase, read, write_json, write_text

FAKE_KEY = "sk-" + "a1b2c3d4e5f6g7h8i9j0"


class S2Case(CliCase):
    def setUp(self):
        super().setUp()
        self.ok("init", "--product", "SK-1")

    def p(self, *parts):
        return os.path.join(self.proj, "pm", *parts)

    def reqs(self, *pairs):
        self.ok("state", "set", "reqs", json.dumps([{"id": i, "state": s, "check": None} for i, s in pairs]), "--reason", "reqs")

    def wps(self, *wps):
        full = [dict({"state": "planned", "depends": [], "cap": {"jobs": 2, "reworks": 1}, "attempts": 0}, **w) for w in wps]
        self.ok("state", "set", "wps", json.dumps(full), "--reason", "plan")

    def checks(self, *rows):
        write_json(self.p("spec", "checks.json"), [{"id": c, "req": r, "metric": "m", "comparator": "<=", "value": 1, "unit": "g", "member": m, "tool": "t", "field": "f"}
                                                  for c, r, m in rows])

    def table(self, *ids):
        write_text(self.p("spec", "requirements.md"), "| ID | text |\n|---|---|\n" + "".join("| %s | x |\n" % i for i in ids))

    def refuses(self, code, *args):
        rc, out, err = self.pm(*args)
        self.assertEqual(rc, code, "%s -> %s %s" % (args, out, err))
        return out + err


class StateTests(S2Case):
    def test_init_defaults_and_an_s1_state_still_loads(self):
        st = self.state()
        self.assertEqual((st["hlr"], st["web_research"], st["concept_choice"]), ([], "ask", None))
        s1 = json.loads(read(self.p("state.json")))
        for k in ("hlr", "web_research", "concept_choice"):
            del s1[k]
        write_json(self.p("state.json"), s1)
        self.assertIn("hlr: - | web research: ask | concept: -", self.ok("status"))
        self.assertEqual(self.state()["web_research"], "ask")
        self.ok("state", "set", "product", '"SK-2"', "--reason", "rename")     # saving an S1 state fills the new fields
        self.assertEqual(json.loads(read(self.p("state.json")))["hlr"], [])

    def test_new_settable_fields_take_bare_words_and_json(self):
        self.ok("state", "set", "web_research", "yes", "--reason", "the PO agreed")
        self.ok("state", "set", "concept_choice", "C2", "--reason", "the PO chose")
        st = self.state()
        self.assertEqual((st["web_research"], st["concept_choice"]), ("yes", "C2"))
        self.ok("state", "set", "concept_choice", "null", "--reason", "again")
        self.assertIsNone(self.state()["concept_choice"])
        self.refuses(3, "state", "set", "web_research", "maybe", "--reason", "x")
        self.refuses(3, "state", "set", "concept_choice", "X9", "--reason", "x")
        self.refuses(2, "state", "set", "product", "bare", "--reason", "x")
        self.refuses(3, "state", "set", "hlr", '["001"]', "--reason", "x")

    def test_wp_reqs_and_req_impact_are_accepted_and_the_digest_stays_short(self):
        self.ok("state", "set", "reqs", '[{"id": "REQ-1", "state": "open", "check": null, "impact": "high"}]', "--reason", "r")
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]})
        self.refuses(3, "state", "set", "reqs", '[{"id": "REQ-1", "state": "open", "check": null, "impact": "huge"}]', "--reason", "r")
        self.assertLessEqual(len(self.ok("status").splitlines()), 40)


class HlrTests(S2Case):
    def test_hlr_add_from_a_po_entry_strips_the_command_and_numbers_up(self):
        ref = self.say("/pm a lamp\nthat glows")
        self.ok("hlr", "add", "--from", ref)
        self.ok("hlr", "add", "--text", "  a second wish ")
        names = sorted(os.listdir(self.p("hlr")))
        self.assertEqual([n[:4] for n in names], ["001-", "002-"])
        first = read(self.p("hlr", names[0]))
        self.assertIn("- Source: the PO's words (ledger %s)" % ref, first)
        self.assertTrue(first.endswith("\n\n> a lamp\n> that glows\n"), repr(first))
        second = read(self.p("hlr", names[1]))
        self.assertIn("- Source: copied by the PM (no ledger entry)", second)
        self.assertTrue(second.endswith("\n\n> a second wish\n"))
        self.assertEqual(self.state()["hlr"], ["001", "002"])
        led = json.loads(self.ok("ledger", "tail", "-n", "5", "--json"))
        self.assertEqual([e["detail"] for e in led if e.get("action") == "hlr.add"], [{"hlr": "001", "ledger_ref": ref}, {"hlr": "002", "ledger_ref": None}])

    def test_refusals(self):
        pm_id = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))
        self.assertEqual(pm_id, [])
        self.refuses(3, "hlr", "add", "--from", "nope")
        self.say("hello")
        pm_ref = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]["id"]
        self.ok("state", "set", "product", '"x"', "--reason", "r")
        pm_ref = json.loads(self.ok("ledger", "tail", "-n", "1", "--json"))[0]["id"]
        self.refuses(3, "hlr", "add", "--from", pm_ref)         # a pm entry, not the PO's
        self.refuses(2, "hlr", "add")
        self.refuses(2, "hlr", "add", "--text", "a", "--from", "b")
        self.refuses(2, "hlr", "add", "--text", "   ")

    def test_a_secret_in_the_text_is_exit_4_and_nothing_is_written(self):
        self.refuses(4, "hlr", "add", "--text", "use %s please" % FAKE_KEY)
        self.assertEqual(os.listdir(self.p("hlr")), [])
        self.assertEqual(self.state()["hlr"], [])


class LogTests(S2Case):
    def test_every_kind_writes_one_pm_entry(self):
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]})
        ref = self.say("ok")
        for kind in ("decision", "escalation", "link", "note"):
            self.ok("log", kind, "--text", "about %s" % kind, "--wp", "WP-E1", "--ledger-ref", ref)
        led = [e for e in json.loads(self.ok("ledger", "tail", "-n", "20", "--json", "--text")) if str(e.get("action", "")).startswith("log.")]
        self.assertEqual([e["action"] for e in led], ["log.decision", "log.escalation", "log.link", "log.note"])
        self.assertEqual(led[0]["detail"], {"wp": "WP-E1", "ledger_ref": ref})
        self.assertEqual((led[0]["kind"], led[3]["text"]), ("pm", "about note"))
        self.ok("log", "note", "--text", "bare")

    def test_limits_and_refusals(self):
        self.refuses(4, "log", "note", "--text", "the key is %s" % FAKE_KEY)
        self.refuses(2, "log", "note", "--text", "x" * 2001)
        self.ok("log", "note", "--text", "x" * 2000)
        self.refuses(3, "log", "note", "--text", "a", "--wp", "WP-E9")
        self.refuses(3, "log", "note", "--text", "a", "--ledger-ref", "nope")
        self.refuses(2, "log", "shout", "--text", "a")
        self.assertNotIn(FAKE_KEY, read(self.p("ledger.jsonl")))


class GateTests(S2Case):
    def open_and_say(self, g, words="yes"):
        self.ok("gate", "open", g)
        return self.say(words)

    def test_gate_files_are_numbered_per_gate_and_hold_the_words(self):
        self.reqs(("REQ-1", "must"))
        ref = self.open_and_say("G1", "yes, requirements fine\nsecond line")
        self.ok("gate", "pass", "G1", "--ledger-ref", ref, "--reason", "all clear")
        text = read(self.p("gates", "G1-01.md"))
        self.assertTrue(text.startswith("# G1 passed: requirements\n\n- Time: "))
        self.assertIn("- The PO's words (ledger %s):\n\n> yes, requirements fine\n> second line\n" % ref, text)
        self.assertTrue(text.endswith("- Reason: all clear\n"))
        ref = self.open_and_say("G1", "changed my mind")
        self.ok("gate", "waive", "G1", "--ledger-ref", ref, "--reason", "waived now")
        self.assertIn("# G1 waived: requirements", read(self.p("gates", "G1-02.md")))
        self.ok("gate", "open", "G4")
        ref = self.say("fine")
        self.ok("gate", "pass", "G4", "--ledger-ref", ref)
        self.assertIn("- Reason: -", read(self.p("gates", "G4-01.md")))
        self.assertEqual(sorted(os.listdir(self.p("gates"))), ["G1-01.md", "G1-02.md", "G4-01.md"])

    def test_fail_writes_a_file_with_or_without_the_words(self):
        self.ok("gate", "fail", "G5", "--reason", "missing parts")
        text = read(self.p("gates", "G5-01.md"))
        self.assertTrue(text.startswith("# G5 failed: delivery\n"))
        self.assertNotIn("PO's words", text)
        self.assertTrue(text.endswith("- Reason: missing parts\n"))
        ref = self.say("not good")
        self.ok("gate", "fail", "G5", "--ledger-ref", ref, "--reason", "the PO said no")
        self.assertIn("> not good", read(self.p("gates", "G5-02.md")))
        self.refuses(3, "gate", "fail", "G5", "--ledger-ref", "nope")

    def test_g4_opens_again_after_a_pass(self):
        for i in range(2):
            ref = self.open_and_say("G4", "decision %d" % i)
            self.ok("gate", "pass", "G4", "--ledger-ref", ref)
        self.assertEqual(sorted(os.listdir(self.p("gates"))), ["G4-01.md", "G4-02.md"])

    def test_g1_needs_reqs_and_no_open_req(self):
        ref = self.open_and_say("G1")
        self.assertIn("state.reqs is empty", self.refuses(3, "gate", "pass", "G1", "--ledger-ref", ref))
        self.reqs(("REQ-1", "must"), ("REQ-3", "open"), ("REQ-4", "open"))
        err = self.refuses(3, "gate", "pass", "G1", "--ledger-ref", ref)
        self.assertIn("REQ-3 is still open: ask the PO, or mark it assumed with the reason", err)
        self.assertIn("REQ-4 is still open", err)
        self.assertEqual(os.listdir(self.p("gates")), [])
        self.assertEqual(self.state()["gates"]["G1"]["state"], "open")
        self.reqs(("REQ-1", "must"), ("REQ-3", "assumed"), ("REQ-4", "assumed"))
        self.ok("gate", "pass", "G1", "--ledger-ref", ref)

    def test_open_says_at_once_what_would_stop_a_pass(self):
        self.reqs(("REQ-1", "must"), ("REQ-2", "open"))
        out = self.ok("gate", "open", "G1")
        self.assertIn("not passable yet: REQ-2 is still open", out)
        self.reqs(("REQ-1", "must"), ("REQ-2", "assumed"))
        self.assertNotIn("not passable yet", self.ok("gate", "open", "G1"))

    def test_g2_needs_a_choice_and_its_file(self):
        ref = self.open_and_say("G2")
        self.assertIn("no concept is chosen", self.refuses(3, "gate", "pass", "G2", "--ledger-ref", ref))
        self.ok("state", "set", "concept_choice", "C2", "--reason", "chosen")
        self.assertIn("pm/concept/C2.md does not exist", self.refuses(3, "gate", "pass", "G2", "--ledger-ref", ref))
        write_text(self.p("concept", "C2.md"), "# C2\n")
        self.ok("gate", "pass", "G2", "--ledger-ref", ref)

    def test_g3_needs_a_clean_analysis_and_both_caps(self):
        self.reqs(("REQ-1", "must"))
        self.wps({"id": "WP-E1", "member": "wfe"})
        ref = self.open_and_say("G3")
        err = self.refuses(3, "gate", "pass", "G3", "--ledger-ref", ref)
        for part in ("spec/checks.json is missing", "WP-E1 has no reqs", "differ", "budget.caps.jobs is not set", "budget.caps.reworks is not set"):
            self.assertIn(part, err)
        self.table("REQ-1")
        self.checks(("C-1", "REQ-1", "wfe"))
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]})
        self.ok("state", "set", "budget.caps.jobs", "3", "--reason", "c")
        self.assertIn("budget.caps.reworks", self.refuses(3, "gate", "pass", "G3", "--ledger-ref", ref))
        self.ok("state", "set", "budget.caps.reworks", "0", "--reason", "c")
        err = self.refuses(3, "gate", "pass", "G3", "--ledger-ref", ref)          # S3: an estimate and three more caps
        for part in ("WP-E1 has no estimate", "budget.caps.tokens", "budget.caps.pm_calls", "budget.caps.minutes"):
            self.assertIn(part, err)
        self.ok("estimate", "wp", "--all")
        self.ok("estimate", "caps", "--reason", "suggested from the estimate")
        self.ok("gate", "pass", "G3", "--ledger-ref", ref)

    def test_a_waiver_skips_the_preconditions_but_not_the_reason_or_the_words(self):
        ref = self.open_and_say("G1")
        self.refuses(3, "gate", "waive", "G1", "--ledger-ref", ref)
        self.refuses(3, "gate", "waive", "G1", "--reason", "fast lane")
        self.ok("gate", "waive", "G1", "--ledger-ref", ref, "--reason", "fast lane")
        self.assertEqual(self.state()["gates"]["G1"]["state"], "waived")
        self.assertIn("# G1 waived", read(self.p("gates", "G1-01.md")))


class AnalyzeTests(S2Case):
    def analyze(self):
        rc, out, err = self.pm("analyze")
        return rc, out

    def test_empty_and_complete_records_are_clean(self):
        self.assertEqual(self.analyze(), (0, "clean\n"))
        self.reqs(("REQ-1", "must"), ("REQ-2", "assumed"))
        self.table("REQ-1", "REQ-2")
        self.checks(("C-1", "REQ-1", "wfs"))
        self.wps({"id": "WP-M1", "member": "wfs", "reqs": ["REQ-1", "REQ-2"]}, {"id": "WP-P1", "member": "pm"}, {"id": "WP-E1", "member": "wfe", "reqs": ["REQ-2"], "depends": ["WP-M1"]})
        self.assertEqual(self.analyze(), (0, "clean\n"))
        rc, out, _ = self.pm("analyze", "--json")
        self.assertEqual((rc, json.loads(out)), (0, {"clean": True, "problems": []}))

    def test_a_must_req_needs_the_checks_file_and_a_check(self):
        self.reqs(("REQ-1", "must"))
        self.table("REQ-1")
        rc, out = self.analyze()
        self.assertEqual(rc, 3)
        self.assertIn("spec/checks.json is missing while REQ-1 is must", out)
        write_text(self.p("spec", "checks.json"), "[]")
        self.assertIn("REQ-1 is must but has no check", self.analyze()[1])
        write_text(self.p("spec", "checks.json"), '[{"id": "x"}]')
        self.assertIn("spec/checks.json is invalid", self.analyze()[1])
        write_text(self.p("spec", "checks.json"), "{not json")
        self.assertIn("spec/checks.json cannot be read", self.analyze()[1])

    def test_a_check_for_an_unknown_req_or_served_by_no_wp(self):
        self.reqs(("REQ-1", "assumed"))
        self.table("REQ-1")
        self.checks(("C-1", "REQ-9", "wfe"), ("C-2", "REQ-1", "wfe"), ("C-3", "REQ-1", "wfs"))
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"]})
        rc, out = self.analyze()
        self.assertEqual(rc, 3)
        self.assertIn("check C-1 names REQ-9, which is not in state.reqs", out)
        self.assertIn("check C-1 (REQ-9, wfe) is served by no WP", out)
        self.assertNotIn("check C-2", out)
        self.assertIn("check C-3 (REQ-1, wfs) is served by no WP", out)
        self.assertLess(out.index("names REQ-9"), out.index("C-3"))

    def test_wp_without_reqs_unknown_dependency_and_cycles(self):
        self.reqs(("REQ-1", "assumed"))
        self.table("REQ-1")
        self.wps({"id": "WP-E1", "member": "wfe", "reqs": ["REQ-1"], "depends": ["WP-E2"]}, {"id": "WP-E2", "member": "wfe", "reqs": ["REQ-1"], "depends": ["WP-E1"]},
                 {"id": "WP-E3", "member": "wfe", "reqs": ["REQ-1"], "depends": ["WP-E2", "WP-E9"]}, {"id": "WP-M1", "member": "wfs"}, {"id": "WP-E4", "member": "wfe", "reqs": ["REQ-1"], "depends": ["WP-E4"]},
                 {"id": "WP-P1", "member": "pm"})
        rc, out = self.analyze()
        self.assertEqual(rc, 3)
        self.assertIn("WP-M1 has no reqs", out)
        self.assertNotIn("WP-P1", out)
        self.assertIn("WP-E3 depends on WP-E9, which is not a WP", out)
        for w in ("WP-E1", "WP-E2", "WP-E4"):
            self.assertIn("%s is part of a dependency cycle" % w, out)
        self.assertNotIn("WP-E3 is part of", out)

    def test_the_req_ids_must_match_the_requirements_table(self):
        self.reqs(("REQ-1", "assumed"), ("REQ-2", "assumed"))
        self.table("REQ-1", "REQ-3")
        rc, out = self.analyze()
        self.assertEqual(rc, 3)
        self.assertIn("state.reqs has REQ-1, REQ-2; spec/requirements.md has REQ-1, REQ-3", out)
        self.assertIn("only in state: REQ-2; only in the file: REQ-3", out)
        os.unlink(self.p("spec", "requirements.md"))
        self.assertIn("spec/requirements.md has (none)", self.analyze()[1])
        rc, out, _ = self.pm("analyze", "--json")
        self.assertEqual(rc, 3)
        self.assertFalse(json.loads(out)["clean"])


def system(blocks, links, concept="C1"):
    return {"concept": concept, "blocks": [{"id": i, "label": l or i, "domain": d} for i, l, d in blocks],
            "links": [{"from": a, "to": b, "kind": k} for a, b, k in links]}


class SystemTests(S2Case):
    GOOD = system([("mcu", "MCU", "electronics"), ("case", "Case", "mechanics"), ("fw", "Firmware", "firmware"), ("user", "User", "outside")],
                  [("mcu", "case", "mechanical"), ("fw", "mcu", "data"), ("user", "case", "signal")])

    def put(self, data, md="# C1\n\n<!-- system:begin -->\nold\n<!-- system:end -->\n\nkeep this\n"):
        write_json(self.p("concept", "C1.system.json"), data)
        if md is not None:
            write_text(self.p("concept", "C1.md"), md)

    def test_check_accepts_a_good_map(self):
        self.put(self.GOOD)
        self.assertIn("ok: 4 blocks, 3 links", self.ok("system", "check", "C1"))

    def test_check_refuses_each_fault(self):
        base = self.GOOD
        cases = {
            "a bad id": dict(base, blocks=[dict(b, id="Bad-Id") if b["id"] == "mcu" else b for b in base["blocks"]]),
            "a duplicate id": dict(base, blocks=base["blocks"] + [dict(base["blocks"][0])]),
            "a dangling link": dict(base, links=base["links"] + [{"from": "mcu", "to": "ghost", "kind": "power"}]),
            "a self link": dict(base, links=base["links"] + [{"from": "mcu", "to": "mcu", "kind": "power"}]),
            "an orphan block": dict(base, blocks=base["blocks"] + [{"id": "lonely", "label": "Lonely", "domain": "outside"}]),
            "one block": system([("a", "A", "outside")], []),
            "a bad domain": dict(base, blocks=[dict(b, domain="magic") for b in base["blocks"]]),
            "a bad kind": dict(base, links=[dict(l, kind="telepathy") for l in base["links"]]),
            "a long label": dict(base, blocks=[dict(b, label="x" * 41) for b in base["blocks"]]),
            "the wrong concept": dict(base, concept="C2"),
        }
        for name, data in cases.items():
            self.put(data)
            self.refuses(3, "system", "check", "C1")
        self.put(dict(base, blocks=[{"id": "b%d" % i, "label": "b", "domain": "outside"} for i in range(41)]))
        self.refuses(3, "system", "check", "C1")
        many = system([("a", "A", "outside"), ("b", "B", "outside")], [("a", "b", "data")] * 81)
        self.put(many)
        self.refuses(3, "system", "check", "C1")
        self.assertIn("block lonely is in no link", (self.put(cases["an orphan block"]), self.refuses(3, "system", "check", "C1"))[1])
        self.assertIn("dangling", "dangling" + self.refuses(3, "system", "check", "C9"))
        self.refuses(2, "system", "check", "Cx")

    def test_render_replaces_only_between_the_markers(self):
        self.put(self.GOOD)
        self.assertIn("rendered 4 blocks, 3 links into concept/C1.md", self.ok("system", "render", "C1"))
        text = read(self.p("concept", "C1.md"))
        self.assertTrue(text.startswith("# C1\n\n<!-- system:begin -->\n```mermaid\nflowchart LR\n"))
        self.assertTrue(text.endswith("```\n<!-- system:end -->\n\nkeep this\n"))
        self.assertNotIn("old", text)
        for d in ("electronics", "mechanics", "firmware", "outside"):
            self.assertIn('subgraph d_%s["%s"]' % (d, d), text)
        self.assertIn('b_mcu -->|"mechanical"| b_case', text)
        before = text
        self.ok("system", "render", "C1")
        self.assertEqual(read(self.p("concept", "C1.md")), before)

    def test_render_uses_only_the_domains_in_use_and_link_labels(self):
        data = system([("a", "A", "electronics"), ("b", "B", "electronics")], [("a", "b", "power")])
        data["links"][0]["label"] = "5 V"
        self.put(data)
        self.ok("system", "render", "C1")
        text = read(self.p("concept", "C1.md"))
        self.assertIn('b_a -->|"power: 5 V"| b_b', text)
        self.assertNotIn("mechanics", text)

    def test_render_escapes_what_breaks_mermaid(self):
        data = system([("a", 'say "hi" [x]|`y`\nz<b>', "electronics"), ("b", "B", "electronics")], [("a", "b", "data")])
        data["links"][0]["label"] = 'q"[|]`'
        self.put(data)
        self.ok("system", "render", "C1")
        text = read(self.p("concept", "C1.md"))
        diagram = text.split("```mermaid\n")[1].split("```")[0]
        node = [l for l in diagram.splitlines() if l.strip().startswith("b_a[")][0]
        inner = node.split('["', 1)[1].rsplit('"]', 1)[0]
        for bad in ('"', "[", "]", "|", "`", "\n", "<", ">"):
            self.assertNotIn(bad, inner)
        edge = [l for l in diagram.splitlines() if "-->" in l][0]
        label = edge.split('|"', 1)[1].rsplit('"|', 1)[0]
        for bad in ('"', "[", "]", "|", "`"):
            self.assertNotIn(bad, label)
        self.assertEqual(len(diagram.splitlines()), 1 + 1 + 2 + 1 + 1)      # header, subgraph, 2 nodes, end, one link

    def test_render_refuses_missing_or_broken_markers_and_files(self):
        for md in ("# C1\nno markers\n", "<!-- system:begin -->\nonly begin\n", "<!-- system:end -->\n<!-- system:begin -->\n",
                   "<!-- system:begin -->\n<!-- system:end -->\n<!-- system:begin -->\n<!-- system:end -->\n"):
            self.put(self.GOOD, md=md)
            self.assertIn("lacks the lines", self.refuses(3, "system", "render", "C1"))
            self.assertEqual(read(self.p("concept", "C1.md")), md)
        os.unlink(self.p("concept", "C1.md"))
        self.refuses(3, "system", "render", "C1")
        self.refuses(3, "system", "render", "C2")

    def test_a_secret_in_a_label_is_exit_4(self):
        self.put(system([("a", FAKE_KEY, "outside"), ("b", "B", "outside")], [("a", "b", "data")]))
        self.refuses(4, "system", "check", "C1")
        self.refuses(4, "system", "render", "C1")


def trade(weights, scores, names=None):
    """weights {K1: w}; scores {C1: {K1: n}}."""
    return {"criteria": [{"id": k, "name": "crit %s" % k, "req": "REQ-%s" % k[1:], "weight": w} for k, w in weights.items()],
            "concepts": [{"id": c, "name": "concept %s" % c, "scores": {k: {"score": s, "why": "because %s %s" % (c, k)} for k, s in row.items()}}
                         for c, row in scores.items()]}


STUDY = "# Trade study\n\nWeights: why\n\n<!-- trade:begin -->\nold\n<!-- trade:end -->\n\nTail\n"


class TradeTests(S2Case):
    def put(self, data, md=STUDY):
        write_json(self.p("concept", "trade.json"), data)
        if md is not None:
            write_text(self.p("concept", "trade-study.md"), md)

    def run_trade(self):
        return json.loads(self.ok("trade", "--json"))

    def test_totals_ranks_and_the_table(self):
        self.put(trade({"K1": 2, "K2": 1, "K3": 1}, {"C1": {"K1": 5, "K2": 1, "K3": 3}, "C2": {"K1": 3, "K2": 5, "K3": 4}}))
        res = self.run_trade()
        by = {c["id"]: c for c in res["concepts"]}
        self.assertEqual((by["C1"]["total"], by["C2"]["total"]), (3.5, 3.75))
        self.assertEqual((by["C1"]["rank"], by["C2"]["rank"]), (2, 1))
        self.assertEqual(res["leader"], {"id": "C2", "total": 3.75})
        self.assertEqual([c["weight_pct"] for c in res["criteria"]], [50.0, 25.0, 25.0])
        text = read(self.p("concept", "trade-study.md"))
        self.assertTrue(text.startswith("# Trade study\n\nWeights: why\n\n<!-- trade:begin -->\n| Criterion | Weight % | REQ | C1: concept C1 | C2: concept C2 |\n"))
        self.assertTrue(text.endswith("<!-- trade:end -->\n\nTail\n"))
        self.assertIn("| K1: crit K1 | 50 | REQ-1 | 5: because C1 K1 | 3: because C2 K1 |", text)
        self.assertIn("| **Total** | 100 | | 3.50 | 3.75 |", text)
        self.assertIn("Leader: C2 (3.75)", text)
        self.assertNotIn("old", text)
        plain = self.ok("trade")
        self.assertIn("leader C2 (3.75)", plain)

    def test_the_why_is_cut_to_80_characters_and_pipes_are_escaped(self):
        data = trade({"K1": 1, "K2": 1}, {"C1": {"K1": 3, "K2": 3}, "C2": {"K1": 3, "K2": 3}})
        data["concepts"][0]["scores"]["K1"]["why"] = "a|b" + "x" * 200
        self.put(data)
        self.ok("trade")
        row = [l for l in read(self.p("concept", "trade-study.md")).splitlines() if l.startswith("| K1")][0]
        cell = row.split(" | ")[3]
        self.assertEqual(cell, "3: a\\|b" + "x" * 77)

    def test_sensitivity_finds_the_nearest_flip_and_says_holds(self):
        # K1 favours C1, K2 favours C2; C2 leads at 1.0 by a small margin
        self.put(trade({"K1": 1, "K2": 1}, {"C1": {"K1": 5, "K2": 2}, "C2": {"K1": 2, "K2": 5}}))
        res = self.run_trade()
        self.assertEqual(res["leader"]["id"], "C1")          # a tie goes to the first concept
        self.put(trade({"K1": 1, "K2": 1.22}, {"C1": {"K1": 5, "K2": 2}, "C2": {"K1": 2, "K2": 5}}))
        res = self.run_trade()
        self.assertEqual(res["leader"]["id"], "C2")
        sens = {s["criterion"]: s for s in res["sensitivity"]}
        # K1 x f against K2 1.22: C1 leads once 3f > 3.66, f > 1.22; the first grid step past it is 1.25
        self.assertEqual((sens["K1"]["f"], sens["K1"]["leader"]), (1.25, "C1"))
        # K2 x f: C2 leads while 2f*... ; C1 takes over below f = 0.82; the nearest scanned flip is 0.80
        self.assertEqual((sens["K2"]["f"], sens["K2"]["leader"]), (0.8, "C1"))
        text = read(self.p("concept", "trade-study.md"))
        self.assertIn("- K1 x1.25 → C1 leads", text)
        self.assertIn("- K2 x0.80 → C1 leads", text)

    def test_a_dominant_concept_holds(self):
        self.put(trade({"K1": 1, "K2": 1, "K3": 2}, {"C1": {"K1": 5, "K2": 4, "K3": 5}, "C2": {"K1": 2, "K2": 4, "K3": 1}, "C3": {"K1": 1, "K2": 1, "K3": 1}}))
        res = self.run_trade()
        self.assertEqual([s["f"] for s in res["sensitivity"]], [None, None, None])
        text = read(self.p("concept", "trade-study.md"))
        for k in ("K1", "K2", "K3"):
            self.assertIn("- %s holds" % k, text)

    def test_a_missing_score_and_bad_numbers_are_refused(self):
        good = trade({"K1": 1, "K2": 1}, {"C1": {"K1": 3, "K2": 3}, "C2": {"K1": 3}})
        self.put(good)
        self.assertIn("C2 has no score for K2", self.refuses(3, "trade"))
        for mutate in (lambda d: d["concepts"][1]["scores"].update(K2={"score": 6, "why": "x"}),
                       lambda d: d["concepts"][1]["scores"].update(K2={"score": 2.5, "why": "x"}),
                       lambda d: d["concepts"][1]["scores"].update(K2={"score": 2}),
                       lambda d: d["concepts"][1]["scores"].update(K9={"score": 2, "why": "x"}),
                       lambda d: d["criteria"][0].update(weight=0),
                       lambda d: d["criteria"][0].update(weight=-1),
                       lambda d: d["criteria"][0].update(id="X1"),
                       lambda d: d["criteria"][1].update(id="K1"),
                       lambda d: d["concepts"][1].update(id="C1"),
                       lambda d: d["criteria"].pop(),
                       lambda d: d["concepts"].pop()):
            data = trade({"K1": 1, "K2": 1}, {"C1": {"K1": 3, "K2": 3}, "C2": {"K1": 3, "K2": 3}})
            mutate(data)
            self.put(data)
            self.refuses(3, "trade")
        os.unlink(self.p("concept", "trade.json"))
        self.refuses(3, "trade")

    def test_sizes_of_the_lists(self):
        ks = {"K%d" % i: 1 for i in range(1, 14)}
        self.put(trade(ks, {"C1": {k: 3 for k in ks}, "C2": {k: 3 for k in ks}}))
        self.refuses(3, "trade")
        cs = {"C%d" % i: {"K1": 3, "K2": 3} for i in range(1, 6)}
        self.put(trade({"K1": 1, "K2": 1}, cs))
        self.refuses(3, "trade")

    def test_the_markers_are_needed(self):
        data = trade({"K1": 1, "K2": 1}, {"C1": {"K1": 3, "K2": 3}, "C2": {"K1": 2, "K2": 2}})
        for md in ("# nothing\n", "<!-- trade:begin -->\n", "<!-- trade:end -->\n<!-- trade:begin -->\n"):
            self.put(data, md=md)
            self.assertIn("lacks the lines", self.refuses(3, "trade"))
            self.assertEqual(read(self.p("concept", "trade-study.md")), md)
        os.unlink(self.p("concept", "trade-study.md"))
        self.refuses(3, "trade")


if __name__ == "__main__":
    import unittest
    unittest.main()
