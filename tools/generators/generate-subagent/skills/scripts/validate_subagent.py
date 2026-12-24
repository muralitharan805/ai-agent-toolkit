#!/usr/bin/env python3
# /// script
# dependencies = [
#   "pyyaml>=6.0",
# ]
# requires-python = ">=3.10"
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
FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n([\s\S]*))?$")
FENCE_LINE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
READ_ONLY_HINT_RE = re.compile(r"\b(read-only|auditor|reviewer)\b", re.IGNORECASE)

MUTATING_TOOLS = {"write_file", "edit_file", "run_command"}
VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}
VALID_POLICIES = {"off", "auto", "eager", "sandbox"}
BOOL_FIELDS = ("mainAgent", "subagent", "excludeDefaultComponents")
PATH_LIST_FIELDS = ("skills", "plugins", "rules", "agents", "hooks")
COMMON_TOOL_TYPOS = {
    "readfile": "read_file",
    "writefile": "write_file",
    "editfile": "edit_file",
    "runcommand": "run_command",
    "sendmessage": "send_message",
    "searchweb": "search_web",
    "view_file": "read_file",
    "write_to_file": "write_file",
    "replace_file_content": "edit_file",
    "bash": "run_command",
    "shell": "run_command",
    "execute": "run_command",
}


def _has_unbalanced_fences(text: str) -> tuple[bool, int]:
    """Check CommonMark-style fenced code blocks respecting fence char and length."""
    active_char: str | None = None
    active_len = 0
    count = 0
    for line in text.splitlines():
        match = FENCE_LINE_RE.match(line)
        if not match:
            continue
        marker, rest = match.group(1), match.group(2)
        if active_char is None:
            active_char, active_len = marker[0], len(marker)
            count += 1
        elif marker[0] == active_char and len(marker) >= active_len and rest.strip() == "":
            active_char, active_len = None, 0
            count += 1
    return active_char is not None, count


def _validate_identity(
    fm: dict[str, Any],
    path: Path,
    errors: list[str],
    warnings: list[str],
) -> tuple[str | None, str]:
    """Validate name (matching <name>.md or <name>/agent.md) and description."""
    name = fm.get("name")
    is_dir_layout = path.name == "agent.md"
    expected_name = path.parent.name if is_dir_layout else path.stem

    if not isinstance(name, str) or not NAME_RE.match(name):
        errors.append("Field 'name' must be lowercase kebab-case.")
    elif name != expected_name:
        if is_dir_layout:
            errors.append(f"Field 'name' ('{name}') must match parent directory name ('{expected_name}').")
        else:
            errors.append(f"Field 'name' ('{name}') must match filename stem ('{expected_name}').")

    description = fm.get("description")
    desc_text = description.strip() if isinstance(description, str) else ""
    if len(desc_text) < 15:
        errors.append("Field 'description' must be a non-empty string describing delegation triggers.")

    # Warn if nested deeper than agents/<name>.md or agents/<name>/agent.md.
    parts = path.resolve().parts
    if "agents" in parts[:-1]:
        agents_idx = len(parts) - 2 - parts[:-1][::-1].index("agents")
        depth_after = len(parts) - 1 - agents_idx
        if depth_after > (2 if is_dir_layout else 1):
            warnings.append(
                "Subagent is nested deeper than one level under 'agents/'; register it in agents.json to load."
            )
    return name if isinstance(name, str) else None, desc_text


def _validate_schema_fields(fm: dict[str, Any], errors: list[str]) -> None:
    """Validate official enum, boolean, and dependency list frontmatter fields."""
    model = fm.get("model")
    if model is not None and (not isinstance(model, str) or model not in VALID_MODELS):
        errors.append(f"Field 'model' ('{model}') must be one of: {sorted(VALID_MODELS)}.")

    policy = fm.get("commandExecutionPolicy")
    if policy is not None and (not isinstance(policy, str) or policy not in VALID_POLICIES):
        errors.append(f"Field 'commandExecutionPolicy' ('{policy}') must be one of: {sorted(VALID_POLICIES)}.")

    for field in BOOL_FIELDS:
        if field in fm and not isinstance(fm[field], bool):
            errors.append(f"Field '{field}' must be a boolean (true or false).")

    mcp_servers = fm.get("mcpServers")
    if mcp_servers is not None and (
        not isinstance(mcp_servers, list) or not all(isinstance(item, dict) for item in mcp_servers)
    ):
        errors.append("Field 'mcpServers' must be a list of objects.")

    for field in PATH_LIST_FIELDS:
        value = fm.get(field)
        if value is not None and (
            not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value)
        ):
            errors.append(f"Field '{field}' must be a list of non-empty path strings.")


