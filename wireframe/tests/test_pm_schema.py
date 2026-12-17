import os
import unittest

import common
from pmlib import schema, store


def errs(obj, sch):
    return schema.validate(obj, sch)


class ValidatorTests(unittest.TestCase):
    def test_types_including_a_list_of_types(self):
        self.assertEqual(errs(1, {"type": "integer"}), [])
        self.assertTrue(errs(True, {"type": "integer"}))
        self.assertTrue(errs(True, {"type": "number"}))
        self.assertTrue(errs(1.5, {"type": "integer"}))
        self.assertEqual(errs(None, {"type": ["string", "null"]}), [])
        self.assertTrue(errs(3, {"type": ["string", "null"]}))
        for v, t in (({}, "object"), ([], "array"), ("s", "string"), (False, "boolean"), (None, "null"), (2.5, "number")):
            self.assertEqual(errs(v, {"type": t}), [], t)

    def test_required_properties_and_additional_properties_name_the_path(self):
        s = {"type": "object", "required": ["a"], "additionalProperties": False, "properties": {"a": {"type": "object", "properties": {"b": {"type": "integer"}}}}}
        self.assertEqual(errs({"a": {"b": 1}}, s), [])
        e = errs({"a": {"b": "x"}, "z": 1}, s)
        self.assertTrue(any(x.startswith("$.a.b") for x in e), e)
        self.assertTrue(any("unexpected property z" in x for x in e), e)
        self.assertTrue(any("missing required a" in x for x in errs({}, s)))

    def test_enum_const_and_bool_is_not_a_number(self):
        self.assertEqual(errs("a", {"enum": ["a", "b"]}), [])
        self.assertTrue(errs("c", {"enum": ["a", "b"]}))
        self.assertTrue(errs(True, {"enum": [1]}))
        self.assertEqual(errs("x", {"const": "x"}), [])
        self.assertTrue(errs("y", {"const": "x"}))

    def test_numbers_strings_and_arrays_have_their_limits(self):
        self.assertTrue(errs(-1, {"minimum": 0}))
        self.assertTrue(errs(11, {"maximum": 10}))
        self.assertEqual(errs(10, {"minimum": 0, "maximum": 10}), [])
        self.assertTrue(errs("", {"minLength": 1}))
        self.assertTrue(errs("abc", {"maxLength": 2}))
        self.assertTrue(errs("abc", {"pattern": "^x"}))
        self.assertEqual(errs("xbc", {"pattern": "^x"}), [])
        self.assertTrue(errs([], {"minItems": 1}))
        self.assertTrue(errs([1, 2], {"maxItems": 1}))
        e = errs([1, "a"], {"items": {"type": "integer"}})
        self.assertEqual(len(e), 1)
        self.assertIn("$[1]", e[0])


def good_state():
    caps = {k: None for k in store.UNITS}
    return {"schema": "pm-state/1", "project_id": "a" * 32, "product": "SK-1", "lane": "full", "po_language": "vi", "phase": "P2", "guard": "on",
            "gates": {g: {"state": "pending", "at": None, "ledger_ref": None, "reason": None} for g in ("G1", "G2", "G3", "G4", "G5")},
            "reqs": [{"id": "REQ-1", "state": "open", "check": None}],
            "wps": [{"id": "WP-E1", "member": "wfe", "state": "planned", "depends": [], "cap": {"jobs": 2, "reworks": 1}, "attempts": 0}],
            "jobs": [], "hlr": ["001"], "web_research": "ask", "concept_choice": None, "budget": {"caps": dict(caps, jobs=3), "used": {k: 0 for k in store.UNITS}, "warn_at": 0.8},
            "open_questions": 0, "created": "2026-12-17T00:00:00.000Z", "updated": "2026-12-17T00:00:00.000Z"}


def good_job():
    return {"job_key": "0123456789abcdef", "member": "wfe", "wp": "WP-E1", "attempt": 1, "supersedes": None, "goal": "g",
            "inputs": [{"ref": "x", "sha256": None}], "checks": ["C-1"], "budget": {"jobs": None, "tokens": 1000, "member_calls": None, "minutes": None},
            "state": "queued", "app_job": None, "usage": {k: 0 for k in ("tokens_in", "tokens_out", "cache_read", "member_calls", "seconds")},
            "verdicts": [], "claim": None, "times": {"created": "2026-12-17T00:00:00.000Z", "started": None, "ended": None}}


def good_checks():
    return [{"id": "C-1", "req": "REQ-1", "metric": "mass", "comparator": "<=", "value": 30, "unit": "g", "tolerance": 1, "member": "wfs", "tool": "measure", "field": "mass_g"},
            {"id": "C-2", "req": "REQ-2", "metric": "width", "comparator": "in_range", "value": [10, 12], "unit": "mm", "member": "wfs", "tool": "measure", "field": "w"}]


class SchemaFileTests(unittest.TestCase):
    def test_the_schema_files_are_json_and_accept_a_valid_example(self):
        for n in ("state", "job", "checks"):
            self.assertTrue(os.path.isfile(os.path.join(store.SCHEMAS, n + ".schema.json")))
        self.assertEqual(errs(good_state(), store.schema_of("state")), [])
        self.assertEqual(errs(good_job(), store.schema_of("job")), [])
        self.assertEqual(errs(good_checks(), store.schema_of("checks")), [])

    def test_state_rejects_a_missing_field_a_bad_enum_and_an_extra_property(self):
        sch = store.schema_of("state")
        s = good_state()
        del s["phase"]
        self.assertTrue(any("missing required phase" in e for e in errs(s, sch)))
        s = good_state()
        s["lane"] = "slow"
        self.assertTrue(any("$.lane" in e for e in errs(s, sch)))
        s = good_state()
        s["extra"] = 1
        self.assertTrue(any("unexpected property extra" in e for e in errs(s, sch)))
        s = good_state()
        s["gates"]["G3"]["state"] = "maybe"
        self.assertTrue(errs(s, sch))
        s = good_state()
        s["wps"][0]["id"] = "WP-X1"
        self.assertTrue(errs(s, sch))
        s = good_state()
        del s["gates"]["G5"]
        self.assertTrue(errs(s, sch))

    def test_job_rejects_a_missing_field_a_bad_enum_and_an_extra_property(self):
        sch = store.schema_of("job")
        j = good_job()
        del j["goal"]
        self.assertTrue(errs(j, sch))
        j = good_job()
        j["state"] = "done"
        self.assertTrue(errs(j, sch))
        j = good_job()
        j["times"]["whenever"] = 1
        self.assertTrue(errs(j, sch))
        j = good_job()
        j["goal"] = "x" * 2001
        self.assertTrue(errs(j, sch))
        j = good_job()
        j["job_key"] = "nothex"
        self.assertTrue(errs(j, sch))

    def test_checks_reject_a_missing_field_a_bad_enum_and_an_extra_property(self):
        sch = store.schema_of("checks")
        c = good_checks()
        del c[0]["unit"]
        self.assertTrue(errs(c, sch))
        c = good_checks()
        c[0]["comparator"] = "~"
        self.assertTrue(errs(c, sch))
        c = good_checks()
        c[1]["colour"] = "red"
        self.assertTrue(errs(c, sch))
        c = good_checks()
        c[1]["value"] = [1]
        self.assertTrue(errs(c, sch))
        self.assertTrue(errs({"id": "C-1"}, sch))


if __name__ == "__main__":
    unittest.main()
