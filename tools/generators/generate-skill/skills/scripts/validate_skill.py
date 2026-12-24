#!/usr/bin/env python3
# /// script
# dependencies = [
#   "pyyaml>=6.0",
# ]
# requires-python = ">=3.10"
# ///

"""
validate_skill.py
Universal validator utility for Agent Skills (agentskills.io open standard
and Google Antigravity runtime limits).
Emits structured JSON report to stdout and diagnostic progress to stderr.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import sys
from typing import Any

import yaml

NAME_REGEX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ISO_DATE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEMVER_REGEX = re.compile(r"^(?:v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?|stable)$")
FRONTMATTER_REGEX = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n([\s\S]*))?$")
GOTCHAS_HEADING_REGEX = re.compile(r"^##\s+(?:\d+\.\s*)?Gotchas\b", re.MULTILINE | re.IGNORECASE)
FENCED_CODE_REGEX = re.compile(r"`{3,}[\s\S]*?`{3,}")
INLINE_CODE_REGEX = re.compile(r"`[^`\n]+`")
MD_LINK_REGEX = re.compile(r"\[[^\]]*\]\((?!https?:\/\/)([^)]+)\)")

TOOLKIT_ROOT_NAMES = {"frameworks", "infra", "shared", "domains", "tools"}
MAX_RECOMMENDED_LINES = 500
PER_READ_MAX_LINES = 800
PER_READ_MAX_BYTES = 46080
PRELOADED_BODY_MAX_BYTES = 24000
MAX_DESCRIPTION_CHARS = 1024
MAX_COMPATIBILITY_CHARS = 500
PEP723_SCAN_BYTES = 4096
ALLOWED_ROOT_FILES = {"SKILL.md", "LICENSE", "README.md"}


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for validate_skill.py."""
    parser = argparse.ArgumentParser(
        description="Validate an Agent Skill directory against the Agent Skills and Antigravity specifications.",
        epilog="Examples:\n  uv run scripts/validate_skill.py path/to/my-skill\n  uv run scripts/validate_skill.py --strict path/to/my-skill",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("skill_dir", help="Path to the skill directory containing SKILL.md")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Retained for CLI parity; stdout is always machine-readable JSON.",
    )
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 1).")
    return parser.parse_args()


def _parse_frontmatter(content: str, issues: list[str]) -> tuple[dict[str, Any], str]:
    """Extract and parse YAML frontmatter and markdown body."""
    if not content.startswith("---"):
        issues.append("SKILL.md must start with YAML frontmatter bounded by '---'.")
        return {}, content

    match = FRONTMATTER_REGEX.match(content)
    if not match:
        issues.append("SKILL.md frontmatter is unclosed (missing closing '---').")
        return {}, content

    raw_yaml = match.group(1)
    body = match.group(2) or ""
    try:
        parsed = yaml.safe_load(raw_yaml)
    except (yaml.YAMLError, ValueError) as exc:
        issues.append(f"Invalid YAML frontmatter: {exc}")
        return {}, body

    if not isinstance(parsed, dict):
        issues.append("YAML frontmatter must be a key-value mapping.")
        return {}, body
    return parsed, body


def _validate_size_limits(
    content: str,
    body: str,
    stats: dict[str, Any],
    warnings: list[str],
) -> None:
    """Check toolkit and official Antigravity SKILL.md size limits."""
    line_count = len(content.splitlines())
    file_byte_count = len(content.encode("utf-8"))
    body_byte_count = len(body.encode("utf-8"))
    stats["line_count"] = line_count
    stats["char_count"] = len(content)
    stats["file_byte_count"] = file_byte_count
    stats["body_byte_count"] = body_byte_count

    if line_count > MAX_RECOMMENDED_LINES:
        warnings.append(
            f"SKILL.md exceeds recommended {MAX_RECOMMENDED_LINES}-line limit ({line_count} lines). Move details to references/."
        )
    if line_count > PER_READ_MAX_LINES or file_byte_count > PER_READ_MAX_BYTES:
        warnings.append(
            f"SKILL.md exceeds Antigravity per-read ceiling ({PER_READ_MAX_LINES} lines / {PER_READ_MAX_BYTES} bytes)."
        )
    if body_byte_count > PRELOADED_BODY_MAX_BYTES:
        warnings.append(
            f"SKILL.md body exceeds Antigravity preloaded {PRELOADED_BODY_MAX_BYTES}-byte limit ({body_byte_count} bytes; truncated from bottom)."
        )


