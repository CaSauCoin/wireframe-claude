import json
import os
import stat
import time
from unittest import mock

import common
from pmlib import inbox, store
from roomlib import hooks
from test_pm_cli import CliCase, read, write_json

FAKE_KEY = "sk-" + "a1b2c3d4e5f6g7h8i9j0"


class InboxCase(CliCase):
    def hook(self, prompt, cwd=None, session="s9", event="UserPromptSubmit"):
        env = dict(self.env)
        with mock.patch.dict(os.environ, env, clear=True):
            return hooks.run_event(json.dumps({"hook_event_name": event, "cwd": cwd or self.proj, "session_id": session, "prompt": prompt}).encode())

    def inbox_dir(self):
        return os.path.join(self.data, "wireframe", "pm", "inbox")

    def files(self):
        try:
            return sorted(os.listdir(self.inbox_dir()))
        except OSError:
            return []

    def put(self, t_epoch, text="/pm a lamp", cwd=None, session="old"):
        """An inbox file as the hook would have written it, at time `t_epoch`."""
        os.makedirs(self.inbox_dir(), mode=0o700, exist_ok=True)
        path = os.path.join(self.inbox_dir(), "%013d-abcdef.json" % int(t_epoch * 1000))
        write_json(path, {"t": store.now_iso(t_epoch), "session_id": session, "cwd": os.path.realpath(cwd or self.proj), "text": text, "sha256": "x"})
        return path


class HookTests(InboxCase):
    def test_a_pm_prompt_is_kept_with_its_modes_and_content(self):
        self.assertIsNone(self.hook("/pm make a night light\nwith two lines"))
        [name] = self.files()
        self.assertRegex(name, r"^[0-9]{13}-[0-9a-f]{6}\.json$")
        self.assertEqual(stat.S_IMODE(os.stat(self.inbox_dir()).st_mode), 0o700)
        path = os.path.join(self.inbox_dir(), name)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        e = json.loads(read(path))
        self.assertEqual((e["text"], e["session_id"], e["cwd"]), ("/pm make a night light\nwith two lines", "s9", os.path.realpath(self.proj)))
        import hashlib
        self.assertEqual(e["sha256"], hashlib.sha256(e["text"].encode()).hexdigest())
        self.assertIsNotNone(store.parse_iso(e["t"]))

    def test_the_plugin_prefix_and_a_secret(self):
        self.hook("/wireframe:pm key is %s ok" % FAKE_KEY)
        [name] = self.files()
        text = json.loads(read(os.path.join(self.inbox_dir(), name)))["text"]
        self.assertNotIn(FAKE_KEY, text)
        self.assertIn("[REDACTED:sk_key]", text)

    def test_the_init_command_words_are_kept_but_a_bare_init_is_not(self):
        self.hook("/wireframe:init a wall box for a sensor")
        [name] = self.files()
        self.assertEqual(json.loads(read(os.path.join(self.inbox_dir(), name)))["text"], "/wireframe:init a wall box for a sensor")
        for n in self.files():
            os.unlink(os.path.join(self.inbox_dir(), n))
        for p in ("/init a wall box", "/init", "/wireframe:initx a", "/wireframe:init-now a", "hello /wireframe:init"):
            self.hook(p)
        self.assertEqual(self.files(), [])
        self.hook("/wireframe:init", session="b")
        self.assertEqual(len(self.files()), 1)

    def test_other_prompts_are_not_kept(self):
        for p in ("/pm-status", "/wireframe:pm-status", "/pmx a", "hello /pm", "make a lamp", "", "/pm-status now"):
            self.hook(p)
        self.assertEqual(self.files(), [])
        self.hook("/pm", session="b")
        self.assertEqual(len(self.files()), 1)

    def test_never_in_a_room_and_never_in_a_project(self):
        room = os.path.join(self.tmp, "room")
        os.makedirs(room)
        write_json(os.path.join(room, "room.json"), {"nonsense": True})
        self.hook("/pm a lamp", cwd=room)
        self.assertEqual(self.files(), [])
        self.ok("init")
        self.hook("/pm a lamp")
        self.assertEqual(self.files(), [])

    def test_files_older_than_24_hours_are_swept_before_writing(self):
        old = self.put(time.time() - 25 * 3600)
        fresh = self.put(time.time() - 23 * 3600, text="/pm fresh")
        self.hook("/pm now")
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(fresh))
        self.assertEqual(len(self.files()), 2)


