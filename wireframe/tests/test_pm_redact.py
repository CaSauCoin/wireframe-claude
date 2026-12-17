import unittest

import common  # noqa: F401  (puts bin/ on the import path)
from pmlib import redact


def fake(prefix, n, ch="x"):
    """Obviously fake key-shaped strings, built here so no scanner sees a real key in the source."""
    return prefix + ch * n


class RedactTests(unittest.TestCase):
    CASES = {
        "sk_key": [fake("sk-", 24), fake("sk-ant-", 30)],
        "github_token": [fake("ghp_", 30), fake("gho_", 30), fake("ghs_", 30), fake("ghu_", 30), fake("github_pat_", 30)],
        "aws_key": ["AKIA" + "A" * 16],
        "google_key": ["AIza" + "b" * 35],
        "slack_token": ["xox" + "b-" + "1" * 12, "xox" + "p-" + "1" * 12],
        "jwt": ["eyJ" + "a" * 10 + ".eyJ" + "b" * 10 + "." + "c" * 12],
        "pem_key": ["-----BEGIN RSA PRIVATE KEY-----\n" + "A" * 40 + "\n-----END RSA PRIVATE KEY-----", "-----BEGIN PRIVATE KEY-----\n" + "A" * 30],
        "bearer": ["Authorization: Bearer " + "z" * 20],
        "secret_assignment": ["api_key=" + "q" * 14, 'password: "' + "w" * 14 + '"', "TOKEN = " + "e" * 20, "client-secret: " + "r" * 16, "api-key=" + "y" * 12],
    }

    def test_each_kind_is_caught_and_replaced(self):
        for kind, samples in self.CASES.items():
            for s in samples:
                text = "before %s after" % s
                clean, kinds = redact.redact(text)
                self.assertIn(kind, kinds, s)
                self.assertIn("[REDACTED:%s]" % kind, clean)
                self.assertTrue(clean.startswith("before ") and clean.endswith(" after") or kind == "pem_key", clean)
                self.assertTrue(redact.has_secret(text), s)
                self.assertFalse(redact.has_secret(clean), clean)

    def test_ordinary_text_stays_as_it_is(self):
        for t in ["The tokens used were 1200 and max_tokens is 4000", "ask-me-anything-about-the-board-layout", "sk-short", "AKIA is a prefix",
                  "password: short", "a secret: none", "Bearer of bad news", "see https://example.com/a/b?c=d", "Chọn P1-W-2, tường 0,8 mm",
                  "ghp_ is a prefix", "token=", "The key is under the mat"]:
            self.assertEqual(redact.redact(t), (t, []), t)
            self.assertFalse(redact.has_secret(t))

    def test_it_is_idempotent_and_keeps_kinds_in_order(self):
        text = "a %s b Bearer %s" % (fake("sk-", 20), "k" * 20)
        once, kinds = redact.redact(text)
        self.assertEqual(kinds, ["sk_key", "bearer"])
        self.assertEqual(redact.redact(once), (once, []))

    def test_a_value_after_a_key_name_that_is_already_redacted_is_not_counted_twice(self):
        clean, kinds = redact.redact("token: " + fake("sk-ant-", 30))
        self.assertEqual(clean, "token: [REDACTED:sk_key]")
        self.assertEqual(kinds, ["sk_key"])

    def test_redact_value_walks_lists_and_dicts(self):
        v, kinds = redact.redact_value({"a": [fake("sk-", 20), 3, None], "b": {"c": "ok"}})
        self.assertEqual(v, {"a": ["[REDACTED:sk_key]", 3, None], "b": {"c": "ok"}})
        self.assertEqual(kinds, ["sk_key"])
        self.assertTrue(redact.find_in({"x": ["y", fake("sk-", 20)]}))
        self.assertFalse(redact.find_in({"x": ["y"]}))

    def test_non_strings_pass_through(self):
        self.assertEqual(redact.redact(None), (None, []))
        self.assertFalse(redact.has_secret(5))


if __name__ == "__main__":
    unittest.main()
