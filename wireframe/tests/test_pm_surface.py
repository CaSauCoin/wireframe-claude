"""The plugin's surface: the slash menu shows /wireframe:init and /wireframe:pm only; every skill is hidden from it and
still loadable by the model; `pm where` says what a folder is; no file names a removed command. No app, no model."""
import json
import os
import re
import unittest

import common
from test_pm_cli import CliCase, write_json

PLUGIN = common.PLUGIN
CMD = os.path.join(PLUGIN, "commands")
SKILLS = os.path.join(PLUGIN, "skills")
REMOVED = ("pm-status", "room-check", "room-resume", "room-status", "room-stop", "wireframe-check", "wireframe-setup")
# `/room` and `/pm` as whole command words (not `bin/pm`, `/room.json`, `/wireframe:pm`, `/pm/`)
BARE = re.compile(r"(?<![\w:/.\-])/(?:room|pm)(?![\w.\-/:])")
SKIP_TOP = ("docs", "tests", "evals", "__pycache__", ".git")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def skill_names():
    return sorted(d for d in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, d, "SKILL.md")))


class MenuTests(unittest.TestCase):
    def test_commands_hold_exactly_init_and_pm(self):
        self.assertEqual(sorted(os.listdir(CMD)), ["init.md", "pm.md"])

    def test_every_skill_is_hidden_and_loadable(self):
        self.assertEqual(skill_names(), ["project-pm", "room-ops", "room-pm", "wireframe", "wireframe-init"])
        for d in skill_names():
            fm = front(read(SKILLS, d, "SKILL.md"))
            self.assertRegex(fm, r"(?m)^user-invocable: false$", d)
            self.assertNotIn("disable-model-invocation", fm, d)
            self.assertRegex(fm, r"(?m)^name: %s$" % re.escape(d), d)

    def test_skill_descriptions_are_short(self):
        for d in skill_names():
            m = re.search(r'(?m)^description: "(.+)"$', front(read(SKILLS, d, "SKILL.md")))
            self.assertIsNotNone(m, d)
            self.assertLess(len(m.group(1)), 250, d)

    def test_no_skill_shares_a_name_with_a_command(self):
        commands = {fn[:-3] for fn in os.listdir(CMD)}
        self.assertEqual(commands, {"init", "pm"})
        self.assertFalse(commands & set(skill_names()))

    def test_the_pm_command_injects_where_and_names_the_skills(self):
        text = read(CMD, "pm.md")
        self.assertIn('!`"${CLAUDE_PLUGIN_ROOT}/bin/pm" where 2>&1 || true`', text)
        self.assertRegex(front(text), r"(?m)^allowed-tools: Bash\(.*bin/pm.*\)$")
        for name in ("project-pm", "room-pm", "room-ops", "wireframe-init"):
            self.assertIn("`%s`" % name, text)
        for word in ("status", "check", "resume", "stop"):
            self.assertIn(word, front(text) + text)
        for name in ("project-pm", "room-pm", "room-ops", "wireframe-init"):
            self.assertIn("Skill(wireframe:%s)" % name, front(text))
        self.assertIn("holds no project and no meeting room", text)

    def test_the_entries_may_read_the_plugin_and_call_pm_one_plain_command_at_a_time(self):
        # A real headless run (2026-12-17): without these, loading a skill, reading a phase file and a chained pm call each stopped to ask.
        for rel in ("commands/pm.md", "commands/init.md", "skills/project-pm/SKILL.md", "skills/room-pm/SKILL.md", "skills/wireframe-init/SKILL.md"):
            self.assertIn("Read(/${CLAUDE_PLUGIN_ROOT}/**)", front(read(os.path.join(PLUGIN, rel))), rel)
        for rel in ("skills/project-pm/SKILL.md", "skills/wireframe-init/SKILL.md"):
            self.assertIn("one plain call", read(os.path.join(PLUGIN, rel)), rel)
        self.assertIn("mcp__plugin_wireframe_room__wireframe_check", front(read(os.path.join(PLUGIN, "skills/wireframe-init/SKILL.md"))))

    def test_the_init_command_names_its_skill(self):
        text = read(CMD, "init.md")
        self.assertIn("`wireframe-init`", text)
        self.assertIn("Skill(wireframe:wireframe-init)", front(text))
        self.assertIn("/wireframe:init", front(text))
        self.assertRegex(front(text), r"(?m)^description: .+")

    def test_room_ops_has_the_four_sections(self):
        text = read(SKILLS, "room-ops", "SKILL.md")
        for h in ("## check", "## status", "## resume", "## stop"):
            self.assertIn(h, text)

    def test_the_status_section_lives_in_project_pm(self):
        self.assertIn("## When the PO asks how things stand", read(SKILLS, "project-pm", "SKILL.md"))


