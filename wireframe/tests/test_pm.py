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
PHASES = ["preflight", "discover", "clarify", "concept", "plan", "execute", "integrate", "report", "retro"]
FILES = (["SKILL.md", "reference.md"]
         + ["phases/%s.md" % p for p in PHASES]
         + ["templates/%s.md" % n for n in ("requirements", "plan", "report", "estimate", "lesson", "analysis", "concept", "trade-study", "risks",
                                            "retro", "decision", "meeting-request", "constitution")]
         + ["examples/sk1-analysis.md", "examples/sk1-requirements.md", "examples/sk1-concepts.md", "examples/sk1-estimate.md", "examples/sk1-retro.md"]
         + ["prompts/work-order.md", "prompts/rework.md", "prompts/research-brief.md"])
CASES = ["pm-intake-asks-po-only", "pm-verify-not-trust", "pm-report-cites-sources", "pm-conflict-goes-to-po", "pm-cap-asks-first",
         "pm-discover", "pm-clarify-loop", "pm-concept", "pm-estimate-card",
         "pm-firmware-not-available", "pm-retro-lessons"]
PMBIN = os.path.join(common.PLUGIN, "bin", "pm")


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
        self.assertLessEqual(len(read(PM, "SKILL.md").splitlines()), 140)
        self.assertLessEqual(len(read(PM, "reference.md").splitlines()), 200)
        for p in PHASES:
            self.assertLessEqual(len(read(PM, "phases", p + ".md").splitlines()), 90, p)
        for fn in os.listdir(os.path.join(PM, "examples")):
            self.assertLessEqual(len(read(PM, "examples", fn).splitlines()), 60, fn)

    def test_skill_may_run_pm_and_the_hard_rules_come_first(self):
        text = read(PM, "SKILL.md")
        self.assertRegex(front(text), r'(?m)^allowed-tools: Bash\(.*bin/pm.*\)$')
        self.assertLess(text.index("## Hard rules"), text.index("## Phases"))
        self.assertLess(len(text.split("## Phases")[0]), 5000 * 4)

    def test_skill_description_is_short(self):
        m = re.search(r"(?m)^description: (.+)$", front(read(PM, "SKILL.md")))
        self.assertLessEqual(len(m.group(1)), 250)

    def test_reference_has_a_table_of_contents(self):
        self.assertIn("Contents:", read(PM, "reference.md")[:400])

    def test_every_phase_file_has_the_four_parts_and_is_named_in_the_skill(self):
        skill = read(PM, "SKILL.md")
        for p in PHASES:
            text = read(PM, "phases", p + ".md")
            for h in ("## Inputs", "## Steps", "## Output", "## Exit"):
                self.assertIn(h, text, (p, h))
            self.assertIn("phases/%s.md" % p, skill, p)

    def test_no_file_mentions_the_journal(self):
        """The ledger replaced journal.md."""
        roots = [PM, CMD, EVALS, os.path.join(common.PLUGIN, "agents")]
        for root in roots:
            for r, _, fs in os.walk(root):
                for fn in fs:
                    if "results" in r.split(os.sep):
                        continue
                    with open(os.path.join(r, fn), encoding="utf-8") as f:
                        self.assertNotIn("journal", f.read().lower(), os.path.join(r, fn))

    def test_templates_carry_their_markers(self):
        self.assertIn("<!-- system:begin -->", read(PM, "templates", "concept.md"))
        self.assertIn("<!-- system:end -->", read(PM, "templates", "concept.md"))
        t = read(PM, "templates", "trade-study.md")
        self.assertIn("<!-- trade:begin -->", t)
        self.assertIn("<!-- trade:end -->", t)
        self.assertIn("Weights: why", t)

    def test_research_brief_and_agent(self):
        brief = read(PM, "prompts", "research-brief.md")
        for ph in ("<<HLR>>", "<<WEB>>", "<<FOCUS>>", "<<LANGUAGE>>"):
            self.assertIn(ph, brief)
        fm = front(read(common.PLUGIN, "agents", "pm-researcher.md"))
        self.assertRegex(fm, r"(?m)^name: pm-researcher$")
        self.assertRegex(fm, r"(?m)^tools: Read, Grep, Glob, WebSearch, WebFetch$")
        self.assertRegex(fm, r"(?m)^model: sonnet$")
        self.assertRegex(fm, r"(?m)^maxTurns: 25$")
        self.assertNotRegex(fm, r"(?m)^tools:.*\b(Write|Edit|Bash)\b")

    def test_prompts_end_in_english_and_carry_no_router_cue(self):
        for fn in ("work-order.md", "rework.md"):
            text = read(PM, "prompts", fn)
            self.assertEqual(nonblank(text)[-1], "Answer in English.", fn)
            for cue in CUES:
                self.assertNotIn(cue, text.lower(), (fn, cue))

    def test_work_order_placeholders(self):
        text = read(PM, "prompts", "work-order.md")
        for ph in ("<<WP>>", "<<REQ_LINES>>", "<<DONE_WHEN>>", "<<JOB_KEY>>", "<<CHECK_IDS>>", "<<CONTRACT", "<<LESSONS"):
            self.assertIn(ph, text)
        self.assertIn("Report form:", text)
        self.assertIn("<<JOB_KEY>>", read(PM, "prompts", "rework.md"))
        self.assertIn("<<CHECK_IDS>>", read(PM, "prompts", "rework.md"))


