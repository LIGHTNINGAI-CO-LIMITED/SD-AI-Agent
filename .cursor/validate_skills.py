#!/usr/bin/env python3
"""Validate the Codex skill packages in this repository.

For a documentation/skills repo the "application" is a set of Codex skills that
must load cleanly. This script exercises that end to end by checking, for every
skill under ``codex-skills/``:

* ``SKILL.md`` exists and starts with YAML front matter that defines ``name``
  and ``description``.
* every ``agents/*.yaml`` config parses as YAML.
* every ``references/<file>`` path referenced from ``SKILL.md`` exists on disk.
* (optional) ``agents/*.yaml`` passes a relaxed ``yamllint`` style check when
  yamllint is installed.

Exit code is 0 when all skills are valid, 1 otherwise.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - PyYAML ships with the base image
    print("ERROR: PyYAML is not available; cannot validate skill configs.", file=sys.stderr)
    sys.exit(1)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = REPO_ROOT / "codex-skills"
FRONT_MATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
REFERENCE_RE = re.compile(r"references/[A-Za-z0-9._/-]+\.md")


def _yamllint_available() -> bool:
    try:
        import yamllint  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


def parse_front_matter(skill_md: Path) -> dict:
    text = skill_md.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(text)
    if not match:
        raise ValueError("missing YAML front matter delimited by '---'")
    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise ValueError("front matter is not a mapping")
    for key in ("name", "description"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"front matter missing non-empty '{key}'")
    return data


def validate_skill(skill_dir: Path, use_yamllint: bool) -> list[str]:
    errors: list[str] = []
    rel = skill_dir.relative_to(REPO_ROOT)

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        errors.append(f"{rel}: SKILL.md not found")
        return errors

    try:
        meta = parse_front_matter(skill_md)
        print(f"  [ok] {rel}/SKILL.md  (name: {meta['name']})")
    except (ValueError, yaml.YAMLError) as exc:
        errors.append(f"{rel}/SKILL.md: {exc}")

    for yaml_file in sorted((skill_dir / "agents").glob("*.yaml")):
        yrel = yaml_file.relative_to(REPO_ROOT)
        try:
            yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{yrel}: invalid YAML: {exc}")
            continue
        if use_yamllint:
            proc = subprocess.run(
                [sys.executable, "-m", "yamllint", "-d", "relaxed", str(yaml_file)],
                capture_output=True,
                text=True,
            )
            status = "ok" if proc.returncode == 0 else "lint issues"
            print(f"  [{status}] {yrel}")
            if proc.returncode != 0:
                errors.append(f"{yrel}: yamllint\n{proc.stdout.strip()}")
        else:
            print(f"  [ok] {yrel}")

    if skill_md.is_file():
        body = skill_md.read_text(encoding="utf-8")
        for ref in sorted(set(REFERENCE_RE.findall(body))):
            ref_path = skill_dir / ref
            if ref_path.is_file():
                print(f"  [ok] {rel}/{ref}")
            else:
                errors.append(f"{rel}/SKILL.md references missing file '{ref}'")

    return errors


def main() -> int:
    if not SKILLS_ROOT.is_dir():
        print(f"ERROR: no codex-skills directory at {SKILLS_ROOT}", file=sys.stderr)
        return 1

    skill_dirs = sorted(d for d in SKILLS_ROOT.iterdir() if (d / "SKILL.md").is_file())
    if not skill_dirs:
        print(f"ERROR: no skills with a SKILL.md found under {SKILLS_ROOT}", file=sys.stderr)
        return 1

    use_yamllint = _yamllint_available()
    if not use_yamllint:
        print("NOTE: yamllint not installed; skipping YAML style checks.")

    all_errors: list[str] = []
    for skill_dir in skill_dirs:
        print(f"Validating skill: {skill_dir.name}")
        all_errors.extend(validate_skill(skill_dir, use_yamllint))

    print()
    if all_errors:
        print(f"FAILED: {len(all_errors)} problem(s) found:")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print(f"SUCCESS: validated {len(skill_dirs)} skill(s); all skills are well-formed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
