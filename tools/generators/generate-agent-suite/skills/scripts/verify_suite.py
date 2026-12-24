#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

"""
Suite Verification Engine (`verify_suite.py`)
Validates an agent suite across all 6 Antigravity primitives (skills, rules,
subagents, hooks, sidecars, and plugins) in both source-repo layout
(`tools/generators/<tool>/skills/scripts/`) and compiled plugin layout
(`skills/<tool>/scripts/`).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {"examples", "evals", "references", "assets", ".git", "__pycache__"}
VALIDATOR_SPECS: dict[str, tuple[str, str]] = {
    "skills": ("generate-skill", "validate_skill.py"),
    "rules": ("generate-rule", "validate_rule.py"),
    "subagents": ("generate-subagent", "validate_subagent.py"),
    "hooks": ("generate-hook", "validate_hook.py"),
    "sidecars": ("generate-sidecar", "validate_sidecar.py"),
    "plugins": ("generate-plugin", "validate_plugin.py"),
}


def resolve_validator(script_dir: Path, tool_name: str, filename: str) -> Path | None:
    """Locate child validator in source repo, compiled plugin, or legacy layout."""
    candidates = (
        script_dir.parent.parent.parent / tool_name / "skills" / "scripts" / filename,
        script_dir.parent.parent / tool_name / "scripts" / filename,
        script_dir.parent.parent.parent / "skills" / tool_name / "scripts" / filename,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def resolve_toolkit_root(explicit: str | None, target: Path, script_dir: Path) -> Path | None:
    """Locate ai-agent-toolkit root containing bin/plugin_compiler.py."""
    if explicit:
        root = Path(explicit).expanduser().resolve()
        return root if (root / "bin" / "plugin_compiler.py").is_file() else None
    for base in (target.resolve(), Path.cwd().resolve(), script_dir.resolve()):
        for candidate in (base, *base.parents):
            if (candidate / "bin" / "plugin_compiler.py").is_file():
                return candidate
    return None


def discover_components(target: Path) -> dict[str, list[Path]]:
    """Discover all skills, rules, subagents, hooks, sidecars, and plugins under target."""
    found: dict[str, list[Path]] = {key: [] for key in VALIDATOR_SPECS}
    if target.is_file():
        if target.name == "SKILL.md":
            found["skills"].append(target.parent)
        elif target.name == "hooks.json":
            found["hooks"].append(target)
        elif target.name == "sidecar.json":
            found["sidecars"].append(target)
        elif target.name == "plugin.json":
            found["plugins"].append(target.parent)
        elif target.name == "agent.md" or (target.suffix == ".md" and "agents" in target.parent.parts):
            found["subagents"].append(target)
        elif target.suffix == ".md":
            found["rules"].append(target)
        return found

    if (target / "SKILL.md").is_file():
        found["skills"].append(target)
        return found

    for root_str, dirs, files in os.walk(target):
        root = Path(root_str)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        rel_parts = () if root == target else root.relative_to(target).parts
        parts = target.parts + rel_parts

        if "SKILL.md" in files:
            found["skills"].append(root)
        if "plugin.json" in files:
            found["plugins"].append(root)
        if "hooks.json" in files:
            found["hooks"].append(root / "hooks.json")
        if "sidecar.json" in files:
            found["sidecars"].append(root / "sidecar.json")
        if "scripts" in rel_parts:
            continue
        if "rules" in parts:
            for fname in sorted(files):
                if fname.endswith(".md") and fname not in {"SKILL.md", "README.md"}:
                    found["rules"].append(root / fname)
        if "agents" in parts:
            for fname in sorted(files):
                if fname.endswith(".md") and fname not in {"SKILL.md", "README.md"}:
                    found["subagents"].append(root / fname)

    return {key: sorted(set(paths)) for key, paths in found.items()}


def _extract_messages(raw_stdout: str) -> tuple[list[str], list[str]]:
    """Extract structured warnings and errors from child validator JSON stdout."""
    try:
        parsed = json.loads(raw_stdout)
    except json.JSONDecodeError:
        return [], []
    if not isinstance(parsed, dict):
        return [], []
    warnings = list(parsed.get("warnings", [])) if isinstance(parsed.get("warnings"), list) else []
    errors = list(parsed.get("errors", [])) if isinstance(parsed.get("errors"), list) else []
    if not warnings and not errors and isinstance(parsed.get("results"), list):
        for item in parsed["results"]:
            if isinstance(item, dict):
                warnings.extend(item.get("warnings", []))
                errors.extend(item.get("errors", []))
    return [str(w) for w in warnings], [str(e) for e in errors]


def _run_item(
    category: str,
    item_path: Path,
    validator: Path | None,
    toolkit_root: Path | None,
    strict: bool,
) -> dict[str, Any]:
    """Execute one child validator script against a discovered item."""
    if validator is None:
        return {
            "path": str(item_path),
            "valid": False,
            "warnings": [],
            "output": "",
            "errors": f"Missing validator script for category '{category}'.",
        }

    cmd = [sys.executable, str(validator), str(item_path)]
    if category == "rules":
        cmd.append("--json")
    if category == "plugins":
        if toolkit_root is None:
            return {
                "path": str(item_path),
                "valid": False,
                "warnings": [],
                "output": "",
                "errors": "Could not locate toolkit root (bin/plugin_compiler.py); pass --toolkit-root.",
            }
        cmd.extend(["--toolkit-root", str(toolkit_root)])
    if strict:
        cmd.append("--strict")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    warnings, _ = _extract_messages(proc.stdout)
    return {
        "path": str(item_path),
        "valid": proc.returncode == 0,
        "warnings": warnings,
        "output": proc.stdout.strip(),
        "errors": proc.stderr.strip(),
    }


def verify_suite(target_path: str, strict: bool = False, toolkit_root_arg: str | None = None) -> dict[str, Any]:
    """Inspect and validate all 6 primitive categories under target_path."""
    script_dir = Path(__file__).resolve().parent
    target = Path(target_path)
    summary: dict[str, int] = {}
    results: dict[str, Any] = {
        "target": target_path,
        "strict": strict,
        "valid": True,
        "summary": summary,
    }
    for key in VALIDATOR_SPECS:
        results[key] = []
        summary[f"total_{key}"] = 0
        summary[f"passed_{key}"] = 0

    if not target.exists():
        results["valid"] = False
        results["error"] = f"Target path does not exist: {target_path}"
        return results

    discovered = discover_components(target)
    total_found = sum(len(paths) for paths in discovered.values())
    if total_found == 0:
        results["valid"] = False
        results["error"] = (
            f"No skills, rules, subagents, hooks, sidecars, or plugins found under: {target_path}"
        )
        return results

    toolkit_root = resolve_toolkit_root(toolkit_root_arg, target, script_dir)
    for category, (tool_name, script_name) in VALIDATOR_SPECS.items():
        validator = resolve_validator(script_dir, tool_name, script_name)
        for item in discovered[category]:
            summary[f"total_{category}"] += 1
            entry = _run_item(category, item, validator, toolkit_root, strict)
            if entry["valid"]:
                summary[f"passed_{category}"] += 1
            else:
                results["valid"] = False
            results[category].append(entry)

    return results


def _print_human(results: dict[str, Any]) -> None:
    """Render concise human-readable verification report."""
    print("\n=======================================================")
    print(f"🔍 Agent Suite Verification: {results['target']}")
    print("=======================================================")
    if "error" in results:
        print(f"\n❌ ERROR: {results['error']}")

    for category in VALIDATOR_SPECS:
        items = results[category]
        if not items:
            continue
        print(f"\n📦 {category.upper()} AUDIT:")
        for entry in items:
            status = "✅ PASS" if entry["valid"] else "❌ FAIL"
            print(f"  [{status}] {entry['path']}")
            for warning in entry["warnings"]:
                print(f"      ⚠️ {warning}")
            if not entry["valid"]:
                if entry["output"]:
                    print(f"      {entry['output']}")
                if entry["errors"]:
                    print(f"      stderr: {entry['errors']}")

    summary = results["summary"]
    print("\n-------------------------------------------------------")
    print("📊 SUITE SCORECARD:")
    for category in VALIDATOR_SPECS:
        total = summary[f"total_{category}"]
        if total:
            print(f"   {category.capitalize():<10}: {summary[f'passed_{category}']}/{total} Passed")
    print(f"   Overall Status: {'✅ SUITE VALIDATED' if results['valid'] else '❌ SUITE HAS ISSUES'}")
    print("=======================================================\n")


def main() -> int:
    """CLI entrypoint for verify_suite.py."""
    parser = argparse.ArgumentParser(
        description="Verify an Agent Suite across skills, rules, subagents, hooks, sidecars, and plugins."
    )
    parser.add_argument("target", help="Path to suite directory, topic module, or plugin.")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures across all validators.")
    parser.add_argument(
        "--toolkit-root",
        default=None,
        help="Optional explicit ai-agent-toolkit root (needed when validating plugins from outside the repo).",
    )
    args = parser.parse_args()

    results = verify_suite(args.target, strict=args.strict, toolkit_root_arg=args.toolkit_root)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        _print_human(results)
    return 0 if results["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
