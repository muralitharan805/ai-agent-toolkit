#!/usr/bin/env python3
# /// script
# dependencies = [
#   "pyyaml>=6.0",
# ]
# requires-python = ">=3.9"
# ///

"""Deterministic validator for Antigravity custom subagent Markdown files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MUTATING_TOOLS = {"write_file", "edit_file", "run_command"}
READ_ONLY_HINT_RE = re.compile(r"\b(read-only|auditor|reviewer)\b", re.IGNORECASE)


def validate_subagent_file(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"valid": False, "file": str(path), "errors": [f"File not found: {path}"], "warnings": []}

    content = path.read_text(encoding="utf-8")
    if not content.startswith("---"):
        return {"valid": False, "file": str(path), "errors": ["Subagent file must start with YAML frontmatter."], "warnings": []}
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {"valid": False, "file": str(path), "errors": ["Unclosed YAML frontmatter."], "warnings": []}
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        return {"valid": False, "file": str(path), "errors": [f"Invalid YAML frontmatter: {exc}"], "warnings": []}
    if not isinstance(fm, dict):
        return {"valid": False, "file": str(path), "errors": ["Frontmatter must be a mapping."], "warnings": []}

    name = fm.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        errors.append("Field 'name' must be lowercase kebab-case.")
    elif name != path.stem:
        errors.append(f"Field 'name' ('{name}') must match filename stem ('{path.stem}').")

    description = fm.get("description")
    if not isinstance(description, str) or len(description.strip()) < 15:
        errors.append("Field 'description' must be a non-empty string describing delegation triggers.")

    tools = fm.get("tools")
    if not isinstance(tools, list) or not tools or not all(isinstance(t, str) and t.strip() for t in tools):
        errors.append("Field 'tools' must be a non-empty list of explicit tool names.")
    else:
        desc_text = str(description or "")
        if READ_ONLY_HINT_RE.search(desc_text) and any(t in MUTATING_TOOLS for t in tools):
            warnings.append(
                f"Subagent '{name}' sounds read-only/auditor/reviewer but grants mutating tools: {sorted(set(tools) & MUTATING_TOOLS)}."
            )

    body = parts[2].strip()
    if len(body) < 40:
        errors.append("System prompt body is too short or empty.")
    fences = len(re.findall(r"^`{3,}", body, re.MULTILINE))
    if fences % 2 != 0:
        errors.append(f"Unbalanced code fences detected ({fences}).")

    return {"valid": len(errors) == 0, "file": str(path), "name": name, "errors": errors, "warnings": warnings}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an Antigravity custom subagent Markdown file.")
    parser.add_argument("agent_file", help="Path to agents/<name>.md")
    args = parser.parse_args()
    result = validate_subagent_file(Path(args.agent_file))
    print(json.dumps(result, indent=2))
    if not result["valid"]:
        for err in result["errors"]:
            print(f"❌ {err}", file=sys.stderr)
        return 1
    print(f"✅ Subagent '{args.agent_file}' passed validation.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
