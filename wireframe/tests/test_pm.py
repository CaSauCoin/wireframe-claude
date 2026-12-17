"""The pm skill's files: they exist, keep their limits, and the prompts keep the rules. No app, no model."""
import os
import re
import unittest

import common

PM = os.path.join(common.PLUGIN, "skills", "pm")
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
        self.assertRegex(fm, r"(?m)^name: pm$")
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
            self.assertIn("`pm` skill", text, fn)

    def test_status_changes_nothing(self):
        self.assertIn("changes nothing", read(CMD, "pm-status.md"))

    def test_pm_refuses_in_a_room(self):
        self.assertIn("room.json", read(CMD, "pm.md"))


class PmEvalTests(unittest.TestCase):
    def test_every_case_is_complete(self):
        for case in CASES:
            fm = front(read(EVALS, case, "prompt.md"))
            for key in ("name", "runs", "allowed_tools"):
                self.assertRegex(fm, r"(?m)^%s:" % key, (case, key))
            self.assertIn("name: " + case, fm)
            gdir = os.path.join(EVALS, case, "graders")
            graders = [f for f in os.listdir(gdir) if f.endswith(".md")]
            self.assertTrue(graders, case)
            for g in graders:
                self.assertRegex(front(read(gdir, g)), r"(?m)^type: ", (case, g))


if __name__ == "__main__":
    unittest.main()
