import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, "skills", "whiplash")
for path in (os.path.join(SKILL_DIR, "scripts"), os.path.join(ROOT, "scripts")):
    if path not in sys.path:
        sys.path.insert(0, path)

import generate_adapters  # noqa: E402
import repo_profile  # noqa: E402
import skill_defs  # noqa: E402
import triage  # noqa: E402


def write(root, rel, content):
    full = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


class DefinitionParsingTests(unittest.TestCase):
    def test_lenses_parse_frontmatter_question_and_order(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "lenses/beta.md",
                  "---\nname: beta\norder: 2\n---\n\n# Beta\n\n## Core question\nSecond question?\n")
            write(root, "lenses/alpha.md",
                  '---\nname: alpha\norder: 1\n---\n\n# Alpha\n\n## Core question\n"First" question\nwraps lines?\n\n## Look for\n- x\n')
            write(root, "lenses/_TEMPLATE.md",
                  "---\nname: <name>\norder: <number>\n---\n\n# Template\n\n## Core question\nTemplate question?\n")
            lenses = skill_defs.load_lenses(root)
            self.assertEqual([lens["name"] for lens in lenses], ["alpha", "beta"])
            self.assertEqual(lenses[0]["order"], 1)
            self.assertEqual(lenses[0]["question"], '"First" question wraps lines?')
            self.assertEqual(lenses[0]["file"], "lenses/alpha.md")

            write(root, "lenses/beta.md", "---\nname: beta\norder: 1\n---\n\n# Beta\n\n## Core question\nSecond?\n")
            with self.assertRaises(skill_defs.DefinitionError) as raised:
                skill_defs.load_lenses(root)
            self.assertIn("share order", str(raised.exception))

    def test_lens_frontmatter_rejects_mismatch_missing_and_unknown_keys(self):
        cases = (
            ("---\nname: wrong\norder: 1\n---\n\n## Core question\nQ?\n", "must equal filename"),
            ("---\norder: 1\n---\n\n## Core question\nQ?\n", "missing frontmatter 'name'"),
            ("---\nname: lens\norder: 1\nweight: 2\n---\n\n## Core question\nQ?\n", "unknown frontmatter key"),
            ("---\nname: lens\norder: one\n---\n\n## Core question\nQ?\n", "order must be an integer"),
            ("# Lens\n\n## Core question\nQ?\n", "missing frontmatter"),
        )
        for content, needle in cases:
            with self.subTest(needle=needle):
                with tempfile.TemporaryDirectory() as root:
                    write(root, "lenses/lens.md", content)
                    with self.assertRaises(skill_defs.DefinitionError) as raised:
                        skill_defs.load_lenses(root)
                    self.assertIn(needle, str(raised.exception))

    def test_stacks_parse_requires_stacks_list_and_load_when(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "stacks/react.md",
                  '---\nname: react\nload_when: "a package depends on React"\nrequires_stacks: [node]\n---\n\n# React\n')
            write(root, "stacks/kubernetes.md",
                  '---\nname: kubernetes\nload_when: "manifests have apiVersion and kind"\nrequires_stacks: []\n---\n\n# Kubernetes\n')
            stacks = skill_defs.load_stacks(root)
            self.assertEqual([stack["name"] for stack in stacks], ["kubernetes", "react"])
            self.assertEqual(stacks[0]["requires_stacks"], [])
            self.assertEqual(stacks[1]["requires_stacks"], ["node"])
            self.assertEqual(stacks[1]["load_when"], "a package depends on React")
            self.assertEqual(stacks[1]["file"], "stacks/react.md")

            write(root, "stacks/react.md", '---\nname: react\nload_when: "x"\nextra: y\n---\n\n# React\n')
            with self.assertRaises(skill_defs.DefinitionError) as raised:
                skill_defs.load_stacks(root)
            self.assertIn("unknown frontmatter key", str(raised.exception))


class DefinitionWiringTests(unittest.TestCase):
    def test_runtime_tables_derive_from_definitions(self):
        lenses = skill_defs.load_lenses(SKILL_DIR)
        stacks = skill_defs.load_stacks(SKILL_DIR)
        self.assertEqual(triage.LENS_ORDER, [lens["name"] for lens in lenses])
        self.assertEqual(triage.LENS_FILES, {lens["name"]: lens["file"] for lens in lenses})
        self.assertEqual(sorted(repo_profile.PACK_DETECTORS), [stack["name"] for stack in stacks])

    def test_stack_pack_detection_uses_declared_prerequisites(self):
        with tempfile.TemporaryDirectory() as repo:
            write(repo, "web/package.json", '{"dependencies": {"react": "^18.2.0"}}')
            files = ["web/package.json"]
            self.assertEqual(repo_profile.detect_stack_packs(repo, files, [{"name": "node"}]), ["react"])
            self.assertEqual(repo_profile.detect_stack_packs(repo, files, [{"name": "python"}]), [])

            write(repo, "infra/main.tf", "")
            files = ["infra/main.tf"]
            self.assertEqual(repo_profile.detect_stack_packs(repo, files, [{"name": "terraform"}]), ["terraform"])
            self.assertEqual(repo_profile.detect_stack_packs(repo, files, []), [])

    def test_generated_docs_and_commands_match_definitions(self):
        lenses = skill_defs.load_lenses(SKILL_DIR)
        stacks = skill_defs.load_stacks(SKILL_DIR)
        outputs = generate_adapters.generate_all(ROOT)
        for rel in ("skills/whiplash/SKILL.md", "README.md"):
            key = os.path.join(*rel.split("/"))
            with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8") as f:
                current = f.read().replace("\r\n", "\n")
            self.assertEqual(outputs[key], current, rel)
            self.assertIn("<!-- BEGIN GENERATED lens-table -->", current)
            self.assertIn("<!-- BEGIN GENERATED stack-pack-table -->", current)
            for lens in lenses:
                self.assertIn("| %s | %s | `%s` |" % (lens["name"], lens["question"], lens["file"]), current)
            for stack in stacks:
                self.assertIn("| %s | `%s` | %s |" % (stack["name"], stack["file"], stack["load_when"]), current)
            key = os.path.join("adapters", "opencode", "commands", "whiplash-%s.md" % lenses[0]["name"])
            self.assertIn(key, outputs)

    def test_generator_check_detects_doc_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            root = os.path.join(temp, "repo")
            shutil.copytree(SKILL_DIR, os.path.join(root, "skills", "whiplash"))
            shutil.copytree(os.path.join(ROOT, "adapters"), os.path.join(root, "adapters"))
            shutil.copy2(os.path.join(ROOT, "README.md"), os.path.join(root, "README.md"))
            quiet = io.StringIO()
            with contextlib.redirect_stdout(quiet):
                self.assertEqual(generate_adapters.main(["--check", "--root", root]), 0, quiet.getvalue())
            readme = os.path.join(root, "README.md")
            with open(readme, encoding="utf-8") as f:
                text = f.read()
            with open(readme, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("| security |", "| security-edited |", 1))
            with contextlib.redirect_stdout(quiet):
                rc = generate_adapters.main(["--check", "--root", root])
            self.assertEqual(rc, 1)
            self.assertIn("README.md (out of date)", quiet.getvalue())


if __name__ == "__main__":
    unittest.main()
