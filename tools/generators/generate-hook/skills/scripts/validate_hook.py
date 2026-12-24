#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///

"""Deterministic validator for Antigravity native hooks.json files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

GROUPED_EVENTS = {"PreToolUse", "PostToolUse"}
FLAT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation", "Stop"}
ALL_EVENTS = GROUPED_EVENTS | FLAT_EVENTS
LEGACY_TOOLS = {
    "view_file": "read_file",
    "write_to_file": "write_file",
    "replace_file_content": "edit_file",
}
LEGACY_TOOL_RE = re.compile(r"\b(" + "|".join(LEGACY_TOOLS.keys()) + r")\b")
SECRET_RE = re.compile(
    r"(AGE-SECRET-KEY-1[0-9A-Z]{58}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAIza[0-9A-Za-z_-]{35}\b|\bsk-[A-Za-z0-9_-]{20,}\b|\bghp_[A-Za-z0-9]{30,}\b)"
)
PARENT_TRAVERSAL_RE = re.compile(r"(?:^|[\s'\"=])(\.\./[A-Za-z0-9_./-]*)")
LOCAL_SCRIPT_RE = re.compile(r"(?<![.\w/])\./([A-Za-z0-9_./-]+)")
SH_SCRIPT_RE = re.compile(r"(?:^|[\s/'\"])[^\s'\"]+\.sh(?:$|[\s'\"])")


def _validate_command_paths(command: str, hook_dir: Path, label: str, errors: list[str], warnings: list[str]) -> None:
    """Reject parent traversal, verify ./ scripts exist, and warn on .sh portability."""
    for match in PARENT_TRAVERSAL_RE.finditer(command):
        errors.append(f"{label}: script path escapes hook root: '{match.group(1)}'.")
    for match in LOCAL_SCRIPT_RE.finditer(command):
        rel = Path(match.group(1))
        if ".." in rel.parts:
            errors.append(f"{label}: script path escapes hook root: './{match.group(1)}'.")
            continue
        if not (hook_dir / rel).is_file():
            errors.append(f"{label}: referenced local script does not exist: './{match.group(1)}'.")
    if SH_SCRIPT_RE.search(command):
        warnings.append(
            f"{label}: command invokes a '.sh' script directly; Windows cmd.exe cannot execute shell scripts (prefer python3 or node)."
        )


def validate_handler(handler: Any, hook_dir: Path, label: str, errors: list[str], warnings: list[str]) -> None:
    """Validate a single hook handler entry."""
    if not isinstance(handler, dict):
        errors.append(f"{label}: handler must be a JSON object.")
        return
    htype = handler.get("type", "command")
    if htype != "command":
        errors.append(f"{label}: unsupported handler type '{htype}' (only 'command' is supported).")
    command = handler.get("command")
    if not isinstance(command, str) or not command.strip():
        errors.append(f"{label}: 'command' must be a non-empty string.")
        return
    timeout = handler.get("timeout", 30)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        errors.append(f"{label}: 'timeout' must be a positive integer.")
    elif timeout > 60:
        warnings.append(f"{label}: timeout {timeout}s is high for synchronous agent-loop hooks.")
    if SECRET_RE.search(command):
        errors.append(f"{label}: potential plaintext secret detected inside command.")
    _validate_command_paths(command, hook_dir, label, errors, warnings)


def _validate_matcher(matcher: Any, glabel: str, errors: list[str], warnings: list[str]) -> None:
    """Validate PreToolUse/PostToolUse matcher string (allowing '' and '*')."""
    if not isinstance(matcher, str):
        errors.append(f"{glabel} requires string field 'matcher'.")
        return
    if matcher not in ("", "*"):
        try:
            re.compile(matcher)
        except re.error as exc:
            errors.append(f"{glabel}: invalid matcher regex: {exc}")
            return
    for legacy_match in sorted(set(LEGACY_TOOL_RE.findall(matcher))):
        warnings.append(
            f"{glabel}: matcher references retired tool name '{legacy_match}' (use '{LEGACY_TOOLS[legacy_match]}'; Antigravity matches verbatim)."
        )


def _validate_event_entries(
    hook_name: str,
    event_name: str,
    value: Any,
    hook_dir: Path,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate grouped (Pre/PostToolUse) or flat handler arrays."""
    if not isinstance(value, list):
        errors.append(f"Hook '{hook_name}.{event_name}' must be an array.")
        return
    if event_name not in GROUPED_EVENTS:
        for h_idx, handler in enumerate(value):
            validate_handler(handler, hook_dir, f"{hook_name}.{event_name}[{h_idx}]", errors, warnings)
        return

    for idx, group in enumerate(value):
        glabel = f"{hook_name}.{event_name}[{idx}]"
        if not isinstance(group, dict):
            errors.append(f"{glabel} must be a matcher group object.")
            continue
        if "matcher" not in group:
            errors.append(f"{glabel} requires string field 'matcher'.")
        else:
            _validate_matcher(group["matcher"], glabel, errors, warnings)
        handlers = group.get("hooks")
        if not isinstance(handlers, list) or not handlers:
            errors.append(f"{glabel} requires non-empty 'hooks' array.")
            continue
        for h_idx, handler in enumerate(handlers):
            validate_handler(handler, hook_dir, f"{glabel}.hooks[{h_idx}]", errors, warnings)


def validate_hooks_file(hooks_path: Path) -> dict[str, Any]:
    """Validate an Antigravity native hooks.json file."""
    errors: list[str] = []
    warnings: list[str] = []
    if not hooks_path.is_file():
        return {"valid": False, "file": str(hooks_path), "errors": [f"File not found: {hooks_path}"], "warnings": []}
    try:
        raw_text = hooks_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "file": str(hooks_path), "errors": [f"Invalid JSON: {exc}"], "warnings": []}
    if not isinstance(data, dict) or not data:
        return {"valid": False, "file": str(hooks_path), "errors": ["hooks.json must be a non-empty JSON object."], "warnings": []}
    if SECRET_RE.search(raw_text):
        errors.append("Potential plaintext secret detected inside hooks.json.")

    hook_dir = hooks_path.resolve().parent
    for hook_name, spec in data.items():
        if not isinstance(spec, dict):
            errors.append(f"Hook '{hook_name}' must map to an object.")
            continue
        if "enabled" in spec and not isinstance(spec["enabled"], bool):
            errors.append(f"Hook '{hook_name}.enabled' must be a boolean.")
        for key, value in spec.items():
            if key == "enabled":
                continue
            if key not in ALL_EVENTS:
                errors.append(f"Hook '{hook_name}': unknown event '{key}'.")
                continue
            _validate_event_entries(hook_name, key, value, hook_dir, errors, warnings)

    return {"valid": len(errors) == 0, "file": str(hooks_path), "errors": errors, "warnings": warnings}


def main() -> int:
    """CLI entrypoint for validate_hook.py."""
    parser = argparse.ArgumentParser(description="Validate an Antigravity native hooks.json file.")
    parser.add_argument("hooks_file", help="Path to hooks.json")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 1).")
    args = parser.parse_args()
    result = validate_hooks_file(Path(args.hooks_file))
    print(json.dumps(result, indent=2))
    if not result["valid"]:
        for err in result["errors"]:
            print(f"❌ {err}", file=sys.stderr)
        return 1
    for warning in result["warnings"]:
        print(f"⚠️ {warning}", file=sys.stderr)
    if args.strict and result["warnings"]:
        return 1
    print(f"✅ Hooks '{args.hooks_file}' passed validation.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
