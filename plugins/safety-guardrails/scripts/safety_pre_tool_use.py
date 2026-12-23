#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.9"
# ///

"""Antigravity PreToolUse safety guardrail hook for run_command.

Reads protojson payload on stdin, evaluates high-risk command patterns across
normalized shell segments, and always exits 0 emitting strict camelCase JSON:
  - {"decision": "deny", "reason": "..."} to block dangerous or unreadable inputs
  - {"decision": "allow"} to let normal commands proceed
"""

from __future__ import annotations

import json
import re
import sys

LINE_CONTINUATION_RE = re.compile(r"\\\r?\n[ \t]*")
SEGMENT_SPLIT_RE = re.compile(r"(?:&&|\|\||[;\n|])")
QUOTED_TARGET_STRIP = "'\"()"

DANGEROUS_RM_TARGETS = frozenset(
    {
        "/",
        "/*",
        ".",
        "./",
        "./*",
        "~",
        "~/",
        "~/*",
        "$HOME",
        "$HOME/",
        "$HOME/*",
        "${HOME}",
        "${HOME}/",
        "${HOME}/*",
    }
)

HOOK_BYPASS_RE = re.compile(
    r"(?:"
    r"\bgit\b.*\bcommit\b.*(?:^|\s)(?:--no-verify\b|-[a-zA-Z]*n[a-zA-Z]*(?=$|[\s)'\"]))"
    r"|\bgit\b.*\bpush\b.*(?:^|\s)--no-verify\b"
    r"|\bHUSKY\s*=\s*0\b.*\bgit\b.*\bcommit\b"
    r"|\bgit\b.*\bcore\.hooksPath\s*="
    r")"
)

COMPOSE_VOLUME_WIPE_RE = re.compile(
    r"(?:\bdocker(?:\s+\S+)*?\s+compose|\bdocker-compose)\b.*\bdown\b.*(?:\s--volumes\b|\s-[a-zA-Z]*v[a-zA-Z]*(?=$|[\s)'\"]))"
)

DOCKER_VOLUME_DESTROY_RE = re.compile(
    r"\bdocker\b(?:\s+[^\s]+)*?\s+(?:volume\s+(?:prune|rm)\b|system\s+prune\b.*--volumes\b)"
)

AGE_PRIVATE_KEY_RE = re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{58}", re.IGNORECASE)

FULL_COMMAND_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Command contains a raw AGE-SECRET-KEY private key. Load keys via SOPS_AGE_KEY_FILE instead.",
        AGE_PRIVATE_KEY_RE,
    ),
)

SEGMENT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Bypassing Git hooks (--no-verify, -n, HUSKY=0, or core.hooksPath) is blocked by safety-guardrails.",
        HOOK_BYPASS_RE,
    ),
    (
        "Destructive Docker Compose volume wipe (down -v / --volumes) is blocked. Use 'down' without -v.",
        COMPOSE_VOLUME_WIPE_RE,
    ),
    (
        "Destructive Docker volume prune/remove is blocked to protect persistent database/upload volumes.",
        DOCKER_VOLUME_DESTROY_RE,
    ),
)


def normalize_command(command_line: str) -> str:
    """Collapse backslash line continuations so split flags cannot evade checks."""
    return LINE_CONTINUATION_RE.sub(" ", command_line)


def _is_destructive_rm(segment: str) -> bool:
    """Return True when a shell segment runs recursive+force rm on root, home, or cwd."""
    raw_tokens = segment.split()
    rm_index = -1
    for idx, token in enumerate(raw_tokens):
        cleaned = token.lstrip("()$`")
        if cleaned == "rm":
            rm_index = idx
            break
    if rm_index == -1:
        return False

    recursive = False
    force = False
    after_double_dash = False
    targets: list[str] = []

    for token in raw_tokens[rm_index + 1 :]:
        if not after_double_dash and token == "--":
            after_double_dash = True
            continue
        if not after_double_dash and token == "--recursive":
            recursive = True
            continue
        if not after_double_dash and token == "--force":
            force = True
            continue
        if not after_double_dash and token.startswith("-") and not token.startswith("--") and len(token) > 1:
            flags = token[1:]
            if "r" in flags or "R" in flags:
                recursive = True
            if "f" in flags:
                force = True
            continue
        targets.append(token.strip(QUOTED_TARGET_STRIP))

    if not (recursive and force):
        return False
    return any(target in DANGEROUS_RM_TARGETS for target in targets)


def evaluate_command(command_line: str) -> dict[str, str]:
    """Return an Antigravity PreToolUse decision object for a shell command."""
    normalized = normalize_command(command_line)
    for reason, pattern in FULL_COMMAND_RULES:
        if pattern.search(normalized):
            return {"decision": "deny", "reason": reason}

    for segment in SEGMENT_SPLIT_RE.split(normalized):
        stripped = segment.strip()
        if not stripped:
            continue
        for reason, pattern in SEGMENT_RULES:
            if pattern.search(stripped):
                return {"decision": "deny", "reason": reason}
        if _is_destructive_rm(stripped):
            return {
                "decision": "deny",
                "reason": "Destructive root/home/cwd recursive deletion is blocked by safety-guardrails.",
            }

    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
        if not raw.strip():
            print("safety_pre_tool_use: empty stdin payload", file=sys.stderr)
            print(json.dumps({"decision": "deny", "reason": "safety-guardrails received empty hook input."}))
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            print("safety_pre_tool_use: stdin JSON payload is not an object", file=sys.stderr)
            print(json.dumps({"decision": "deny", "reason": "safety-guardrails received malformed hook input."}))
            return 0
        tool_call = payload.get("toolCall")
        args = tool_call.get("args") if isinstance(tool_call, dict) else None
        command_line = args.get("CommandLine") if isinstance(args, dict) else None
        if not isinstance(command_line, str):
            print("safety_pre_tool_use: missing string CommandLine in hook payload", file=sys.stderr)
            print(json.dumps({"decision": "deny", "reason": "safety-guardrails missing CommandLine in hook input."}))
            return 0
        print(json.dumps(evaluate_command(command_line)))
        return 0
    except json.JSONDecodeError as exc:
        print(f"safety_pre_tool_use: invalid stdin JSON: {exc}", file=sys.stderr)
        print(json.dumps({"decision": "deny", "reason": "safety-guardrails failed to parse hook input JSON."}))
        return 0
    except Exception as exc:  # noqa: BLE001 - fail closed with exit 0 per Antigravity contract
        print(f"safety_pre_tool_use: unexpected error: {exc}", file=sys.stderr)
        print(json.dumps({"decision": "deny", "reason": "safety-guardrails encountered an internal error."}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
