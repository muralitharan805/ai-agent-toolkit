#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///

"""Deterministic validator for Antigravity App sidecar.json files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

VALID_BUILTINS = {"schedule"}
VALID_RESTART_POLICIES = {"always", "on-failure", "never"}
RESERVED_ARG_KEYS = {"PLUGIN_ROOT", "PLUGIN_DATA"}
ALLOWED_PERM_KEYS = {"workspace_uris", "access_grants"}
SECRET_RE = re.compile(
    r"(AGE-SECRET-KEY-1[0-9A-Z]{58}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAIza[0-9A-Za-z_-]{35}\b|\bsk-[A-Za-z0-9_-]{20,}\b|\bghp_[A-Za-z0-9]{30,}\b)"
)
ARG_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
CRON_TZ_RE = re.compile(r"^CRON_TZ=[A-Za-z0-9_/+:-]+\s+")
SCRIPT_EXTS = {".py", ".js", ".mjs", ".cjs", ".sh"}


def _is_five_field_cron(expr: str) -> bool:
    """Check basic 5-field cron structure with optional CRON_TZ prefix."""
    cleaned = CRON_TZ_RE.sub("", expr.strip())
    fields = cleaned.split()
    return len(fields) == 5


def _validate_command_or_builtin(
    data: dict[str, Any],
    sidecar_dir: Path,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate mutually exclusive command/builtin, args, and restart_policy."""
    has_cmd = "command" in data and data["command"] is not None
    has_builtin = "builtin" in data and data["builtin"] is not None
    if has_cmd == has_builtin:
        errors.append("sidecar.json must specify exactly one of 'command' or 'builtin' (mutually exclusive).")
        return

    policy = data.get("restart_policy", "always")
    if not isinstance(policy, str) or policy not in VALID_RESTART_POLICIES:
        errors.append(f"Field 'restart_policy' ('{policy}') must be one of: {sorted(VALID_RESTART_POLICIES)}.")

    args = data.get("args")
    if args is not None and (not isinstance(args, list) or not all(isinstance(a, str) for a in args)):
        errors.append("Field 'args' must be an array of strings.")
        return
    args_list: list[str] = args or []

    if has_builtin:
        builtin = data["builtin"]
        if not isinstance(builtin, str) or builtin not in VALID_BUILTINS:
            errors.append(f"Unsupported 'builtin': '{builtin}'. Supported values: {sorted(VALID_BUILTINS)}.")
            return
        if builtin == "schedule":
            if len(args_list) < 2:
                errors.append("Builtin 'schedule' requires args: [\"<cron>\", \"<command>\", ...].")
            elif not _is_five_field_cron(args_list[0]):
                errors.append(f"First arg for builtin 'schedule' must be a 5-field cron expression (got '{args_list[0]}').")
            if policy in {"on-failure", "never"}:
                warnings.append(
                    f"Builtin 'schedule' should keep restart_policy at 'always' (got '{policy}'; on-failure/never apply only to one-shot command sidecars)."
                )
        return

    command = data["command"]
    if not isinstance(command, str) or not command.strip():
        errors.append("Field 'command' must be a non-empty string.")
        return
    for candidate in args_list:
        if candidate.startswith("-") or "${" in candidate:
            continue
        p = Path(candidate)
        if not p.is_absolute() and p.suffix.lower() in SCRIPT_EXTS and not (sidecar_dir / p).is_file():
            warnings.append(f"Referenced local script '{candidate}' was not found inside '{sidecar_dir}'.")
            break


