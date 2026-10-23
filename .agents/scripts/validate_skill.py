#!/usr/bin/env python3
"""Validate the structural contract of one explicit skill directory."""

import argparse
import re
import sys
from pathlib import Path


ALLOWED_ROOT_KEYS = {"name", "description", "license", "allowed-tools", "metadata"}
FENCE = re.compile(r"^[ \t]*(?:(?:[-+*]|\d+[.)])[ \t]+)?(`{3,}|~{3,})(.*)$")
TODO = re.compile(r"[ ]{0,3}\[TODO:[^\n]*\][ \t]*$")


class ValidationError(Exception):
    """An expected skill validation failure."""


def load_frontmatter(source, yaml):
    match = re.match(r"\A---\n(.*?)\n---(?:\n|\Z)", source, re.DOTALL)
    if not match:
        raise ValidationError("Invalid frontmatter delimiters.")

    class RootKeyLoader(yaml.SafeLoader):
        root_mapping_seen = False

        def construct_mapping(self, node, deep=False):
            if not self.root_mapping_seen:
                self.root_mapping_seen = True
                keys = set()
                for key_node, _ in node.value:
                    key = self.construct_object(key_node, deep=False)
                    if not isinstance(key, str):
                        raise ValidationError("Frontmatter root keys must be strings.")
                    if key in keys:
                        raise ValidationError(f"Duplicate root key: {key}.")
                    keys.add(key)
            return super().construct_mapping(node, deep=deep)

    try:
        data = yaml.load(match.group(1), Loader=RootKeyLoader)
    except ValidationError:
        raise
    except yaml.YAMLError:
        # Avoid echoing untrusted YAML parser content in diagnostics.
        raise ValidationError("Invalid or unsafe YAML frontmatter.") from None
    except ValueError:
        raise ValidationError("Invalid or unsafe YAML frontmatter.") from None
    if not isinstance(data, dict):
        raise ValidationError("Frontmatter root must be a YAML mapping.")
    return data, source[match.end() :]


def validate_fields(data):
    unknown = set(data) - ALLOWED_ROOT_KEYS
    if unknown:
        raise ValidationError("Unknown frontmatter root key.")
    for field in ("name", "description"):
        if field not in data:
            raise ValidationError(f"Missing required {field}.")
        if not isinstance(data[field], str):
            raise ValidationError(f"{field.capitalize()} must be a string.")
        if not data[field].strip():
            raise ValidationError(f"{field.capitalize()} must not be blank.")

    name = data["name"].strip()
    if len(name) > 64:
        raise ValidationError("Name exceeds 64 characters.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValidationError("Name must use lowercase letters, digits, and single hyphens.")

    description = data["description"].strip()
    if len(description) > 1024:
        raise ValidationError("Description exceeds 1024 characters.")
    if "<" in description or ">" in description:
        raise ValidationError("Description cannot contain angle brackets.")
    if description.startswith("[TODO:"):
        raise ValidationError("Description contains an unfinished TODO scaffold.")


def validate_body(body):
    fence_marker = None
    fence_length = 0
    for line in body.splitlines():
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            if fence_marker is None:
                fence_marker, fence_length = marker[0], len(marker)
            elif marker[0] == fence_marker and len(marker) >= fence_length and not fence.group(2).strip():
                fence_marker, fence_length = None, 0
        elif fence_marker is None and TODO.fullmatch(line):
            raise ValidationError("Skill instructions contain an unfinished TODO scaffold.")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_directory", type=Path, help="directory containing SKILL.md")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        import yaml
    except ImportError:
        requirements = Path(__file__).with_name("requirements-skill-validation.txt")
        print(
            f'Setup error: PyYAML is required. Run "{sys.executable}" -m pip install -r "{requirements}".',
            file=sys.stderr,
        )
        return 2

    target = args.skill_directory
    if not target.is_dir():
        print("Invalid target: skill directory was not found.", file=sys.stderr)
        return 1
    skill_file = target / "SKILL.md"
    try:
        source = skill_file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print("Could not read SKILL.md as UTF-8.", file=sys.stderr)
        return 1
    except OSError:
        print("Could not read SKILL.md.", file=sys.stderr)
        return 1

    try:
        data, body = load_frontmatter(source, yaml)
        validate_fields(data)
        validate_body(body)
    except ValidationError as error:
        print(f"Invalid SKILL.md: {error}", file=sys.stderr)
        return 1
    print("SKILL.md is valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