class PmCommandTests(unittest.TestCase):
    def test_commands_have_a_description_and_name_the_skills(self):
        pm = read(CMD, "pm.md")
        self.assertRegex(front(pm), r"(?m)^description: .+")
        self.assertIn("`project-pm`", pm)
        self.assertIn("is not `pm`", pm)
        init = read(CMD, "init.md")
        self.assertRegex(front(init), r"(?m)^description: .+")
        self.assertIn("`wireframe-init` skill", init)

    def test_status_changes_nothing(self):
        self.assertIn("Status changes nothing", read(PM, "SKILL.md"))
        self.assertIn("status section", read(CMD, "pm.md"))

    def test_pm_routes_a_room_to_the_room_skills(self):
        text = read(CMD, "pm.md")
        self.assertIn("room.json", read(PM, "phases", "preflight.md"))
        for name in ("room-pm", "room-ops"):
            self.assertIn("`%s`" % name, text)

    def test_the_command_injects_where(self):
        text = read(CMD, "pm.md")
        self.assertIn('!`"${CLAUDE_PLUGIN_ROOT}/bin/pm" where', text)
        self.assertRegex(front(text), r"(?m)^allowed-tools: Bash\(")

    def test_the_skill_names_the_five_gates(self):
        text = read(PM, "SKILL.md")
        for g in ("G1", "G2", "G3", "G4", "G5"):
            self.assertIn(g, text)
        self.assertNotIn("G6", text)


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
            self.assertRegex(fm, r"(?m)^allowed_tools: \[.*\bBash\b")
            self.assertNotRegex(fm, r"(?m)^disallowed_tools: \[.*\bBash\b")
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
        self.assertIn("Bash", c["execution"]["allowed_tools"], case)
        self.assertNotIn("Bash", c["execution"].get("disallowed_tools", []), case)
        script = c["context"]["scaffold_script"]
        self.assertTrue(os.path.isfile(os.path.join(EVALS, case, script)), case)
        self.assertTrue(c["graders"], case)
        for g in c["graders"]:
            self.assertIn(g["type"], ("llm", "tool_used", "file_exists", "regex"), (case, g))
            if g["type"] == "llm":
                self.assertIn(g.get("focus", "last_message"), ("last_message", "trace"), (case, g))
            self.assertTrue(g["name"], case)

    def test_the_scaffolds_write_only_under_pm_and_pm_status_reads_them(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", XDG_DATA_HOME=tempfile.gettempdir())
        env.pop("CLAUDE_PLUGIN_DATA", None)
        for case in CASES:
            path = os.path.join(EVALS, case, "scaffold.sh")
            if not os.path.isfile(path):
                continue
            with tempfile.TemporaryDirectory() as d:
                subprocess.run(["bash", path], cwd=d, check=True)
                made = sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs)
                self.assertTrue(made, case)
                for m in made:
                    self.assertTrue(m.startswith("pm" + os.sep), (case, m))
                self.assertIn("pm/state.json", made, case)
                self.assertIn("pm/ledger.jsonl", made, case)
                r = subprocess.run([PMBIN, "status"], cwd=d, env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, (case, r.stderr))
                self.assertIn("SK-1", r.stdout, case)

if __name__ == "__main__":
    unittest.main()


class HarnessDataTests(unittest.TestCase):
    """The plugin's harness tasks: each parses, has a known status, 3 trials, threshold 1.0; WFC is planned."""

    def test_tasks(self):
        root = os.path.join(common.PLUGIN, "harness")
        self.assertLessEqual(len(read(common.PLUGIN, "harness", "README.md").splitlines()), 50)
        found = {}
        for member in sorted(os.listdir(root)):
            if not os.path.isdir(os.path.join(root, member)):
                continue
            for task in sorted(os.listdir(os.path.join(root, member))):
                t = json.loads(read(common.PLUGIN, "harness", member, task, "task.json"))
                e = json.loads(read(common.PLUGIN, "harness", member, task, "expected.json"))
                self.assertEqual((t["member"], t["task"]), (member, task))
                self.assertIn(t["status"], ("ready", "planned"))
                self.assertEqual(t["trials"], 3)
                self.assertEqual(e["threshold"], 1.0)
                self.assertTrue(e["checks"])
                found[member] = t["status"]
        self.assertEqual(found, {"wfe": "ready", "wfs": "ready", "wfc": "planned"})