def _validate_frontmatter_fields(
    fm: dict[str, Any],
    dir_name: str,
    skill_path: str,
    issues: list[str],
    warnings: list[str],
    stats: dict[str, Any],
) -> str:
    """Validate name, description, optional platform fields, and toolkit metadata."""
    name_str = _validate_name(fm.get("name"), dir_name, issues)
    desc_str = _validate_description(fm.get("description"), issues, warnings)
    if name_str and desc_str:
        budget_bytes = len(f"{name_str}\n{skill_path}\n{desc_str}".encode("utf-8"))
        stats["description_token_estimate"] = math.ceil(budget_bytes / 4)

    if "disable-slash-command" in fm and not isinstance(fm["disable-slash-command"], bool):
        issues.append("Field 'disable-slash-command' must be a boolean (true or false).")
    if "disable-model-invocation" in fm and not isinstance(fm["disable-model-invocation"], bool):
        issues.append("Field 'disable-model-invocation' must be a boolean (true or false).")

    compat = fm.get("compatibility")
    if compat is not None:
        if not isinstance(compat, str) or not (1 <= len(compat.strip()) <= MAX_COMPATIBILITY_CHARS):
            issues.append(f"Field 'compatibility' must be a string between 1 and {MAX_COMPATIBILITY_CHARS} characters.")

    _validate_metadata(fm.get("metadata"), issues, warnings)
    return name_str


def _validate_name(raw_name: Any, dir_name: str, issues: list[str]) -> str:
    """Validate required toolkit skill name field and directory parity."""
    if not raw_name:
        issues.append("Missing required frontmatter field: 'name'.")
        return ""
    name_str = str(raw_name)
    if len(name_str) > 64:
        issues.append(f"Field 'name' exceeds 64 characters ({len(name_str)} chars).")
    if not NAME_REGEX.match(name_str):
        issues.append(f"Field 'name' ('{name_str}') must be lowercase alphanumeric with single hyphens.")
    if name_str != dir_name:
        issues.append(f"Field 'name' ('{name_str}') must match parent directory name ('{dir_name}').")
    return name_str


def _validate_description(raw_desc: Any, issues: list[str], warnings: list[str]) -> str:
    """Validate required description field."""
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        issues.append("Missing required frontmatter field: 'description'.")
        return ""
    desc_str = raw_desc.strip()
    if len(desc_str) > MAX_DESCRIPTION_CHARS:
        issues.append(f"Field 'description' exceeds {MAX_DESCRIPTION_CHARS} characters ({len(desc_str)} chars).")
    if len(desc_str) < 15:
        warnings.append("Field 'description' is very short. Ensure it includes what the skill does and when to use it.")
    return desc_str


def _validate_metadata(raw_meta: Any, issues: list[str], warnings: list[str]) -> None:
    """Validate toolkit-custom metadata grounding fields."""
    if raw_meta is None:
        metadata_obj: dict[str, Any] = {}
    elif not isinstance(raw_meta, dict):
        issues.append("Field 'metadata' must be a key-value mapping.")
        return
    else:
        metadata_obj = raw_meta

    if "dependencies" in metadata_obj and not isinstance(metadata_obj["dependencies"], str):
        issues.append("Field 'metadata.dependencies' must be a string (comma-separated list).")
    if "framework_version" not in metadata_obj:
        warnings.append("Missing recommended metadata field: 'metadata.framework_version'. Prevents context drift.")

    verified_date = metadata_obj.get("last_verified_date")
    if verified_date is None:
        warnings.append("Missing recommended metadata field: 'metadata.last_verified_date'. Helps alert on stale context.")
    elif isinstance(verified_date, datetime.date):
        return
    elif not isinstance(verified_date, str) or not _is_iso_date(verified_date):
        warnings.append(
            f"Field 'metadata.last_verified_date' ('{verified_date}') should use ISO format YYYY-MM-DD."
        )


