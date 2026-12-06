import hashlib
import json
import os

import common
import test_conductor as tc
from roomlib import ledger, state


class RecorderTests(tc.ConductorBase):
    def test_the_raw_replys_hash_is_logged_and_matches_the_file(self):
        self.start()
        self.both()
        self.wait_all()
        m = state.Meeting(self.room, "m1")
        log = ledger.read(m.path("conductor.jsonl"))
        ended = {e["n"]: e["raw_sha256"] for e in log if e["event"] == "turn_ended"}
        for n, sha in ended.items():
            data = open(m.path("raw", "%d.json" % n), "rb").read()
            self.assertEqual(hashlib.sha256(data).hexdigest(), sha)
        self.assertEqual(set(ended), {1, 2})
        self.assertEqual(sorted(e["event"] for e in log if e["event"] == "turn_recorded"), ["turn_recorded"] * 2)

    def test_the_recorded_params_hold_the_prompt_as_sent_and_never_a_chair_field(self):
        self.start()
        self.both()
        self.wait_all()
        for rec in self.recorded():
            self.assertTrue(set(rec) <= {"meeting", "folder", "seat", "phase", "items", "prompt", "answer", "statement", "models", "tokens",
                                         "tool_calls", "seconds", "started_at", "status", "stand_in", "note", "corrects", "ask", "wfe_revision",
                                         "quota_spent", "job"}, set(rec))
            self.assertNotIn("said", rec)
            self.assertNotIn("via", rec)
            self.assertEqual(rec["folder"], self.cfg["exchange"])
        self.assertEqual(self.recorded()[0]["prompt"], tc.PROMPT_J + "Answer in English.\n")   # the line is added to the file, sent and recorded

    def test_corrects_and_ask_pass_through_and_nothing_is_written_under_the_exchange_meeting_folder(self):
        self.start()
        self.c.room_turns({"meeting": "m1", "phase": "question", "wait_s": 20, "turns": [
            {"seat": "mechanics", "items": ["P1-W"], "prompt": "1-m.md", "ask": 2, "corrects": 1}]})
        self.wait_all()
        rec = self.recorded()[0]
        self.assertEqual((rec["ask"], rec["corrects"]), (2, 1))
        self.assertEqual(os.listdir(os.path.join(self.cfg["exchange"], "meeting")), [])   # records only through the app's commands


if __name__ == "__main__":
    import unittest
    unittest.main()
