#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.9"
# ///

"""Antigravity PreToolUse safety guardrail hook for run_command.

Reads protojson payload on stdin, evaluates high-risk command patterns, and
always exits 0 emitting strict camelCase JSON on stdout:
  - {"decision": "deny", "reason": "..."} to block dangerous commands
  - {"decision": "allow"} to let normal commands proceed
"""

from __future__ import annotations

import json
import re
import sys

BLOCK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Bypassing Git pre-commit/commit-msg hooks (--no-verify) is blocked by safety-guardrails.",
        re.compile(r"\bgit\b.*\bcommit\b.*--no-verify\b"),
    ),
    (
        "Destructive Docker Compose volume wipe (down -v / --volumes) is blocked. Use 'down' without -v.",
        re.compile(r"\bdocker(?:\s+compose|-compose)\b.*\bdown\b.*(?:\s--volumes\b|\s-[a-zA-Z]*v[a-zA-Z]*(?:\s|$))"),
    ),
    (
        "Destructive 'docker volume prune' is blocked to protect persistent database/upload volumes.",
        re.compile(r"\bdocker\s+volume\s+prune\b"),
    ),
    (
        "Destructive root/home recursive deletion is blocked by safety-guardrails.",
        re.compile(r"\brm\b\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(?:/\s*$|/\*|\.(?:\s|$)|~(?:/?\s*$|/\*))"),
    ),
    (
        "Command contains a raw AGE-SECRET-KEY private key. Load keys via SOPS_AGE_KEY_FILE instead.",
        re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{58}"),
    ),
)


def evaluate_command(command_line: str) -> dict[str, str]:
    """Return an Antigravity PreToolUse decision object for a shell command."""
    for reason, pattern in BLOCK_RULES:
        if pattern.search(command_line):
            return {"decision": "deny", "reason": reason}
    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        print(f"safety_pre_tool_use: invalid stdin JSON: {exc}", file=sys.stderr)
        print(json.dumps({"decision": "allow"}))
        return 0

    tool_call = payload.get("toolCall") if isinstance(payload, dict) else None
    args = tool_call.get("args") if isinstance(tool_call, dict) else None
    command_line = args.get("CommandLine", "") if isinstance(args, dict) else ""
    if not isinstance(command_line, str):
        command_line = ""

    print(json.dumps(evaluate_command(command_line)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
