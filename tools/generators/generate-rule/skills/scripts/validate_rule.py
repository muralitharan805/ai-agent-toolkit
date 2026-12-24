#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "pyyaml>=6.0",
# ]
# ///

"""
Rule Validator for Antigravity Rules (`validate_rule.py`)
Enforces Antigravity rule byte limits (including @[label](path) expansion),
frontmatter syntax, valid snake_case triggers, AGENTS.md/GEMINI.md rules,
flat rules/ scan depth checks, and toolkit authoring conventions.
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

VALID_TRIGGERS = {"model_decision", "glob", "always_on", "manual"}
VALID_TRIGGERS_LOWER = {t.replace("_", "").lower(): t for t in VALID_TRIGGERS}
STANDALONE_FILENAMES = {"AGENTS.md", "GEMINI.md"}
MAX_RECOMMENDED_CHARS = 8000
HARD_RULE_BYTES = 24000  # Official Antigravity rule file limit; UTF-8, after expanding includes.
MAX_INCLUDE_DEPTH = 5
MAX_INCLUDE_READ_BYTES = HARD_RULE_BYTES * 2
ISO_DATE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FRONTMATTER_REGEX = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n([\s\S]*))?$")
INCLUDE_REGEX = re.compile(r"@\[[^\]]+\]\(([^)]+)\)")
FENCE_LINE_REGEX = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FENCED_BLOCK_REGEX = re.compile(r"(?m)^ {0,3}(`{3,}|~{3,}).*?\n[\s\S]*?^ {0,3}\1[ \t]*$")
INLINE_CODE_REGEX = re.compile(r"`[^`\n]+`")


def _strip_code(content: str) -> str:
    """Remove fenced and inline code spans before scanning directives."""
    return INLINE_CODE_REGEX.sub("", FENCED_BLOCK_REGEX.sub("", content))


def _parse_frontmatter(
    content: str,
    is_standalone: bool,
) -> tuple[dict[str, Any], str, list[str], list[str]]:
    """Extract YAML frontmatter and body; standalone AGENTS/GEMINI fail open."""
    errors: list[str] = []
    warnings: list[str] = []
    if not content.startswith("---"):
        if not is_standalone:
            errors.append("Rule file must start with YAML frontmatter ('---').")
        return {}, content, errors, warnings

    match = FRONTMATTER_REGEX.match(content)
    if not match:
        msg = "Rule file frontmatter is not properly closed with '---'."
        (warnings if is_standalone else errors).append(msg)
        return {}, content, errors, warnings

    raw_yaml, body = match.group(1), match.group(2) or ""
    try:
        parsed = yaml.safe_load(raw_yaml)
    except (yaml.YAMLError, ValueError) as exc:
        msg = f"Failed to parse YAML frontmatter: {exc}"
        (warnings if is_standalone else errors).append(msg)
        return {}, body, errors, warnings

    if not isinstance(parsed, dict):
        msg = "Frontmatter YAML must be an object/dictionary."
        (warnings if is_standalone else errors).append(msg)
        return {}, body, errors, warnings
    return parsed, body, errors, warnings


def _expand_includes(
    text: str,
    base_dir: str,
    visited: set[str],
    depth: int,
    warnings: list[str],
) -> tuple[str, int]:
    """Expand @[label](path) includes (stripping target frontmatter) with cycle guard."""
    if depth > MAX_INCLUDE_DEPTH:
        warnings.append(f"Inline @[...] include nesting exceeded depth {MAX_INCLUDE_DEPTH}.")
        return text, 0

    include_count = 0
    cleaned = _strip_code(text)
    targets = [m.group(1).strip() for m in INCLUDE_REGEX.finditer(cleaned)]
    if not targets:
        return text, 0

    expanded = text
    for raw_target in targets:
        target_path = os.path.expanduser(raw_target) if raw_target.startswith("~/") else os.path.join(base_dir, raw_target)
        abs_target = os.path.abspath(target_path)
        if abs_target in visited:
            warnings.append(f"Circular inline @[...] include detected: '{raw_target}'.")
            continue
        if not os.path.isfile(abs_target):
            warnings.append(f"Inline @[...] include target not found: '{raw_target}'.")
            continue
        try:
            with open(abs_target, "r", encoding="utf-8") as fh:
                included_raw = fh.read(MAX_INCLUDE_READ_BYTES + 1)
        except OSError as exc:
            warnings.append(f"Failed to read inline @[...] include '{raw_target}': {exc}")
            continue
        if len(included_raw.encode("utf-8")) > MAX_INCLUDE_READ_BYTES:
            warnings.append(f"Inline @[...] include '{raw_target}' exceeds safe expansion cap; size may exceed 24,000 bytes.")
            include_count += 1
            expanded += "\n" + included_raw
            continue
        include_count += 1
        fm_match = FRONTMATTER_REGEX.match(included_raw)
        included_body = fm_match.group(2) or "" if fm_match else included_raw
        sub_expanded, sub_count = _expand_includes(
            included_body, os.path.dirname(abs_target), visited | {abs_target}, depth + 1, warnings
        )
        include_count += sub_count
        pattern = re.compile(r"@\[[^\]]+\]\(" + re.escape(raw_target) + r"\)")
        expanded = pattern.sub(lambda _: sub_expanded, expanded, count=1)

    return expanded, include_count


def _has_unbalanced_fences(content: str) -> tuple[bool, int]:
    """Detect unbalanced CommonMark fenced code blocks respecting fence length/char."""
    active_char: str | None = None
    active_len = 0
    fence_count = 0
    for line in content.splitlines():
        match = FENCE_LINE_REGEX.match(line)
        if not match:
            continue
        marker, rest = match.group(1), match.group(2)
        if active_char is None:
            active_char, active_len = marker[0], len(marker)
            fence_count += 1
        elif marker[0] == active_char and len(marker) >= active_len and rest.strip() == "":
            active_char, active_len = None, 0
            fence_count += 1
    return active_char is not None, fence_count


def _is_iso_date(value: str) -> bool:
    """Return True if value is a valid YYYY-MM-DD calendar date."""
    if not ISO_DATE_REGEX.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _validate_frontmatter_fields(
    fm: dict[str, Any],
    is_standalone: bool,
    issues: list[str],
    warnings: list[str],
    stats: dict[str, Any],
) -> None:
    """Validate trigger, description/summary, globs, and toolkit metadata fields."""
    trigger = fm.get("trigger")
    if is_standalone and not trigger:
        stats["trigger"] = "always_on"
    elif not trigger:
        issues.append("Frontmatter missing required field: 'trigger'.")
    elif not isinstance(trigger, str) or trigger not in VALID_TRIGGERS:
        suggested = VALID_TRIGGERS_LOWER.get(str(trigger).replace("_", "").replace("-", "").lower())
        hint = f" Did you mean '{suggested}'? Antigravity silently discards invalid/camelCase triggers." if suggested else ""
        issues.append(f"Invalid trigger: '{trigger}'. Must be one of: {sorted(VALID_TRIGGERS)}.{hint}")
    else:
        stats["trigger"] = trigger

    summary_val = fm.get("description")
    if is_standalone and (not isinstance(summary_val, str) or not summary_val.strip()):
        summary_val = fm.get("summary")
    if not isinstance(summary_val, str) or not summary_val.strip():
        if trigger == "model_decision":
            issues.append("Field 'description' is required for model_decision rules.")
        elif not is_standalone:
            warnings.append("A description is recommended for Antigravity rules.")
    else:
        desc_str = summary_val.strip()
        if len(desc_str) > 1024:
            issues.append(f"Field 'description' exceeds toolkit limit of 1024 characters ({len(desc_str)} chars).")
        if len(desc_str) < 10:
            warnings.append("Field 'description' is very short. Describe the scope and when it applies.")

    if trigger == "glob":
        globs = fm.get("globs", fm.get("glob"))
        stats["has_globs"] = bool(globs)
        if not isinstance(globs, str) or not all(piece.strip() for piece in globs.split(",")):
            issues.append(
                "A glob rule needs 'globs' (or 'glob') as a non-empty, comma-separated string, "
                'e.g. globs: "**/*.ts, **/*.tsx". YAML arrays are not the documented format.'
            )

    if is_standalone:
        return
    if "framework_version" not in fm:
        warnings.append("Missing recommended metadata field: 'framework_version'. Prevents context drift.")
    verified_date = fm.get("last_verified_date")
    if verified_date is None:
        warnings.append("Missing recommended metadata field: 'last_verified_date'. Helps alert on stale context.")
    elif isinstance(verified_date, datetime.date):
        return
    elif not isinstance(verified_date, str) or not _is_iso_date(verified_date):
        warnings.append(f"Field 'last_verified_date' ('{verified_date}') should use ISO format YYYY-MM-DD.")


def _check_nested_rules_dir(file_path: str, warnings: list[str]) -> None:
    """Warn if a rule file sits inside a nested subdirectory under rules/."""
    parts = os.path.normpath(os.path.abspath(file_path)).split(os.sep)
    if any(skip in parts for skip in ("examples", "references", "assets", "evals", "scripts")):
        return
    if "rules" not in parts[:-1]:
        return
    rules_idx = len(parts) - 2 - parts[:-1][::-1].index("rules")
    if (len(parts) - 2) > rules_idx:
        warnings.append(
            "Rule is nested inside a subdirectory under 'rules/'; Antigravity ignores nested rules unless registered in rules.json."
        )


def validate_rule_file(file_path: str) -> dict[str, Any]:
    """Validate a single rule markdown file (modular rule, AGENTS.md, or GEMINI.md)."""
    issues: list[str] = []
    warnings: list[str] = []
    is_standalone = os.path.basename(file_path) in STANDALONE_FILENAMES
    stats: dict[str, Any] = {
        "char_count": 0,
        "byte_count": 0,
        "expanded_byte_count": 0,
        "estimated_tokens": 0,
        "include_count": 0,
        "line_count": 0,
        "trigger": None,
        "is_standalone": is_standalone,
        "has_globs": False,
        "has_constraints": False,
        "has_examples": False,
    }

    if not os.path.isfile(file_path):
        return {"valid": False, "file": file_path, "errors": [f"File does not exist: {file_path}"], "warnings": [], "stats": stats}

    try:
        with open(file_path, "r", encoding="utf-8") as fh:
            content = fh.read()
    except OSError as exc:
        return {"valid": False, "file": file_path, "errors": [f"Failed to read file: {exc}"], "warnings": [], "stats": stats}

    abs_path = os.path.abspath(file_path)
    char_count = len(content)
    byte_count = len(content.encode("utf-8"))
    expanded, include_count = _expand_includes(content, os.path.dirname(abs_path), {abs_path}, 0, warnings)
    expanded_bytes = len(expanded.encode("utf-8"))

    stats.update({
        "char_count": char_count,
        "byte_count": byte_count,
        "expanded_byte_count": expanded_bytes,
        "estimated_tokens": math.ceil(expanded_bytes / 4),
        "include_count": include_count,
        "line_count": len(content.splitlines()),
    })

    if byte_count > HARD_RULE_BYTES:
        issues.append(f"Rule exceeds Antigravity's 24,000-byte file limit ({byte_count} UTF-8 bytes).")
    elif expanded_bytes > HARD_RULE_BYTES:
        issues.append(
            f"Rule exceeds Antigravity's 24,000-byte limit after expanding @[...] includes ({expanded_bytes} UTF-8 bytes)."
        )
    if char_count > MAX_RECOMMENDED_CHARS:
        warnings.append(f"Rule exceeds the toolkit's recommended 8,000-character budget ({char_count} chars).")

    fm, body, fm_errors, fm_warnings = _parse_frontmatter(content, is_standalone)
    issues.extend(fm_errors)
    warnings.extend(fm_warnings)

    if fm or is_standalone:
        _validate_frontmatter_fields(fm, is_standalone, issues, warnings, stats)

    _check_nested_rules_dir(file_path, warnings)

    if not re.search(r"^#\s+.+", body, re.MULTILINE):
        warnings.append("Missing primary heading (# Title).")
    if not re.search(r"^##\s+Description", body, re.MULTILINE | re.IGNORECASE) and not is_standalone:
        warnings.append("Missing '## Description' section.")

    has_constraints = bool(re.search(r"^##\s+Constraints", body, re.MULTILINE | re.IGNORECASE))
    stats["has_constraints"] = has_constraints
    if not has_constraints:
        (warnings if is_standalone else issues).append(
            "Missing recommended '## Constraints' section." if is_standalone else "Missing mandatory '## Constraints' section."
        )

    has_examples = bool(re.search(r"^##\s+Examples", body, re.MULTILINE | re.IGNORECASE))
    stats["has_examples"] = has_examples
    if not has_examples and not is_standalone:
        warnings.append("Missing recommended '## Examples' section.")

    unbalanced, fence_count = _has_unbalanced_fences(content)
    if unbalanced:
        issues.append(f"Unbalanced code block fences detected ({fence_count} fences matched).")

    return {"valid": len(issues) == 0, "file": file_path, "errors": issues, "warnings": warnings, "stats": stats}


def main() -> None:
    """CLI entrypoint for validate_rule.py."""
    parser = argparse.ArgumentParser(
        description="Validate Antigravity rule markdown files against size, include expansion, trigger, and schema standards."
    )
    parser.add_argument("target", help="Path to rule file (.md) or directory containing rule files.")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 1).")
    args = parser.parse_args()

    files_to_check: list[str] = []
    if os.path.isfile(args.target):
        files_to_check.append(args.target)
    elif os.path.isdir(args.target):
        for root, _, files in os.walk(args.target):
            for file_name in files:
                if file_name.endswith(".md"):
                    files_to_check.append(os.path.join(root, file_name))
    else:
        sys.stderr.write(f"Error: Target path '{args.target}' does not exist.\n")
        sys.exit(1)

    if not files_to_check:
        sys.stderr.write(f"No markdown files found to validate in '{args.target}'.\n")
        sys.exit(1)

    results = [validate_rule_file(f) for f in sorted(files_to_check)]
    has_warnings = any(r["warnings"] for r in results)
    overall_valid = all(r["valid"] for r in results) and (not args.strict or not has_warnings)

    if args.json:
        print(json.dumps({"valid": overall_valid, "results": results}, indent=2))
    else:
        for r in results:
            if r["valid"]:
                print(f"✅ Rule '{r['file']}' passed validation.")
            else:
                print(f"❌ Rule '{r['file']}' FAILED validation:")
                for err in r["errors"]:
                    print(f"  - Error: {err}")
            for warning in r["warnings"]:
                print(f"  ⚠️ Warning: {warning}")
        passed = sum(1 for r in results if r["valid"])
        print("\n--- Summary ---")
        print(f"Total: {len(results)} | Passed: {passed} | Failed: {len(results) - passed}")
        if args.strict and has_warnings:
            print("⚠️ Strict mode: warnings treated as failures.")

    sys.exit(0 if overall_valid else 1)


if __name__ == "__main__":
    main()
