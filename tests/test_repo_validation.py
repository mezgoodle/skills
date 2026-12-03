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
from typing import Any

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - fallback when PyYAML is not installed locally
    yaml = None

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

ALLOWED_SKILL_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
    "disable-model-invocation",
}


def _strip_quotes(val: str) -> str:
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    return val


def _parse_yaml_fallback(fm_lines: list[str]) -> dict[str, Any]:
    """Indentation-aware YAML subset parser for SKILL.md frontmatter when PyYAML is absent."""
    data: dict[str, Any] = {}
    i = 0
    while i < len(fm_lines):
        raw = fm_lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        if raw[0].isspace():
            raise ValueError(f"Unexpected indentation at top-level YAML line: {raw!r}")
        if ":" not in raw:
            raise ValueError(f"Invalid YAML line in frontmatter: {raw!r}")
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()

        if val in (">", ">-", "|", "|-"):
            block_mode = val
            folded: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if not nxt.strip():
                    folded.append("")
                    i += 1
                    continue
                if nxt[0].isspace():
                    folded.append(nxt.strip())
                    i += 1
                else:
                    break
            joiner = " " if block_mode.startswith(">") else "\n"
            data[key] = joiner.join(line for line in folded if line).strip()
            continue

        if val == "":
            # Nested mapping (e.g. metadata:)
            nested: dict[str, Any] = {}
            i += 1
            base_indent: int | None = None
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if not nxt.strip() or nxt.lstrip().startswith("#"):
                    i += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                if base_indent is None:
                    base_indent = indent
                if indent > base_indent:
                    # Deeper nesting detected (e.g. nested dict under metadata)
                    nested["__nested__"] = {"raw": nxt.strip()}
                    i += 1
                    continue
                sub = nxt.strip()
                if ":" not in sub:
                    raise ValueError(f"Invalid nested YAML line: {nxt!r}")
                sk, sv = sub.split(":", 1)
                sk = sk.strip()
                sv = sv.strip()
                if sv == "":
                    nested[sk] = {}
                else:
                    nested[sk] = _strip_quotes(sv)
                i += 1
            data[key] = nested
            continue

        data[key] = _strip_quotes(val)
        i += 1

    return data


def parse_yaml_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter block at the top of SKILL.md."""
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

    fm_text = "\n".join(lines[1:end_idx])
    if yaml is not None:
        parsed = yaml.safe_load(fm_text)
        if not isinstance(parsed, dict):
            raise ValueError("Frontmatter must be a YAML mapping")
        data = parsed
    else:
        data = _parse_yaml_fallback(lines[1:end_idx])

    body = "\n".join(lines[end_idx + 1 :])
    return data, body


def validate_skill_frontmatter(fm: dict[str, Any], expected_name: str) -> None:
    """Validate Agent Skills frontmatter constraints against a parsed mapping."""
    unexpected = set(fm.keys()) - ALLOWED_SKILL_FRONTMATTER_KEYS
    if unexpected:
        raise ValueError(f"Unexpected frontmatter keys: {sorted(unexpected)}")

    name = fm.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("Frontmatter 'name' must be a non-empty string")
    if name != expected_name:
        raise ValueError(f"Frontmatter 'name' {name!r} does not match directory {expected_name!r}")
    if not KEBAB_CASE_RE.match(name) or len(name) > 64:
        raise ValueError(f"Invalid 'name': {name!r}")

    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        raise ValueError("Frontmatter 'description' must be a non-empty string")
    if not (1 <= len(desc) <= 1024):
        raise ValueError(f"Frontmatter 'description' length out of bounds (1..1024): {len(desc)}")

    if "compatibility" in fm:
        compat = fm["compatibility"]
        if not isinstance(compat, str) or not (1 <= len(compat) <= 500):
            raise ValueError("Frontmatter 'compatibility' must be a string of 1..500 chars")

    if "license" in fm:
        if not isinstance(fm["license"], str) or not fm["license"].strip():
            raise ValueError("Frontmatter 'license' must be a non-empty string")

    if "allowed-tools" in fm:
        if not isinstance(fm["allowed-tools"], str):
            raise ValueError("Frontmatter 'allowed-tools' must be a string")

    if "disable-model-invocation" in fm:
        val = fm["disable-model-invocation"]
        if not isinstance(val, bool) and val not in ("true", "false"):
            raise ValueError("Frontmatter 'disable-model-invocation' must be a boolean")

    if "metadata" in fm:
        meta = fm["metadata"]
        if not isinstance(meta, dict):
            raise ValueError("Frontmatter 'metadata' must be a mapping of string keys to string values")
        for k, v in meta.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError(
                    f"Frontmatter 'metadata' entry {k!r}: {v!r} must have string key and string value"
                )


class TestPluginManifest(unittest.TestCase):
    def test_plugin_json_manifest_structure(self) -> None:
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

    def test_all_json_files_valid(self) -> None:
        json_files = sorted(REPO_ROOT.rglob("*.json"))
        self.assertGreater(len(json_files), 0)
        for json_file in json_files:
            with self.subTest(file=str(json_file.relative_to(REPO_ROOT))):
                json.loads(json_file.read_text(encoding="utf-8"))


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
                fm, body = parse_yaml_frontmatter(content)
                validate_skill_frontmatter(fm, expected_name=skill_dir.name)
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

    def test_nested_metadata_rejected(self) -> None:
        bad_md = (
            "---\n"
            "name: pr\n"
            'description: "Valid length description for a skill."\n'
            "metadata:\n"
            "  credits:\n"
            "    skill: show-me\n"
            "---\n"
            "Body\n"
        )
        fm, _ = parse_yaml_frontmatter(bad_md)
        with self.assertRaises(ValueError):
            validate_skill_frontmatter(fm, expected_name="pr")

    def test_readme_consistency_links_and_skill_count(self) -> None:
        readme_path = REPO_ROOT / "README.md"
        readme = readme_path.read_text(encoding="utf-8")
        skill_names = sorted(p.name for p in SKILLS_DIR.iterdir() if p.is_dir())

        # Check all relative links in README.md resolve
        readme_no_code = re.sub(r"```.*?```", "", readme, flags=re.DOTALL)
        readme_no_code = re.sub(r"`[^`]+`", "", readme_no_code)
        for target in LINK_RE.findall(readme_no_code):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean_target = target.split("#", 1)[0]
            if not clean_target:
                continue
            resolved = (REPO_ROOT / clean_target).resolve()
            self.assertTrue(resolved.exists(), f"Broken relative link {target!r} in README.md")

        # Check Available Skills table lists each skill exactly once
        table_skills = re.findall(r"^\|\s*\*\*`([a-z0-9-]+)`\*\*\s*\|", readme, flags=re.MULTILINE)
        self.assertEqual(sorted(table_skills), skill_names)
        self.assertEqual(len(table_skills), len(set(table_skills)))

        # Check Usage & Invocation Examples lists slash commands for all skills
        slash_skills = re.findall(r"^\s*-\s*`/([a-z0-9-]+)`\s*—", readme, flags=re.MULTILINE)
        self.assertEqual(sorted(slash_skills), skill_names)

        # Check key root files mentioned in README exist
        for expected_file in (
            "README.md",
            "LICENSE",
            "THIRD_PARTY_NOTICES.md",
            "CHANGELOG.md",
            "plugin.json",
            "assets/logo.svg",
            ".github/workflows/ci.yml",
            "tests/test_repo_validation.py",
        ):
            self.assertTrue((REPO_ROOT / expected_file).is_file(), f"Missing {expected_file}")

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
