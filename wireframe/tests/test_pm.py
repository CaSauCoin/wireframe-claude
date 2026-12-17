"""The project-pm skill's files: they exist, keep their limits, and the prompts keep the rules. No app, no model."""
import json
import os
import re
import subprocess
import tempfile
import unittest

import common

PM = os.path.join(common.PLUGIN, "skills", "project-pm")
CMD = os.path.join(common.PLUGIN, "commands")
EVALS = os.path.join(common.PLUGIN, "evals")
CUES = ["design me", "design meeting", "new design", "new circuit", "design a ", "make me", "create a "]
FILES = ["SKILL.md", "reference.md",
         "templates/requirements.md", "templates/plan.md", "templates/journal.md", "templates/report.md",
         "templates/meeting-request.md", "prompts/work-order.md", "prompts/rework.md"]
CASES = ["pm-intake-asks-po-only", "pm-verify-not-trust", "pm-report-cites-sources", "pm-conflict-goes-to-po", "pm-cap-asks-first"]


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def nonblank(text):
    return [l for l in text.splitlines() if l.strip()]


class PmFilesTests(unittest.TestCase):
    def test_every_file_exists(self):
        for fn in FILES:
            self.assertTrue(os.path.isfile(os.path.join(PM, fn)), fn)

    def test_skill_front_matter_names_pm(self):
        fm = front(read(PM, "SKILL.md"))
        self.assertRegex(fm, r"(?m)^name: project-pm$")
        self.assertRegex(fm, r"(?m)^description: .+")

    def test_line_limits(self):
        self.assertLessEqual(len(read(PM, "SKILL.md").splitlines()), 170)
        self.assertLessEqual(len(read(PM, "reference.md").splitlines()), 120)

    def test_prompts_end_in_english_and_carry_no_router_cue(self):
        for fn in ("work-order.md", "rework.md"):
            text = read(PM, "prompts", fn)
            self.assertEqual(nonblank(text)[-1], "Answer in English.", fn)
            for cue in CUES:
                self.assertNotIn(cue, text.lower(), (fn, cue))

    def test_work_order_placeholders(self):
        text = read(PM, "prompts", "work-order.md")
        for ph in ("<<WP>>", "<<REQ_LINES>>", "<<DONE_WHEN>>"):
            self.assertIn(ph, text)
        self.assertIn("Report form:", text)


class PmCommandTests(unittest.TestCase):
    def test_commands_have_a_description_and_name_the_skill(self):
        for fn in ("pm.md", "pm-status.md"):
            text = read(CMD, fn)
            self.assertRegex(front(text), r"(?m)^description: .+", fn)
            self.assertIn("`project-pm` skill", text, fn)

    def test_status_changes_nothing(self):
        self.assertIn("changes nothing", read(CMD, "pm-status.md"))

    def test_pm_refuses_in_a_room(self):
        self.assertIn("room.json", read(CMD, "pm.md"))


class NameTests(unittest.TestCase):
    def test_no_skill_shares_a_name_with_a_command(self):
        """`wireframe:<name>` resolves to the command when both exist, so a skill named like a command is never loaded
        (the first /pm eval runs read commands/pm.md in place of the skill)."""
        commands = {fn[:-3] for fn in os.listdir(CMD) if fn.endswith(".md")}
        sdir = os.path.join(common.PLUGIN, "skills")
        for d in os.listdir(sdir):
            m = re.search(r"(?m)^name: (.+)$", front(read(sdir, d, "SKILL.md")))
            self.assertIsNotNone(m, d)
            self.assertNotIn(m.group(1).strip(), commands, d)


class PmEvalTests(unittest.TestCase):
    def test_every_case_is_complete(self):
        for case in CASES:
            if os.path.isfile(os.path.join(EVALS, case, "case.yaml")):
                self._yaml_case(case)
                continue
            fm = front(read(EVALS, case, "prompt.md"))
            for key in ("name", "runs", "allowed_tools"):
                self.assertRegex(fm, r"(?m)^%s:" % key, (case, key))
            self.assertIn("name: " + case, fm)
            gdir = os.path.join(EVALS, case, "graders")
            graders = [f for f in os.listdir(gdir) if f.endswith(".md")]
            self.assertTrue(graders, case)
            for g in graders:
                self.assertRegex(front(read(gdir, g)), r"(?m)^type: ", (case, g))

    def _yaml_case(self, case):
        """A case with staged records: case.yaml written as JSON (YAML reads it), with its scaffold beside it."""
        text = read(EVALS, case, "case.yaml")
        c = json.loads(text[text.index("{"):])
        self.assertEqual(c["name"], case)
        self.assertEqual(c["schema_version"], "1.1")
        self.assertGreaterEqual(c["runs"], 1)
        self.assertTrue(c["execution"]["prompt"].strip(), case)
        self.assertTrue(c["execution"]["allowed_tools"], case)
        self.assertNotIn("Bash", c["execution"]["allowed_tools"], case)
        script = c["context"]["scaffold_script"]
        self.assertTrue(os.path.isfile(os.path.join(EVALS, case, script)), case)
        self.assertTrue(c["graders"], case)
        for g in c["graders"]:
            self.assertIn(g["type"], ("llm", "tool_used", "file_exists", "regex"), (case, g))
            self.assertTrue(g["name"], case)

    def test_the_scaffolds_write_only_pm_records(self):
        for case in CASES:
            path = os.path.join(EVALS, case, "scaffold.sh")
            if not os.path.isfile(path):
                continue
            with tempfile.TemporaryDirectory() as d:
                subprocess.run(["bash", path], cwd=d, check=True)
                made = sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs)
                self.assertEqual(made, ["pm/journal.md", "pm/plan.md", "pm/requirements.md"], case)

if __name__ == "__main__":
    unittest.main()