def _is_iso_date(value: str) -> bool:
    """Check whether value is a valid YYYY-MM-DD calendar date."""
    if not ISO_DATE_REGEX.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _strip_code(text: str) -> str:
    """Remove fenced and inline code spans before scanning Markdown links."""
    without_fences = FENCED_CODE_REGEX.sub("", text)
    return INLINE_CODE_REGEX.sub("", without_fences)


def _check_links_in_file(md_path: str, base_dir: str, label: str, warnings: list[str]) -> None:
    """Warn on broken relative Markdown links inside a single file."""
    with open(md_path, "r", encoding="utf-8") as fh:
        cleaned = _strip_code(fh.read())
    for match in MD_LINK_REGEX.finditer(cleaned):
        rel_target = match.group(1).split("#", 1)[0].strip().strip("<>")
        if not rel_target or rel_target.startswith("mailto:") or rel_target.startswith("file://"):
            continue
        target_full_path = os.path.join(base_dir, rel_target)
        if not os.path.exists(target_full_path):
            warnings.append(f"Referenced file does not exist ({label}): '{rel_target}'")


def _check_toolkit_nesting(skill_path: str, warnings: list[str]) -> None:
    """Warn if a toolkit source skill uses forbidden skills/<name>/SKILL.md nesting."""
    parts = os.path.normpath(skill_path).split(os.sep)
    if ".agents" in parts or "examples" in parts or not any(root in parts for root in TOOLKIT_ROOT_NAMES):
        return
    if "skills" not in parts:
        return
    skills_idx = len(parts) - 1 - parts[::-1].index("skills")
    depth_after_skills = len(parts) - 1 - skills_idx
    if depth_after_skills == 0:
        return
    if depth_after_skills == 2 and SEMVER_REGEX.match(parts[-1]):
        return
    warnings.append(
        "Toolkit source skills should place SKILL.md directly inside 'skills/' (avoid nested 'skills/<name>/SKILL.md')."
    )


def _validate_evals_dir(skill_path: str, skill_name: str, issues: list[str], warnings: list[str], stats: dict[str, Any]) -> None:
    """Validate evals/evals.json structure, skill_name parity, and unique IDs."""
    evals_dir = os.path.join(skill_path, "evals")
    if not os.path.isdir(evals_dir):
        return
    evals_json = os.path.join(evals_dir, "evals.json")
    if not os.path.isfile(evals_json):
        warnings.append("Directory 'evals/' exists but is missing 'evals.json'.")
        return
    try:
        with open(evals_json, "r", encoding="utf-8") as ef:
            eval_data = json.load(ef)
    except (OSError, json.JSONDecodeError) as exc:
        issues.append(f"Failed to parse 'evals/evals.json': {exc}")
        return
    if not isinstance(eval_data, dict):
        issues.append("'evals/evals.json' must be a JSON object.")
        return
    eval_skill_name = eval_data.get("skill_name")
    if isinstance(eval_skill_name, str) and skill_name and eval_skill_name != skill_name:
        issues.append(
            f"'evals/evals.json' skill_name ('{eval_skill_name}') does not match SKILL.md name ('{skill_name}')."
        )
    cases = eval_data.get("evals")
    if not isinstance(cases, list):
        issues.append("'evals/evals.json' must contain an 'evals' list.")
        return
    stats["eval_test_cases"] = len(cases)
    seen_ids: set[str] = set()
    for idx, item in enumerate(cases):
        if not isinstance(item, dict) or "prompt" not in item or "assertions" not in item:
            issues.append(f"Eval item #{idx + 1} in 'evals.json' missing 'prompt' or 'assertions'.")
            continue
        if not isinstance(item["assertions"], list) or len(item["assertions"]) == 0:
            issues.append(f"Eval item #{idx + 1} in 'evals.json' must have non-empty assertions list.")
        if "id" in item:
            item_id = str(item["id"])
            if item_id in seen_ids:
                issues.append(f"Duplicate eval id '{item_id}' in 'evals/evals.json'.")
            seen_ids.add(item_id)