def _validate_tools(
    fm: dict[str, Any],
    name: str | None,
    desc_text: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate explicit tools allowlist, read-only posture, typos, and send_message."""
    tools = fm.get("tools")
    if not isinstance(tools, list) or not tools or not all(isinstance(t, str) and t.strip() for t in tools):
        errors.append("Field 'tools' must be a non-empty list of explicit tool names (toolkit least-privilege policy).")
        return

    tool_set = set(tools)
    if READ_ONLY_HINT_RE.search(desc_text) and (tool_set & MUTATING_TOOLS):
        warnings.append(
            f"Subagent '{name}' sounds read-only/auditor/reviewer but grants mutating tools: {sorted(tool_set & MUTATING_TOOLS)}."
        )

    for tool_name in tools:
        suggestion = COMMON_TOOL_TYPOS.get(tool_name.lower())
        if suggestion and suggestion != tool_name:
            warnings.append(
                f"Tool '{tool_name}' looks misspelled/aliased (did you mean '{suggestion}'?); unmapped names may hang the subagent."
            )

    if fm.get("excludeDefaultComponents") is True and fm.get("subagent", True) is not False:
        if "send_message" not in tool_set:
            warnings.append(
                "Field 'excludeDefaultComponents: true' omits auto-provisioned 'send_message'; add 'send_message' to 'tools' if the subagent must reply to its parent."
            )


def validate_subagent_file(path: Path) -> dict[str, Any]:
    """Validate a single Antigravity custom subagent Markdown file."""
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"valid": False, "file": str(path), "errors": [f"File not found: {path}"], "warnings": []}

    content = path.read_text(encoding="utf-8")
    if not content.startswith("---"):
        return {"valid": False, "file": str(path), "errors": ["Subagent file must start with YAML frontmatter."], "warnings": []}

    match = FRONTMATTER_RE.match(content)
    if not match:
        return {"valid": False, "file": str(path), "errors": ["Unclosed YAML frontmatter."], "warnings": []}

    try:
        fm = yaml.safe_load(match.group(1))
    except (yaml.YAMLError, ValueError) as exc:
        return {"valid": False, "file": str(path), "errors": [f"Invalid YAML frontmatter: {exc}"], "warnings": []}
    if not isinstance(fm, dict):
        return {"valid": False, "file": str(path), "errors": ["Frontmatter must be a mapping."], "warnings": []}

    name, desc_text = _validate_identity(fm, path, errors, warnings)
    _validate_schema_fields(fm, errors)
    _validate_tools(fm, name, desc_text, errors, warnings)

    body = (match.group(2) or "").strip()
    if len(body) < 40:
        errors.append("System prompt body is too short or empty.")
    unbalanced, fences = _has_unbalanced_fences(body)
    if unbalanced:
        errors.append(f"Unbalanced code fences detected ({fences}).")

    return {"valid": len(errors) == 0, "file": str(path), "name": name, "errors": errors, "warnings": warnings}


def main() -> int:
    """CLI entrypoint for validate_subagent.py."""
    parser = argparse.ArgumentParser(description="Validate an Antigravity custom subagent Markdown file.")
    parser.add_argument("agent_file", help="Path to agents/<name>.md or agents/<name>/agent.md")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 1).")
    args = parser.parse_args()

    result = validate_subagent_file(Path(args.agent_file))
    print(json.dumps(result, indent=2))
    if not result["valid"]:
        for err in result["errors"]:
            print(f"❌ {err}", file=sys.stderr)
        return 1
    for warning in result["warnings"]:
        print(f"⚠️ {warning}", file=sys.stderr)
    if args.strict and result["warnings"]:
        return 1
    print(f"✅ Subagent '{args.agent_file}' passed validation.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