class InitTakesTests(InboxCase):
    def test_init_makes_hlr_001_verbatim_deletes_the_file_and_writes_the_po_entry(self):
        self.hook("/pm make a night light\n\nwith  two lines, 10 mm", session="sess-7")
        words = json.loads(read(os.path.join(self.inbox_dir(), self.files()[0])))
        out = self.ok("init", "--product", "NL")
        self.assertIn("HLR 001", out)
        self.assertEqual(self.files(), [])
        led = json.loads(self.ok("ledger", "tail", "-n", "5", "--json", "--text"))
        po = [e for e in led if e["kind"] == "po"]
        self.assertEqual(len(po), 1)
        self.assertEqual((po[0]["from_inbox"], po[0]["t"], po[0]["session_id"], po[0]["text"]), (True, words["t"], "sess-7", words["text"]))
        self.assertEqual(self.state()["hlr"], ["001"])
        [name] = os.listdir(os.path.join(self.proj, "pm", "hlr"))
        self.assertRegex(name, r"^001-[0-9]{4}-[0-9]{2}-[0-9]{2}\.md$")
        text = read(os.path.join(self.proj, "pm", "hlr", name))
        self.assertTrue(text.startswith("# HLR 001\n\n- Date: "))
        self.assertIn("- Source: the PO's words (ledger %s)" % po[0]["id"], text)
        self.assertTrue(text.endswith("\n\n> make a night light\n> \n> with  two lines, 10 mm\n"), repr(text))
        self.assertTrue(any(e.get("action") == "hlr.add" for e in led))
        self.assertIn("hlr: 001", self.ok("status"))

    def test_init_makes_hlr_001_from_the_init_command_words(self):
        self.hook("/wireframe:init a wall box for a sensor, 10 mm deep")
        out = self.ok("init", "--product", "WB")
        self.assertIn("HLR 001", out)
        [name] = os.listdir(os.path.join(self.proj, "pm", "hlr"))
        text = read(os.path.join(self.proj, "pm", "hlr", name))
        self.assertTrue(text.endswith("\n\n> a wall box for a sensor, 10 mm deep\n"), repr(text))
        self.assertNotIn("wireframe:init", text)

    def test_the_orchestrator_control_words_are_never_a_requirement(self):
        for words in ("/wireframe:pm status", "/wireframe:pm check", "/wireframe:pm resume m1", "/wireframe:pm STOP", "/pm status"):
            self.hook(words)
        out = self.ok("init", "--product", "WB")
        self.assertIn("no /wireframe:pm words found", out)
        self.assertEqual(self.state()["hlr"], [])

    def test_a_requirement_that_starts_with_a_control_word_is_kept(self):
        self.hook("/wireframe:pm check the humidity every minute and show it on a small screen")
        out = self.ok("init", "--product", "WB")
        self.assertIn("HLR 001", out)

    def test_the_hook_and_pm_init_share_one_folder_when_only_the_hook_has_the_plugin_data_dir(self):
        # Claude Code sets CLAUDE_PLUGIN_DATA for hooks, not for the PM's Bash calls (seen in a real run, 2026-12-17).
        self.env["CLAUDE_PLUGIN_DATA"] = os.path.join(self.tmp, "plugin-data")
        self.hook("/wireframe:pm a wall box for a sensor")
        del self.env["CLAUDE_PLUGIN_DATA"]
        out = self.ok("init", "--product", "WB")
        self.assertIn("HLR 001", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "plugin-data")))

    def test_a_bare_init_is_not_words(self):
        self.hook("/init a wall box")
        out = self.ok("init", "--product", "WB")
        self.assertIn("no /wireframe:pm words found", out)
        self.assertEqual(self.state()["hlr"], [])

    def test_init_without_words_says_so(self):
        out = self.ok("init")
        self.assertIn('no /wireframe:pm words found: add the HLR with pm hlr add --text "..."', out)
        self.assertEqual(self.state()["hlr"], [])

    def test_only_the_same_folder_and_the_last_two_hours_count(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.put(time.time() - 60, text="/pm for the other folder", cwd=other)
        stale = self.put(time.time() - 3 * 3600, text="/pm too old")
        out = self.ok("init")
        self.assertIn("no /wireframe:pm words found", out)
        self.assertEqual(len(self.files()), 2)
        self.assertTrue(os.path.exists(stale))

    def test_the_newest_entry_wins_and_a_bare_pm_is_not_words(self):
        self.put(time.time() - 600, text="/pm older words")
        self.put(time.time() - 300, text="/pm newer words")
        self.put(time.time() - 10, text="/pm")
        self.ok("init")
        [name] = os.listdir(os.path.join(self.proj, "pm", "hlr"))
        self.assertIn("> newer words", read(os.path.join(self.proj, "pm", "hlr", name)))
        self.assertEqual(len(self.files()), 2)

    def test_a_secret_never_reaches_the_hlr(self):
        self.hook("/pm use key %s for it" % FAKE_KEY)
        self.ok("init")
        [name] = os.listdir(os.path.join(self.proj, "pm", "hlr"))
        self.assertNotIn(FAKE_KEY, read(os.path.join(self.proj, "pm", "hlr", name)))
        self.assertNotIn(FAKE_KEY, read(os.path.join(self.proj, "pm", "ledger.jsonl")))


if __name__ == "__main__":
    import unittest
    unittest.main()