def _check_scripts_pep723(skill_path: str, warnings: list[str]) -> None:
    """Warn if Python scripts in scripts/ omit PEP 723 inline metadata."""
    scripts_dir = os.path.join(skill_path, "scripts")
    if not os.path.isdir(scripts_dir):
        return
    for script_file in sorted(os.listdir(scripts_dir)):
        if not script_file.endswith(".py"):
            continue
        script_full = os.path.join(scripts_dir, script_file)
        try:
            with open(script_full, "r", encoding="utf-8", errors="ignore") as sf:
                script_head = sf.read(PEP723_SCAN_BYTES)
        except OSError:
            continue
        if "# /// script" not in script_head:
            warnings.append(
                f"Python script '{script_file}' in scripts/ does not declare PEP 723 metadata block (# /// script)."
            )


def _check_reference_links(skill_path: str, warnings: list[str]) -> None:
    """Validate relative links in SKILL.md and references/*.md."""
    _check_links_in_file(os.path.join(skill_path, "SKILL.md"), skill_path, "SKILL.md", warnings)
    refs_dir = os.path.join(skill_path, "references")
    if not os.path.isdir(refs_dir):
        return
    for entry in sorted(os.listdir(refs_dir)):
        if entry.endswith(".md"):
            ref_path = os.path.join(refs_dir, entry)
            if os.path.isfile(ref_path):
                _check_links_in_file(ref_path, refs_dir, f"references/{entry}", warnings)


def validate_skill(skill_dir: str) -> dict[str, Any]:
    """Validate a single Agent Skill directory and return a structured report."""
    issues: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {}

    skill_path = os.path.abspath(skill_dir)
    dir_name = os.path.basename(skill_path.rstrip(os.sep))
    if dir_name == "skills":
        dir_name = os.path.basename(os.path.dirname(skill_path.rstrip(os.sep)))

    if not os.path.isdir(skill_path):
        return {"valid": False, "skill_dir": skill_dir, "errors": [f"Target path '{skill_dir}' is not a valid directory."], "warnings": [], "stats": {}}

    skill_md_path = os.path.join(skill_path, "SKILL.md")
    if not os.path.isfile(skill_md_path):
        return {"valid": False, "skill_dir": skill_dir, "errors": ["Missing required SKILL.md file at skill root."], "warnings": [], "stats": {}}

    with open(skill_md_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    fm, body = _parse_frontmatter(content, issues)
    _validate_size_limits(content, body, stats, warnings)
    skill_name = _validate_frontmatter_fields(fm, dir_name, skill_path, issues, warnings, stats)

    if not GOTCHAS_HEADING_REGEX.search(body):
        warnings.append("Missing recommended '## Gotchas' section in SKILL.md.")

    _check_toolkit_nesting(skill_path, warnings)
    _check_reference_links(skill_path, warnings)

    for entry in sorted(os.listdir(skill_path)):
        entry_path = os.path.join(skill_path, entry)
        if os.path.isfile(entry_path) and entry not in ALLOWED_ROOT_FILES:
            warnings.append(
                f"Unexpected file in skill root: '{entry}'. Move documentation to references/, code to scripts/, or data to assets/."
            )

    for sub in ("references", "scripts", "examples", "assets", "evals"):
        stats[f"has_{sub}"] = os.path.isdir(os.path.join(skill_path, sub))

    _validate_evals_dir(skill_path, skill_name, issues, warnings, stats)
    _check_scripts_pep723(skill_path, warnings)

    return {
        "valid": len(issues) == 0,
        "skill_dir": skill_dir,
        "errors": issues,
        "warnings": warnings,
        "stats": stats,
    }


def main() -> None:
    """CLI entrypoint emitting JSON report to stdout and diagnostics to stderr."""
    args = parse_args()
    report = validate_skill(args.skill_dir)

    if report["valid"]:
        sys.stderr.write(f"✅ Skill '{args.skill_dir}' passed validation.\n")
    else:
        sys.stderr.write(f"❌ Skill '{args.skill_dir}' failed validation ({len(report['errors'])} errors).\n")
    for warning in report["warnings"]:
        sys.stderr.write(f"  ⚠️ Warning: {warning}\n")

    print(json.dumps(report, indent=2))
    if not report["valid"] or (args.strict and report["warnings"]):
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
