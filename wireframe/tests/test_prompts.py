import json
import os
import unittest

import common
from roomlib import config, init

P = os.path.join(common.PLUGIN, "skills", "room-pm", "prompts")
CUES = ["design me", "design meeting", "new design", "new circuit", "design a ", "make me", "create a "]
FILES = {"requirements": "Requirements", "critique": "Critique", "pushback": "Pushback", "followup": "Followup", "question": "Question", "stack_up": "StackUp"}


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class PromptShapeTests(unittest.TestCase):
    def test_no_template_carries_a_router_cue(self):
        for fn in os.listdir(P):
            text = read(os.path.join(P, fn)).lower()
            for cue in CUES:
                self.assertNotIn(cue, text, (fn, cue))

    def test_every_template_ends_with_english_then_the_form(self):
        for fn in FILES:
            lines = [l for l in read(os.path.join(P, fn + ".md")).splitlines() if l.strip()]
            self.assertEqual(lines[-2:], ["Answer in English.", "<<FORM: paste prompts/form.md with <<SEAT>> set to the seat>>"], fn)

    def test_the_form_names_no_one_seats_side(self):
        body = read(os.path.join(P, "form.md")).replace("<<SEAT>>", "")
        self.assertEqual(body.count("mechanics"), 1)        # only the list of who a question may go to
        self.assertEqual(body.count("electronics"), 1)
        self.assertIn("mechanics|electronics|moderator|chair", body)
        for phrase in ("what the mechanics need", "the board side", "WireFrameShape", "WireFrameEDA", "WFS"):
            self.assertNotIn(phrase, body)

    def test_no_template_carries_a_rules_block(self):
        for fn in os.listdir(P):
            self.assertFalse(fn.startswith("rules-"), fn)
            text = read(os.path.join(P, fn))
            self.assertNotIn("<<RULES", text, fn)
            self.assertNotIn("Answer only. Change nothing", text, fn)
            self.assertNotIn("meeting.rs", text, fn)

    def test_the_form_names_only_keys_of_the_pinned_statement_schema(self):
        form = read(os.path.join(P, "form.md"))
        self.assertEqual(form.count("<<SEAT>>"), 2)
        lines = form.splitlines()
        obj = json.loads(lines[1].replace("<<SEAT>>", "mechanics"))
        base = os.path.join(common.PLUGIN, "data", "contracts", "1.4")
        schema = json.load(open(os.path.join(base, "wireframe-meeting-statement.schema.json")))
        meeting = json.load(open(os.path.join(base, "wireframe-meeting.schema.json")))
        self.assertEqual(obj["schema_version"], "1.4")
        self.assertEqual(obj["items"][0]["numbers"][0]["call"], {"tool": "the tool you called", "id": "its call id, when given"})
        checked = []

        def walk(value, node, path):
            if "$ref" in node:
                ref = node["$ref"].split("#", 1)
                if ref[0] not in ("", "wireframe-meeting.schema.json"):
                    return                       # common.schema.json is not pinned: plain strings and ids only
                target = meeting
                for part in ref[1].lstrip("/").split("/"):
                    target = target[part]
                node = target
            if isinstance(value, dict):
                props = node.get("properties")
                self.assertIsInstance(props, dict, path)
                for k, v in value.items():
                    self.assertIn(k, props, "%s.%s is not a key of the pinned statement schema" % (path, k))
                    checked.append(k)
                    walk(v, props[k], path + "." + k)
            elif isinstance(value, list) and isinstance(node.get("items"), dict):
                for v in value:
                    walk(v, node["items"], path + "[]")

        walk(obj, schema, "statement")
        for k in ("schema_version", "seat", "items", "item", "requirements", "questions", "answers", "challenges", "proposal", "not_measured", "changed"):
            self.assertIn(k, checked)
        for k in ("what", "value", "unit", "source", "call", "ref", "tool", "id"):
            self.assertIn(k, checked, k)               # the number's keys are checked against the pinned meeting schema
        self.assertEqual(lines[0].count("exactly the ids above"), 1)
        self.assertIn("call.id when your tool gave one", form)

    def test_critique_and_followup_carry_the_other_seats_statements(self):
        for fn in ("critique", "followup"):
            self.assertIn("The other seat's statements:", read(os.path.join(P, fn + ".md")))
        self.assertNotIn("The other seat's statements", read(os.path.join(P, "requirements.md")))

    def test_the_templates_in_the_plugin_match_what_init_writes(self):
        cfg = config.validate({"room": 1, "exchange": "/abs/path/to/project/mechanical/link"})
        self.assertEqual(json.loads(read(os.path.join(common.PLUGIN, "templates", "settings.json"))), init.settings_for(cfg))
        cfg = config.validate(json.loads(read(os.path.join(common.PLUGIN, "templates", "room.json"))))
        self.assertEqual(cfg["boards"], ["sk1-main", "sk1-io"])


if __name__ == "__main__":
    unittest.main()
