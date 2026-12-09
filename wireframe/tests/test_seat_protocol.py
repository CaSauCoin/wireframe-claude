import hashlib
import json
import os
import unittest

import common
from roomlib import guard, policy, seat_protocol as sp

DATA = os.path.join(common.PLUGIN, "data")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def describe(**over):
    d = {"protocol": "1.0", "app": "wfs", "app_name": "WireFrameShape", "app_version": "0.42.0", "seat": "mechanics", "mode": "app",
         "allow": "allowed", "allow_where": "the meeting card in WireFrameShape's Penalty panel",
         "contracts": {"statement": ["1.4"], "meeting_reads": ["1.4"]},
         "tools": {"core": list(sp.CORE_TOOLS), "app_reads": ["command_classes"]},
         "seat_rules_sha256": "a" * 64, "limits": {"turn_s": 900, "wait_s_max": 120, "kept_turns": 16},
         "app_specific": {"command_classes_sha256": "b" * 64, "command_count": 3, "chair_calls": [], "lane_scopes": ["read_project"]}}
    d.update(over)
    return d


def wfe_tools():
    props = {"ask_penalty": {"task": {}, "mode": {}, "job": {}, "wait_s": {}}, "stop": {"job": {}}, "is_busy": {}, "design_status": {},
             "read_design": {}, "read_guide": {}, "wfe_wfs_link_status": {}, "pipeline_status": {}}
    return [{"name": n, "inputSchema": {"type": "object", "properties": p}} for n, p in props.items()]


class DescribeTests(unittest.TestCase):
    def test_a_describe_with_every_key_parses(self):
        d = sp.Describe.parse(describe())
        self.assertEqual((d.app, d.seat, d.allow, d.protocol, d.app_version), ("wfs", "mechanics", "allowed", "1.0", "0.42.0"))
        self.assertEqual(d.statement_versions, ["1.4"])
        self.assertEqual(d.limits["turn_s"], 900)
        self.assertTrue(d.offers("command_classes") and d.offers("ask_penalty") and not d.offers("execute"))
        self.assertFalse(d.inferred)
        self.assertEqual(sp.compatible(d, "mechanics"), (True, ""))

    def test_unknown_keys_are_ignored_and_bad_ones_refused(self):
        sp.Describe.parse(dict(describe(), future_key={"x": 1}))
        for bad in ({"app": "other"}, {"seat": "chair"}, {"mode": "headless"}, {"allow": "yes"}, {"protocol": "one"}, {"app_version": ""},
                    {"app_version": "x" * 65}, {"allow_where": "x" * 201}, {"seat_rules_sha256": "ABC"}, {"seat_rules_sha256": 5},
                    {"contracts": []}, {"tools": {"core": "ask_penalty"}}, {"tools": {"core": [1]}},
                    {"limits": {"turn_s": "900", "wait_s_max": 120, "kept_turns": 16}}, {"limits": {"turn_s": 900}},
                    {"app_specific": []}):
            with self.assertRaises(sp.SeatError, msg=bad) as cm:
                sp.Describe.parse(describe(**bad))
            self.assertEqual(cm.exception.code, "incompatible")
        with self.assertRaises(sp.SeatError):
            sp.Describe.parse("not an object")
        d = sp.Describe.parse(describe(seat_rules_sha256=None))
        self.assertIsNone(d.seat_rules_sha256)

    def test_an_old_wireframeeda_lane_is_inferred_from_its_tools(self):
        d = sp.Describe.infer({"name": "wireframe", "version": "3.1"}, wfe_tools())
        self.assertTrue(d.inferred)
        self.assertEqual((d.app, d.seat, d.app_version, d.allow), ("wfe", "electronics", "3.1", "unknown"))
        self.assertNotIn("seat_describe", d.core)
        self.assertEqual(d.core, ["ask_penalty", "stop", "is_busy", "design_status", "read_design", "read_guide"])
        self.assertEqual(d.app_reads, ["wfe_wfs_link_status", "pipeline_status"])
        self.assertEqual(sp.compatible(d, "electronics"), (True, ""))
        self.assertFalse(sp.compatible(d, "mechanics")[0])

    def test_a_lane_without_the_fingerprint_is_incompatible(self):
        info = {"name": "wireframe", "version": "3"}
        for tools in ([t for t in wfe_tools() if t["name"] != "is_busy"], [t for t in wfe_tools() if t["name"] != "stop"],
                      [dict(t, inputSchema={"properties": {"task": {}}}) if t["name"] == "ask_penalty" else t for t in wfe_tools()], [], "x"):
            with self.assertRaises(sp.SeatError):
                sp.Describe.infer(info, tools)
        with self.assertRaises(sp.SeatError):
            sp.Describe.infer({"name": "wireframeshape"}, wfe_tools())

    def test_another_major_version_is_incompatible(self):
        ok, why = sp.compatible(sp.Describe.parse(describe(protocol="2.0")), "mechanics")
        self.assertFalse(ok)
        self.assertIn("2.0", why)
        self.assertTrue(sp.compatible(sp.Describe.parse(describe(protocol="1.7")), "mechanics")[0])
        self.assertFalse(sp.compatible(sp.Describe.parse(describe(contracts={"statement": ["1.5"], "meeting_reads": ["1.4"]})), "mechanics")[0])
        self.assertFalse(sp.compatible(sp.Describe.parse(describe(tools={"core": ["seat_describe"], "app_reads": []})), "mechanics")[0])


