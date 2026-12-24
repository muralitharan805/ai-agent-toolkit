#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.9"
# ///

"""Context budget reporter for Antigravity rule files and canonical plugins.

Checks rules against:
  - Per-file hard cap: 24,000 UTF-8 bytes (official Antigravity limit)
  - Toolkit optimal budget: 8,000 chars (warning only)
  - Aggregate rules budget: 20,000 estimated tokens (ceil(utf8_bytes / 4))
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

PER_FILE_BYTE_LIMIT = 24_000
RECOMMENDED_CHAR_LIMIT = 8_000
AGGREGATE_TOKEN_LIMIT = 20_000


def estimate_tokens(utf8_bytes: int) -> int:
    """Estimate token count conservatively using 4 bytes/token heuristic."""
    return math.ceil(utf8_bytes / 4) if utf8_bytes > 0 else 0


def measure_rule_files(rule_paths: list[Path], root_label: str) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    total_bytes = 0
    total_chars = 0

    for rule_path in sorted(dict.fromkeys(p.resolve() for p in rule_paths)):
        if not rule_path.is_file():
            errors.append(f"Rule file not found: {rule_path}")
            continue
        raw = rule_path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        byte_len = len(raw)
        char_len = len(text)
        est_tokens = estimate_tokens(byte_len)
        total_bytes += byte_len
        total_chars += char_len
        status = "ok"
        if byte_len > PER_FILE_BYTE_LIMIT:
            status = "over_file_limit"
            errors.append(f"{rule_path.name}: {byte_len} bytes exceeds 24,000-byte per-file limit.")
        elif char_len > RECOMMENDED_CHAR_LIMIT:
            status = "over_recommended_chars"
            warnings.append(f"{rule_path.name}: {char_len} chars exceeds 8,000-char toolkit target.")
        entries.append(
            {
                "file": str(rule_path),
                "bytes": byte_len,
                "chars": char_len,
                "estimated_tokens": est_tokens,
                "status": status,
            }
        )

    total_tokens = estimate_tokens(total_bytes)
    if total_tokens > AGGREGATE_TOKEN_LIMIT:
        errors.append(
            f"{root_label}: aggregate rules ~{total_tokens} tokens exceed 20,000-token defaultRulesBudget."
        )

    return {
        "target": root_label,
        "rule_count": len(entries),
        "total_bytes": total_bytes,
        "total_chars": total_chars,
        "estimated_tokens": total_tokens,
        "budget_pct": round((total_tokens / AGGREGATE_TOKEN_LIMIT) * 100, 1),
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "files": entries,
    }


def collect_plugin_rules(plugin_dir: Path, toolkit_root: Path) -> list[Path]:
    sys.path.insert(0, str(toolkit_root / "bin"))
    from plugin_compiler import inspect_plugin  # type: ignore[import-not-found]

    info = inspect_plugin(plugin_dir, toolkit_root)
    if not info["valid"]:
        raise ValueError(f"Invalid plugin '{plugin_dir}': {info['errors']}")
    return [Path(p) for p in info["rules"]]


def print_table(reports: list[dict[str, Any]]) -> None:
    print(f"{'TARGET':<34} {'RULES':>5} {'BYTES':>8} {'~TOKENS':>8} {'BUDGET%':>8} {'STATUS':>8}")
    print("-" * 77)
    for rep in reports:
        flag = "PASS" if rep["valid"] else "FAIL"
        print(
            f"{rep['target']:<34} {rep['rule_count']:>5} {rep['total_bytes']:>8} "
            f"{rep['estimated_tokens']:>8} {rep['budget_pct']:>7.1f}% {flag:>8}"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Measure rule byte/token budgets against Antigravity 24 KB per-file and 20k aggregate limits."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--path", help="Directory containing rule .md files (scanned recursively)")
    group.add_argument("--plugin", help="Canonical plugin directory (e.g. plugins/docker-ops)")
    group.add_argument("--all-plugins", action="store_true", help="Report budgets for every plugin in plugins/")
    parser.add_argument("--toolkit-root", default=None, help="Toolkit root (defaults to parent of bin/)")
    parser.add_argument("--format", choices=("json", "table"), default="json")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any limit is exceeded")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    toolkit_root = (
        Path(args.toolkit_root).expanduser().resolve()
        if args.toolkit_root
        else Path(__file__).resolve().parents[1]
    )
    reports: list[dict[str, Any]] = []

    if args.path:
        target = Path(args.path).expanduser().resolve()
        if not target.is_dir():
            print(f"Error: directory not found: {target}", file=sys.stderr)
            return 1
        rule_files = sorted(
            p for p in target.rglob("*.md")
            if p.parent.name == "rules" or target.name == "rules"
        )
        reports.append(measure_rule_files(rule_files, str(target.name)))
    elif args.plugin:
        plugin_dir = Path(args.plugin).expanduser().resolve()
        rules = collect_plugin_rules(plugin_dir, toolkit_root)
        reports.append(measure_rule_files(rules, f"plugins/{plugin_dir.name}"))
    else:
        plugins_root = toolkit_root / "plugins"
        if plugins_root.is_dir():
            for child in sorted(plugins_root.iterdir()):
                if child.is_dir() and (child / "plugin.json").is_file():
                    rules = collect_plugin_rules(child, toolkit_root)
                    reports.append(measure_rule_files(rules, f"plugins/{child.name}"))

    overall_valid = all(rep["valid"] for rep in reports)
    if args.format == "table":
        print_table(reports)
    else:
        print(json.dumps({"valid": overall_valid, "reports": reports}, indent=2))

    if args.strict and not overall_valid:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