def _validate_arguments(data: dict[str, Any], raw_text: str, errors: list[str], warnings: list[str]) -> None:
    """Validate arguments[] declarations, reserved keys, and ${KEY} references."""
    declared: set[str] = set()
    raw_args = data.get("arguments")
    if raw_args is not None:
        if not isinstance(raw_args, list):
            errors.append("Field 'arguments' must be an array of objects.")
            return
        for idx, item in enumerate(raw_args):
            if not isinstance(item, dict):
                errors.append(f"arguments[{idx}] must be an object.")
                continue
            key = item.get("key")
            if not isinstance(key, str) or not key.strip():
                errors.append(f"arguments[{idx}] requires non-empty string field 'key'.")
                continue
            if key in RESERVED_ARG_KEYS:
                errors.append(f"arguments[{idx}].key '{key}' is reserved and cannot be declared.")
            elif key in declared:
                errors.append(f"Duplicate argument key '{key}' in arguments[].")
            declared.add(key)
            if "string_arg" in item and not isinstance(item["string_arg"], dict):
                errors.append(f"arguments[{idx}].string_arg must be an object.")
            if "workspace_arg" in item and not isinstance(item["workspace_arg"], dict):
                errors.append(f"arguments[{idx}].workspace_arg must be an object.")

    for ref in sorted(set(ARG_REF_RE.findall(raw_text))):
        if ref not in RESERVED_ARG_KEYS and ref not in declared:
            warnings.append(f"Placeholder '${{{ref}}}' is referenced but not declared in arguments[].")


def _validate_permissions(data: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    """Validate agent_permissions object structure."""
    perms = data.get("agent_permissions")
    if perms is None:
        return
    if not isinstance(perms, dict):
        errors.append("Field 'agent_permissions' must be an object.")
        return
    for key in perms:
        if key not in ALLOWED_PERM_KEYS:
            warnings.append(f"Unknown key '{key}' in agent_permissions (documented: {sorted(ALLOWED_PERM_KEYS)}).")
    for key in ALLOWED_PERM_KEYS:
        val = perms.get(key)
        if val is not None and (not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val)):
            errors.append(f"Field 'agent_permissions.{key}' must be an array of non-empty strings.")


def validate_sidecar_file(sidecar_path: Path) -> dict[str, Any]:
    """Validate a single sidecar.json configuration file."""
    errors: list[str] = []
    warnings: list[str] = []
    if not sidecar_path.is_file():
        return {"valid": False, "file": str(sidecar_path), "errors": [f"File not found: {sidecar_path}"], "warnings": []}
    try:
        raw_text = sidecar_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "file": str(sidecar_path), "errors": [f"Invalid JSON: {exc}"], "warnings": []}
    if not isinstance(data, dict) or not data:
        return {"valid": False, "file": str(sidecar_path), "errors": ["sidecar.json must be a non-empty JSON object."], "warnings": []}
    if SECRET_RE.search(raw_text):
        errors.append("Potential plaintext secret detected inside sidecar.json.")

    env = data.get("env")
    if env is not None and (not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())):
        errors.append("Field 'env' must be an object mapping string keys to string values.")

    for str_key in ("description", "display_name"):
        if str_key in data and not isinstance(data[str_key], str):
            errors.append(f"Field '{str_key}' must be a string.")

    _validate_command_or_builtin(data, sidecar_path.resolve().parent, errors, warnings)
    _validate_arguments(data, raw_text, errors, warnings)
    _validate_permissions(data, errors, warnings)

    parts = sidecar_path.resolve().parts
    if ".agents" in parts and "plugins" in parts and "sidecars" in parts:
        warnings.append(
            "Sidecar sits inside a workspace plugin (.agents/plugins/); Antigravity only runs sidecars from global plugins (~/.gemini/config/plugins/)."
        )

    return {"valid": len(errors) == 0, "file": str(sidecar_path), "errors": errors, "warnings": warnings}


def main() -> int:
    """CLI entrypoint for validate_sidecar.py."""
    parser = argparse.ArgumentParser(description="Validate an Antigravity App sidecar.json file.")
    parser.add_argument("sidecar_file", help="Path to sidecar.json")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 1).")
    args = parser.parse_args()

    result = validate_sidecar_file(Path(args.sidecar_file))
    print(json.dumps(result, indent=2))
    if not result["valid"]:
        for err in result["errors"]:
            print(f"❌ {err}", file=sys.stderr)
        return 1
    for warning in result["warnings"]:
        print(f"⚠️ {warning}", file=sys.stderr)
    if args.strict and result["warnings"]:
        return 1
    print(f"✅ Sidecar '{args.sidecar_file}' passed validation.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