class RefusalTests(unittest.TestCase):
    def res(self, text, structured=None, error=True):
        r = {"content": [{"type": "text", "text": text}], "isError": error}
        if structured is not None:
            r["structuredContent"] = structured
        return r

    def test_a_typed_refusal_wins_over_its_text(self):
        r = self.res("declined by the person", {"refusal": {"code": "needs_allow", "message": "m", "ran": False, "counted": False}})
        self.assertEqual(sp.refusal_of(r), ("needs_allow", "m"))
        err = {"code": -32000, "message": "something else", "data": {"refusal": {"code": "lane_held", "message": "held"}}}
        self.assertEqual(sp.refusal_of(rpc_error=err), ("lane_held", "held"))
        self.assertEqual(sp.refusal_of(self.res("x", {"refusal": {"code": "brand_new", "message": "m"}}))[0], "refused")

    def test_every_legacy_sentence_maps_to_its_code(self):
        wfe = {
            "waiting for the person to allow": "needs_allow",
            "This WireFrame is waiting for the person to allow the meeting": "needs_allow",
            "The person declined the design meeting": "declined",
            "another design meeting is already connected to this WireFrame": "lane_held",
            "ask_penalty is not a tool this connection offers": "not_offered",
            "this connection asks consult turns only": "not_consult",
            "stop names the consult turn": "stop_needs_job",
            "consult turn 3 is still running; poll it": "seat_busy",
            "still working on the last request": "seat_busy",
            "there is no consult turn with that job id": "no_such_job",
            "cannot run a consult turn: no project is open": "seat_unavailable",
            "no agent is connected": "seat_unavailable",
            "the account's quota is spent": "quota",
            "out of credits": "quota",
            "some other refusal": "refused",
        }
        for text, code in wfe.items():
            self.assertEqual(sp.refusal_of(self.res(text))[0], code, text)
        self.assertEqual(sp.refusal_of(rpc_error={"code": -32000, "message": "another design meeting is already connected to this WireFrame"})[0], "lane_held")
        self.assertEqual(sp.refusal_of(rpc_error={"code": -32602, "message": "bad"})[0], "bad_arguments")
        self.assertIsNone(sp.refusal_of(rpc_error={"code": -32603, "message": "boom"}))
        self.assertIsNone(sp.refusal_of())

    def test_a_consult_result_is_a_turn_not_a_refusal(self):
        for status in ("failed", "refused", "stopped", "done"):
            self.assertIsNone(sp.refusal_of(self.res("The consult turn ended without an answer: quota", {"job": 2, "status": status})), status)
        self.assertIsNone(sp.refusal_of(self.res("this meeting is declined elsewhere", error=False)))
        self.assertIsNone(sp.refusal_of({"content": []}))

    def test_codes_the_conductor_makes_are_listed(self):
        for c in ("unreachable", "incompatible", "timeout", "needs_allow", "meeting_not_open"):
            self.assertIn(c, sp.REFUSAL_CODES)


