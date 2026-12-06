import json
import unittest

import common  # noqa: F401
from roomlib.statement import last_statement

S1 = {"schema_version": "1.4", "seat": "mechanics", "items": [{"item": "A", "requirements": ["first"]}], "changed": "nothing"}
S2 = {"schema_version": "1.4", "seat": "mechanics", "items": [{"item": "A", "requirements": ["second {braces} \"quoted\""]}], "changed": "nothing"}


class StatementTests(unittest.TestCase):
    def test_picks_the_last_statement_among_fences_and_prose(self):
        text = "draft:\n```json\n%s\n```\nno wait {stray brace\nfinal:\n```json\n%s\n```\nthanks }" % (json.dumps(S1), json.dumps(S2))
        self.assertEqual(last_statement(text), S2)

    def test_ignores_an_earlier_draft_when_the_later_is_not_a_statement(self):
        text = json.dumps(S1) + "\nand then {\"schema_version\": \"1.3\", \"seat\": \"mechanics\", \"items\": []}"
        self.assertEqual(last_statement(text), S1)

    def test_none_without_a_statement_or_for_another_seat(self):
        self.assertIsNone(last_statement("no json here"))
        self.assertIsNone(last_statement(json.dumps(dict(S1, seat="electronics"))))
        self.assertIsNone(last_statement(json.dumps(dict(S1, items="x"))))
        self.assertIsNone(last_statement(None))
        self.assertIsNone(last_statement(""))

    def test_key_order_does_not_matter(self):
        s = {"items": [{"item": "A"}], "changed": "nothing", "seat": "mechanics", "schema_version": "1.4"}
        self.assertEqual(last_statement("x " + json.dumps(s)), s)

    def test_hostile_text_never_raises(self):
        for bad in ("{" * 10000, "[" * 10000 + '"schema_version"', '{"schema_version": "1.4", ' * 2000,
                    "x" * 10_000_000, "}{" * 5000, '"schema_version"' * 3000, "\ud800 {\"schema_version\"",
                    '{"a":' * 10000 + '{"schema_version":"1.4","seat":"mechanics","items":[]}'):
            last_statement(bad)  # must not raise
        self.assertIsNone(last_statement("{" * 10000))

    def test_balanced_but_unbalanced_tail(self):
        self.assertEqual(last_statement(json.dumps(S1) + " }}}{{{"), S1)


if __name__ == "__main__":
    unittest.main()