class WhereTests(CliCase):
    def where(self, cwd):
        code, out, err = self.pm("where", cwd=cwd)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertEqual(out.count("\n"), 1, out)
        return out.strip()

    def test_a_room(self):
        room = os.path.join(self.tmp, "room")
        write_json(os.path.join(room, "room.json"), {"nonsense": True})
        self.assertEqual(self.where(room), "room " + os.path.realpath(room))
        self.assertEqual(sorted(os.listdir(room)), ["room.json"])

    def test_a_project_and_a_subfolder_of_it(self):
        self.ok("init", "--product", "WB")
        root = os.path.realpath(self.proj)
        want = "project %s phase P0 gates G1=pending G2=pending G3=pending G4=pending G5=pending" % root
        self.assertEqual(self.where(self.proj), want)
        sub = os.path.join(self.proj, "src", "deep")
        os.makedirs(sub)
        self.assertEqual(self.where(sub), want)

    def test_an_empty_folder_creates_nothing(self):
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        self.assertEqual(self.where(empty), "none " + os.path.realpath(empty))
        self.assertEqual(os.listdir(empty), [])
        self.assertFalse(os.path.exists(os.path.join(self.data, "wireframe")))

    def test_a_room_inside_a_project_is_a_room(self):
        self.ok("init", "--product", "WB")
        write_json(os.path.join(self.proj, "room.json"), {"x": 1})
        self.assertTrue(self.where(self.proj).startswith("room "))

    def test_a_broken_state_still_exits_zero(self):
        self.ok("init", "--product", "WB")
        with open(os.path.join(self.proj, "pm", "state.json"), "w") as f:
            f.write("not json")
        line = self.where(self.proj)
        self.assertTrue(line.startswith("project "), line)
        self.assertIn("phase unreadable", line)

    def test_json_form(self):
        code, out, err = self.pm("where", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["where"].startswith("none "))


class NoRemovedNamesTests(unittest.TestCase):
    def files(self):
        for base, dirs, names in os.walk(PLUGIN):
            rel = os.path.relpath(base, PLUGIN)
            if rel == ".":
                dirs[:] = [d for d in dirs if d not in SKIP_TOP]
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "results")]
            for n in names:
                if n.endswith((".pyc", ".png", ".jpg")):
                    continue
                yield os.path.join(base, n)

    def test_no_file_names_a_removed_command(self):
        """docs/design/, the tests, the eval prompts and the README's "Changes" history are left as they were."""
        bad = []
        for p in self.files():
            try:
                text = read(p)
            except (UnicodeDecodeError, OSError):
                continue
            if os.path.basename(p) == "README.md" and os.path.dirname(p) == PLUGIN:
                text = text.split("\n## Changes\n")[0]
            for n, line in enumerate(text.splitlines(), 1):
                if any(r in line for r in REMOVED) or BARE.search(line):
                    bad.append("%s:%d: %s" % (os.path.relpath(p, PLUGIN), n, line.strip()[:100]))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
