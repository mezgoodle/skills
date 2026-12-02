"""Automated repository, skill, and Antigravity plugin validation tests."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"

KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

ALLOWED_PLUGIN_KEYS = {
    "$schema",
    "name",
    "displayName",
    "description",
    "version",
    "disabled",
    "logo",
    "suggestedPrompts",
    "skills",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}


def parse_simple_yaml_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse YAML frontmatter block at the top of SKILL.md without external deps."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening '---' YAML frontmatter delimiter")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Missing closing '---' YAML frontmatter delimiter")

    fm_lines = lines[1:end_idx]
    data: dict[str, str] = {}
    current_key: str | None = None
    folded_lines: list[str] = []
    block_mode: str | None = None

    def flush_key() -> None:
        nonlocal current_key, folded_lines, block_mode
        if current_key is not None and block_mode is not None:
            joiner = " " if block_mode.startswith(">") else "\n"
            data[current_key] = joiner.join(line.strip() for line in folded_lines).strip()
        current_key = None
        folded_lines = []
        block_mode = None

    for raw in fm_lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0].isspace() and current_key is not None and block_mode is not None:
            folded_lines.append(raw)
            continue
        flush_key()
        if ":" not in raw:
            raise ValueError(f"Invalid YAML line in frontmatter: {raw!r}")
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val in (">", ">-", "|", "|-"):
            current_key = key
            block_mode = val
            folded_lines = []
        else:
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                val = val[1:-1]
            data[key] = val

    flush_key()
    body = "\n".join(lines[end_idx + 1 :])
    return data, body


class TestPluginManifest(unittest.TestCase):
    def test_plugin_json_schema_compliance(self) -> None:
        manifest_path = REPO_ROOT / "plugin.json"
        self.assertTrue(manifest_path.is_file(), "plugin.json must exist at repository root")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))

        unexpected = set(data.keys()) - ALLOWED_PLUGIN_KEYS
        self.assertEqual(unexpected, set(), f"Unexpected plugin.json keys: {unexpected}")

        self.assertIn("name", data)
        self.assertRegex(data["name"], KEBAB_CASE_RE)
        self.assertEqual(data.get("$schema"), "https://antigravity.google/schemas/v1/plugin.json")
        self.assertTrue(data.get("displayName"))
        self.assertTrue(data.get("description"))
        self.assertRegex(data.get("version", ""), SEMVER_RE)

        prompts = data.get("suggestedPrompts", [])
        self.assertIsInstance(prompts, list)
        self.assertLessEqual(len(prompts), 3)
        for p in prompts:
            self.assertIsInstance(p, str)
            self.assertTrue(p.strip())

        logo_rel = data.get("logo")
        self.assertTrue(logo_rel, "logo must be specified for Marketplace readiness")
        logo_path = REPO_ROOT / logo_rel
        self.assertTrue(logo_path.is_file(), f"Logo file not found: {logo_path}")
        if logo_path.suffix == ".svg":
            svg_text = logo_path.read_text(encoding="utf-8")
            self.assertIn('width="128"', svg_text)
            self.assertIn('height="128"', svg_text)

        author = data.get("author")
        self.assertIsInstance(author, dict)
        self.assertTrue(author.get("name"))
        self.assertTrue(str(author.get("url", "")).startswith("https://"))
        self.assertTrue(str(data.get("repository", "")).startswith("https://"))
        self.assertTrue(str(data.get("homepage", "")).startswith("https://"))
        self.assertEqual(data.get("license"), "MIT")


class TestSkillsStructure(unittest.TestCase):
    def test_all_skills_valid(self) -> None:
        self.assertTrue(SKILLS_DIR.is_dir())
        skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
        self.assertEqual(
            [p.name for p in skill_dirs],
            [
                "confluence-docs-sync",
                "generate-tests",
                "github-review",
                "manuscript-checker",
                "pr",
                "quality-gate",
                "sync-wiki",
            ],
        )

        for skill_dir in skill_dirs:
            with self.subTest(skill=skill_dir.name):
                skill_md = skill_dir / "SKILL.md"
                self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {skill_dir}")
                content = skill_md.read_text(encoding="utf-8")
                fm, body = parse_simple_yaml_frontmatter(content)

                self.assertIn("name", fm)
                self.assertEqual(fm["name"], skill_dir.name)
                self.assertRegex(fm["name"], KEBAB_CASE_RE)
                self.assertLessEqual(len(fm["name"]), 64)

                self.assertIn("description", fm)
                self.assertGreater(len(fm["description"]), 20)
                self.assertLessEqual(len(fm["description"]), 1024)
                self.assertTrue(body.strip())

                # Verify relative markdown links (outside code blocks/spans) resolve inside the skill directory
                body_no_code = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
                body_no_code = re.sub(r"`[^`]+`", "", body_no_code)
                for target in LINK_RE.findall(body_no_code):
                    if target.startswith(("http://", "https://", "mailto:", "#")):
                        continue
                    clean_target = target.split("#", 1)[0]
                    if not clean_target:
                        continue
                    resolved = (skill_dir / clean_target).resolve()
                    self.assertTrue(
                        resolved.exists(),
                        f"Broken relative link {target!r} in {skill_md}",
                    )

    def test_placeholder_registry_marked_as_template(self) -> None:
        reg_path = SKILLS_DIR / "confluence-docs-sync" / "resources" / "page-registry.json"
        self.assertTrue(reg_path.is_file())
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        self.assertTrue(data.get("_template"), "Template page-registry.json must set _template: true")
        self.assertEqual(data.get("cloudId"), "PROJECT_CLOUD_ID")

    def test_python_scripts_syntax_executable_and_help(self) -> None:
        py_files = sorted(REPO_ROOT.rglob("*.py"))
        self.assertGreater(len(py_files), 0)
        for py_file in py_files:
            with self.subTest(file=str(py_file.relative_to(REPO_ROOT))):
                ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

        script_files = sorted((SKILLS_DIR / "manuscript-checker" / "scripts").glob("*.py"))
        self.assertEqual(len(script_files), 2)
        for script in script_files:
            with self.subTest(script=script.name):
                mode = os.stat(script).st_mode
                self.assertTrue(mode & 0o111, f"{script} should be executable (0755)")
                proc = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("usage:", proc.stdout.lower())


if __name__ == "__main__":
    unittest.main()
