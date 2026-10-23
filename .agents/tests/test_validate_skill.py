"""Spec-first behavioral baseline for the portable skill validator bundle."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / ".agents" / "scripts" / "validate_skill.py"
REQUIREMENTS = REPO_ROOT / ".agents" / "scripts" / "requirements-skill-validation.txt"
SKILL_ENTRYPOINT = REPO_ROOT / ".agents" / "skills" / "self" / "skill-validation" / "SKILL.md"


class ValidateSkillBehaviorTests(unittest.TestCase):
    """Four approved PRE groups; each group uses subprocess-visible behavior."""

    def setUp(self) -> None:
        # Keep the absent implementation a test failure with a clear contract diagnosis.
        self.assertTrue(
            SCRIPT.is_file(),
            f"planned_missing_contract: approved validator is missing at {SCRIPT}",
        )
        self.temp_dir = tempfile.TemporaryDirectory(prefix="skill validation é ")
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def _run_cli(
        self,
        target: Path | None = None,
        *extra_args: str,
        interpreter: str | Path = sys.executable,
        interpreter_args: tuple[str, ...] = (),
        cwd: Path | None = None,
        script: Path = SCRIPT,
    ) -> subprocess.CompletedProcess[str]:
        command = [str(interpreter), *interpreter_args, str(script)]
        if target is not None:
            command.append(str(target))
        command.extend(extra_args)
        return subprocess.run(
            command,
            cwd=str(cwd or self.root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def _write_skill(
        self,
        relative_name: str,
        frontmatter: str,
        body: str = "",
        newline: str = "\n",
    ) -> tuple[Path, bytes]:
        target = self.root / relative_name
        target.mkdir(parents=True, exist_ok=True)
        source = f"---\n{frontmatter}\n---\n{body}"
        if not source.endswith("\n"):
            source += "\n"
        payload = source.replace("\n", newline).encode("utf-8")
        skill = target / "SKILL.md"
        skill.write_bytes(payload)
        return target, payload

    def _write_raw(self, relative_name: str, payload: bytes) -> tuple[Path, Path]:
        target = self.root / relative_name
        target.mkdir(parents=True, exist_ok=True)
        skill = target / "SKILL.md"
        skill.write_bytes(payload)
        return target, skill

    def _assert_clean_failure(
        self,
        target: Path,
        expected_pattern: str,
        expected_exit: int = 1,
        *,
        before: bytes | None = None,
    ) -> str:
        result = self._run_cli(target)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected_exit, output)
        self.assertNotIn("Traceback", output)
        self.assertRegex(output.lower(), expected_pattern)
        if before is not None:
            self.assertEqual(before, (target / "SKILL.md").read_bytes())
        return output

    def test_valid_yaml_and_boundary_values(self) -> None:
        """VP-001: UTF-8/newline, YAML, scaffold, and approved limits are accepted."""
        maximum_name = "a" + ("b" * 62) + "c"
        maximum_description = "x" * 1024
        cases = (
            (
                "unicode-lf",
                "name: skill-validation\n"
                "description: Validate kỹ năng dùng chung\n"
                "license: 7\n"
                "allowed-tools:\n"
                "  - read\n"
                "  - write\n"
                "metadata:\n"
                "  nested:\n"
                "    locale: việt\n"
                "    updated: 2026-10-23\n",
                "# Example\n\nTODO: ordinary prose is allowed.\n\n"
                "```markdown\n[TODO: replace this example]\n```\n",
                "\n",
            ),
            (
                "folded-crlf-limits",
                f"name: {maximum_name}\n"
                "description: >-\n"
                f"  {'x' * 512}\n"
                f"  {'y' * 511}\n"
                "license: 7\n"
                "allowed-tools:\n"
                "  nested:\n"
                "    enabled: true\n"
                "metadata:\n"
                "  nested:\n"
                "    values:\n"
                "      - one\n"
                "      - two\n",
                "Body with a fenced [TODO: example] marker.\n\n"
                "```text\n[TODO: generated example]\n```\n",
                "\r\n",
            ),
        )
        for name, frontmatter, body, newline in cases:
            with self.subTest(case=name):
                target, before = self._write_skill(name, frontmatter, body, newline)
                result = self._run_cli(target)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, output)
                self.assertNotIn("Traceback", output)
                self.assertRegex(output.lower(), r"valid|pass|ok")
                self.assertEqual(before, (target / "SKILL.md").read_bytes())

    def test_invalid_content_and_scaffold_fail_cleanly(self) -> None:
        """VP-002: malformed, unsafe, duplicate, typed, and scaffold input returns 1."""
        valid_fields = "name: valid-name\ndescription: valid description\n"
        cases = (
            ("missing-opening", b"name: valid-name\ndescription: valid description\n---\n", r"frontmatter|delimiter"),
            ("missing-closing", b"---\n" + valid_fields.encode(), r"frontmatter|delimiter"),
            ("malformed-yaml", b"---\nname: [unterminated\ndescription: x\n---\n", r"yaml|parse|syntax"),
            (
                "unsafe-yaml",
                b"---\nname: valid-name\ndescription: x\nvalue: !!python/object/apply:os.system ['echo UNSAFE_EXECUTED']\n---\n",
                r"yaml|unsafe|constructor",
            ),
            (
                "invalid-nested-date",
                b"---\nname: valid-name\ndescription: x\nmetadata:\n  updated: 2026-99-99\n---\n",
                r"yaml|invalid|frontmatter",
            ),
            ("nonmapping-root", b"---\n- one\n- two\n---\n", r"mapping|root|yaml"),
            ("duplicate-root-key", b"---\nname: first\nname: second\ndescription: x\n---\n", r"duplicate|key"),
            ("unknown-root-key", b"---\n" + valid_fields.encode() + b"extra: x\n---\n", r"root|key|unknown"),
            ("nonstring-root-key", b"---\n1: value\n" + valid_fields.encode() + b"---\n", r"root|key|string"),
            ("unhashable-root-key", b"---\n? [a, b]\n: value\n" + valid_fields.encode() + b"---\n", r"yaml|key|mapping"),
            ("missing-name", b"---\ndescription: x\n---\n", r"name|required"),
            ("blank-name", b"---\nname: '   '\ndescription: x\n---\n", r"name|blank|empty"),
            ("typed-name", b"---\nname: 42\ndescription: x\n---\n", r"name|string"),
            ("missing-description", b"---\nname: valid-name\n---\n", r"description|required"),
            ("blank-description", b"---\nname: valid-name\ndescription: '   '\n---\n", r"description|blank|empty"),
            ("typed-description", b"---\nname: valid-name\ndescription: 42\n---\n", r"description|string"),
            ("invalid-name-shape", b"---\nname: Bad_name\ndescription: x\n---\n", r"name|lower|hyphen"),
            ("invalid-name-hyphens", b"---\nname: -bad--name-\ndescription: x\n---\n", r"name|hyphen"),
            ("name-too-long", f"---\nname: {'a' * 65}\ndescription: x\n---\n".encode(), r"name|length|64"),
            ("description-too-long", f"---\nname: valid-name\ndescription: {'x' * 1025}\n---\n".encode(), r"description|length|1024"),
            ("description-angle-bracket", b"---\nname: valid-name\ndescription: use <tag>\n---\n", r"description|angle|<"),
            ("description-scaffold", b"---\nname: valid-name\ndescription: '[TODO: fill this]'\n---\n", r"description|todo|scaffold"),
            ("body-scaffold", b"---\n" + valid_fields.encode() + b"---\n[TODO: fill this]\n", r"todo|scaffold"),
        )
        for name, payload, expected_pattern in cases:
            with self.subTest(case=name):
                target, skill = self._write_raw(name, payload)
                before = skill.read_bytes()
                output = self._assert_clean_failure(target, expected_pattern, before=before)
                if name == "unsafe-yaml":
                    self.assertNotIn("UNSAFE_EXECUTED", output)

    def test_cli_setup_and_target_read_failures(self) -> None:
        """VP-003: usage/setup errors are 2; target/read/decode errors are 1."""
        target, _ = self._write_skill("cli-valid", "name: valid-name\ndescription: valid\n")
        cases = (
            ("missing-argument", None, (), 2, r"usage|target|argument"),
            ("extra-argument", target, ("unexpected",), 2, r"usage|argument|unrecognized"),
        )
        for name, case_target, extra, expected_exit, expected_pattern in cases:
            with self.subTest(case=name):
                result = self._run_cli(case_target, *extra)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, expected_exit, output)
                self.assertNotIn("Traceback", output)
                self.assertRegex(output.lower(), expected_pattern)

        missing_dir = self.root / "missing-target"
        self._assert_clean_failure(missing_dir, r"target|directory|not found")

        empty_dir = self.root / "missing-skill-file"
        empty_dir.mkdir()
        self._assert_clean_failure(empty_dir, r"skill\.md|target|missing")

        unreadable_dir = self.root / "unreadable-target"
        unreadable_dir.mkdir()
        (unreadable_dir / "SKILL.md").mkdir()
        self._assert_clean_failure(unreadable_dir, r"read|skill\.md|directory|target")

        invalid_dir, invalid_file = self._write_raw(
            "invalid-utf8",
            b"---\nname: valid-name\ndescription: x\n---\n\xff\xfe",
        )
        self._assert_clean_failure(invalid_dir, r"utf|decode|encoding|read", before=invalid_file.read_bytes())

        target_before = (target / "SKILL.md").read_bytes()
        result = self._run_cli(
            target,
            interpreter=sys.executable,
            interpreter_args=("-S",),
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertNotIn("Traceback", output)
        self.assertRegex(output.lower(), r"yaml|pyyaml|depend|requirements|setup")
        self.assertEqual(target_before, (target / "SKILL.md").read_bytes())

    def test_copied_bundle_runs_from_foreign_cwd(self) -> None:
        """VP-004: exactly three copied files work from a foreign cwd and target root."""
        runtime_sources = (SCRIPT, REQUIREMENTS, SKILL_ENTRYPOINT)
        for source in runtime_sources:
            self.assertTrue(source.is_file(), f"planned_missing_contract: runtime file is missing: {source}")

        bundle = self.root / "foreign repo é with spaces"
        copied_script = bundle / ".agents" / "scripts" / SCRIPT.name
        copied_requirements = bundle / ".agents" / "scripts" / REQUIREMENTS.name
        copied_entrypoint = bundle / ".agents" / "skills" / "self" / "skill-validation" / SKILL_ENTRYPOINT.name
        copied_script.parent.mkdir(parents=True, exist_ok=True)
        copied_entrypoint.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SCRIPT, copied_script)
        shutil.copy2(REQUIREMENTS, copied_requirements)
        shutil.copy2(SKILL_ENTRYPOINT, copied_entrypoint)

        copied_files = {
            path.relative_to(bundle).as_posix()
            for path in bundle.rglob("*")
            if path.is_file()
        }
        self.assertEqual(
            copied_files,
            {
                ".agents/scripts/validate_skill.py",
                ".agents/scripts/requirements-skill-validation.txt",
                ".agents/skills/self/skill-validation/SKILL.md",
            },
        )
        entrypoint_text = copied_entrypoint.read_text(encoding="utf-8")
        self.assertIn("../../../scripts/", entrypoint_text)
        self.assertTrue((copied_entrypoint.parent / "../../../scripts/validate_skill.py").resolve().is_file())
        self.assertTrue((copied_entrypoint.parent / "../../../scripts/requirements-skill-validation.txt").resolve().is_file())

        valid_target, valid_before = self._write_skill(
            "external-valid",
            "name: external-skill\ndescription: copied bundle works\n",
        )
        invalid_target, invalid_file = self._write_raw(
            "external-invalid",
            b"---\nname: [broken\ndescription: x\n---\n",
        )
        foreign_cwd = self.root / "unrelated cwd é"
        foreign_cwd.mkdir()

        valid_result = self._run_cli(valid_target, cwd=foreign_cwd, script=copied_script)
        valid_output = valid_result.stdout + valid_result.stderr
        self.assertEqual(valid_result.returncode, 0, valid_output)
        self.assertNotIn("Traceback", valid_output)
        self.assertEqual(valid_before, (valid_target / "SKILL.md").read_bytes())

        invalid_before = invalid_file.read_bytes()
        invalid_result = self._run_cli(invalid_target, cwd=foreign_cwd, script=copied_script)
        invalid_output = invalid_result.stdout + invalid_result.stderr
        self.assertEqual(invalid_result.returncode, 1, invalid_output)
        self.assertNotIn("Traceback", invalid_output)
        self.assertRegex(invalid_output.lower(), r"yaml|parse|syntax")
        self.assertEqual(invalid_before, invalid_file.read_bytes())


if __name__ == "__main__":
    unittest.main()
