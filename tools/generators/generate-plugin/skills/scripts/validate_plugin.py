#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///

"""CLI validator for canonical ai-agent-toolkit plugins.

Delegates validation directly to bin/plugin_compiler.py so authoring checks
and sync compilation share a single source of truth.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def resolve_toolkit_root(start: Path) -> Path:
    """Walk upward from start to locate bin/plugin_compiler.py."""
    for candidate in (start, *start.parents):
        if (candidate / "bin" / "plugin_compiler.py").is_file():
            return candidate
    raise FileNotFoundError("Could not locate toolkit root containing bin/plugin_compiler.py.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate a canonical ai-agent-toolkit plugin directory."
    )
    parser.add_argument("plugin_dir", help="Path to plugin directory containing plugin.json")
    parser.add_argument(
        "--toolkit-root",
        default=None,
        help="Optional explicit toolkit root (auto-detected if omitted)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (exit 1).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    plugin_dir = Path(args.plugin_dir).expanduser().resolve()
    toolkit_root = (
        Path(args.toolkit_root).expanduser().resolve()
        if args.toolkit_root
        else resolve_toolkit_root(Path(__file__).resolve())
    )
    sys.path.insert(0, str(toolkit_root / "bin"))
    from plugin_compiler import inspect_plugin  # type: ignore[import-not-found]

    result = inspect_plugin(plugin_dir, toolkit_root)
    printable = {k: v for k, v in result.items() if k != "manifest"}
    print(json.dumps(printable, indent=2))
    if not result["valid"]:
        for err in result["errors"]:
            print(f"❌ {err}", file=sys.stderr)
        return 1
    for warning in result["warnings"]:
        print(f"⚠️ {warning}", file=sys.stderr)
    if args.strict and result["warnings"]:
        return 1
    print(f"✅ Plugin '{args.plugin_dir}' passed validation.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