class PinTests(unittest.TestCase):
    def test_the_pinned_contract_files_match_their_manifest(self):
        base = os.path.join(DATA, "contracts", "1.4")
        with open(os.path.join(base, "MANIFEST.json")) as f:
            m = json.load(f)
        self.assertEqual(m["version"], "1.4")
        self.assertIn("wireframe-meeting-statement.schema.json", m["files"])
        for name, h in m["files"].items():
            self.assertEqual(sha(os.path.join(base, name)), h, name)
        self.assertEqual(sorted(os.listdir(base)), sorted(list(m["files"]) + ["MANIFEST.json"]))

    def test_the_pinned_protocol_text_matches_its_hash(self):
        with open(os.path.join(DATA, "seat-protocol.sha256")) as f:
            want = f.read().strip()
        self.assertEqual(sha(os.path.join(common.PLUGIN, "docs", "seat-protocol-1.0.md")), want)

    def test_the_pinned_table_and_pins_agree(self):
        self.assertEqual(policy.pins()["app_specific"]["command_classes_sha256"], policy.digest())

    def test_pin_status_compares_a_live_describe_with_the_pins(self):
        pins = policy.pins()
        live = sp.Describe.parse(describe(app_specific={"command_classes_sha256": policy.digest(), "chair_calls": pins["app_specific"]["chair_calls"]},
                                          seat_rules_sha256=pins["seat_rules_sha256"] or "a" * 64))
        self.assertEqual(policy.pin_status(live)["seat_rules"], "same" if pins["seat_rules_sha256"] else "changed")
        self.assertEqual(policy.pin_status(live)["classes"], "fresh")
        self.assertEqual(policy.pin_status(live)["chair_rule"], "same")
        moved = sp.Describe.parse(describe(seat_rules_sha256="e" * 64 if pins["seat_rules_sha256"] != "e" * 64 else "f" * 64))
        self.assertEqual(policy.pin_status(moved)["seat_rules"], "changed")
        stale = sp.Describe.parse(describe(app_specific={"command_classes_sha256": "c" * 64, "chair_calls": []}))
        self.assertEqual(policy.pin_status(stale)["classes"], "stale")
        self.assertEqual(policy.pin_status(stale)["chair_rule"], "changed")
        bare = sp.Describe.parse(describe(app_specific={}, seat_rules_sha256=None))
        self.assertEqual(policy.pin_status(bare), {"classes": "unknown", "chair_rule": "unknown", "seat_rules": "unknown"})

    def test_wireframeeda_is_pinned_and_a_moved_pin_only_warns(self):
        wp = policy.pins(policy.WFE_PINS)
        self.assertEqual((wp["app_version"], wp["seat_rules_sha256"]),
                         ("2.1.0", "33130428c456aab13ff0c11b7b845db5b42fd1cf1c16dbc4e985b6a899211a25"))
        live = sp.Describe.parse(describe(app="wfe", app_name="WireFrameEDA", seat="electronics", app_version="2.1.0", app_specific={},
                                          seat_rules_sha256=wp["seat_rules_sha256"], tools={"core": list(sp.CORE_TOOLS), "app_reads": ["wfe_wfs_link_status", "pipeline_status"]}))
        self.assertEqual(policy.pin_status(live), {"app_version": "same", "seat_rules": "same"})
        moved = sp.Describe.parse(describe(app="wfe", app_name="WireFrameEDA", seat="electronics", app_version="2.2.0", app_specific={},
                                           seat_rules_sha256="e" * 64, tools={"core": list(sp.CORE_TOOLS), "app_reads": ["wfe_wfs_link_status", "pipeline_status"]}))
        self.assertEqual(policy.pin_status(moved), {"app_version": "changed", "seat_rules": "changed"})
        self.assertEqual(policy.pin_status(live)["seat_rules"], "same")   # WFS's pins are not mixed in

    def test_the_guards_chair_rule_is_the_pinned_one(self):
        rows = policy.pins()["app_specific"]["chair_calls"]

        def set_(p, k):
            return p.get(k) is not None and p.get(k) is not False

        def matches(cond, p):
            return all((set_(p, k) if v == "set" else p.get(k) == v) for k, v in cond.items())

        def by_rule(command, p):
            for r in rows:
                if r["command"] != command:
                    continue
                if "when" in r and not matches(r["when"], p):
                    continue
                if "when_any" in r and not any(matches(c, p) for c in r["when_any"]):
                    continue
                return True
            return False

        params = [{}, {"approve": True}, {"approve": False}, {"repin": True}, {"extend": 1}, {"extend": None}, {"one_sided": ["X"]}, {"one_sided": False}]
        commands = {r["command"] for r in rows} | {"meeting.start", "meeting.options", "meeting.turn", "query", "meeting.ask"}
        for c in commands:
            for p in params:
                self.assertEqual(guard.is_chair_call(c, p), by_rule(c, p), (c, p))


if __name__ == "__main__":
    unittest.main()
