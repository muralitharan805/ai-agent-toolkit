#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

"""
resolve_and_search_vault.py: Cross-workspace Obsidian vault discovery and search helper.
Resolves the user's Obsidian vault path without hardcoded directories, inspects PARA/MOC
structure and daily-notes config, and ranks candidate existing notes for Smart 3-Way Routing.
Emits structured JSON to stdout and diagnostics to stderr.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

PARA_DIRS = ("01_Inbox", "02_Projects", "03_Areas", "04_Resources", "05_Archive")
IGNORED_DIRS = {".git", ".obsidian", ".trash", "node_modules"}
TOKEN_PATTERN = re.compile(r"[a-z0-9_-]{2,}")
HEADING_PATTERN = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for vault resolution and note search."""
    parser = argparse.ArgumentParser(
        description="Discover an Obsidian vault and search existing notes/MOCs for routing learnings.",
        epilog=(
            "Examples:\n"
            "  python3 scripts/resolve_and_search_vault.py --query 'namei symlink permissions' --domain linux\n"
            "  python3 scripts/resolve_and_search_vault.py --vault /path/to/vault --query 'postgresql brin'"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--vault", default="", help="Explicit path to Obsidian vault root")
    parser.add_argument("--query", default="", help="Keywords from the topic or AI explanation")
    parser.add_argument("--domain", default="", help="Optional target domain hint (e.g. linux, angular, docker)")
    parser.add_argument("--limit", type=int, default=8, help="Max candidate notes to return (default: 8)")
    parser.add_argument("--include-archive", action="store_true", help="Include 05_Archive/ in search results")
    return parser.parse_args()


def obsidian_config_candidates() -> list[Path]:
    """Return OS-specific Obsidian global config paths."""
    home = Path.home()
    candidates = [
        home / ".config" / "obsidian" / "obsidian.json",
        home / "Library" / "Application Support" / "obsidian" / "obsidian.json",
    ]
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "obsidian" / "obsidian.json")
    return candidates


def vaults_from_obsidian_config() -> list[tuple[Path, str, bool, int]]:
    """Read registered vaults from Obsidian's native global configuration file."""
    discovered: list[tuple[Path, str, bool, int]] = []
    for cfg_path in obsidian_config_candidates():
        if not cfg_path.is_file():
            continue
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        vaults = data.get("vaults", {})
        if not isinstance(vaults, dict):
            continue
        for entry in vaults.values():
            if not isinstance(entry, dict) or not entry.get("path"):
                continue
            v_path = Path(str(entry["path"])).expanduser()
            if v_path.is_dir():
                discovered.append((
                    v_path.resolve(),
                    f"obsidian_config:{cfg_path}",
                    bool(entry.get("open", False)),
                    int(entry.get("ts", 0) or 0),
                ))
    discovered.sort(key=lambda item: (item[2], item[3]), reverse=True)
    return discovered


def find_ancestor_vault(start_dir: Path) -> Path | None:
    """Walk upward from current directory looking for an .obsidian directory."""
    current = start_dir.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".obsidian").is_dir():
            return candidate
    return None


def scan_common_roots() -> list[Path]:
    """Perform shallow discovery under common user document directories."""
    home = Path.home()
    roots = [home / "Documents", home / "Obsidian", home / "notes"]
    found: list[Path] = []
    for base in roots:
        if not base.is_dir():
            continue
        for root, dirs, _ in os.walk(base):
            rel_parts = Path(root).relative_to(base).parts
            if len(rel_parts) > 3:
                dirs[:] = []
                continue
            if ".obsidian" in dirs:
                found.append(Path(root).resolve())
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if not d.startswith(".")]
    return found


def resolve_vault(explicit_vault: str) -> tuple[Path | None, str, list[str]]:
    """Resolve the active Obsidian vault path and list alternate discovered vaults."""
    alternates: list[str] = []

    if explicit_vault:
        candidate = Path(explicit_vault).expanduser().resolve()
        if candidate.is_dir():
            return candidate, "cli_arg", alternates
        return None, "cli_arg_not_found", alternates

    env_vault = os.environ.get("OBSIDIAN_VAULT_PATH", "").strip()
    if env_vault:
        candidate = Path(env_vault).expanduser().resolve()
        if candidate.is_dir():
            return candidate, "env:OBSIDIAN_VAULT_PATH", alternates

    ancestor = find_ancestor_vault(Path.cwd())
    if ancestor:
        return ancestor, "cwd_ancestor", alternates

    cfg_vaults = vaults_from_obsidian_config()
    if cfg_vaults:
        alternates = [str(item[0]) for item in cfg_vaults[1:]]
        return cfg_vaults[0][0], cfg_vaults[0][1], alternates

    scanned = scan_common_roots()
    if scanned:
        alternates = [str(p) for p in scanned[1:]]
        return scanned[0], "common_dir_scan", alternates

    return None, "not_found", alternates


def read_daily_notes_config(vault_root: Path) -> dict[str, str]:
    """Resolve today's daily note location from .obsidian/daily-notes.json or defaults."""
    config_file = vault_root / ".obsidian" / "daily-notes.json"
    folder = "01_Inbox/daily_notes" if (vault_root / "01_Inbox").is_dir() else ""
    fmt = "YYYY-MM-DD"
    template = ""

    if config_file.is_file():
        try:
            data = json.loads(config_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                folder = str(data.get("folder", folder)).strip("/")
                fmt = str(data.get("format", fmt))
                template = str(data.get("template", ""))
        except (OSError, json.JSONDecodeError):
            pass

    today_str = date.today().isoformat()
    filename = f"{today_str}.md" if fmt == "YYYY-MM-DD" else f"{today_str}.md"
    rel_daily = f"{folder}/{filename}" if folder else filename
    daily_path = vault_root / rel_daily
    return {
        "folder": folder or ".",
        "format": fmt,
        "template": template,
        "today_rel_path": rel_daily,
        "today_exists": str(daily_path.is_file()).lower(),
    }


def extract_frontmatter_type(text: str) -> str:
    """Extract the 'type' field from YAML frontmatter if present."""
    if not text.startswith("---"):
        return ""
    parts = text.split("---", 2)
    if len(parts) < 3:
        return ""
    match = re.search(r"(?m)^type:\s*['\"]?([A-Za-z0-9_-]+)['\"]?", parts[1])
    return match.group(1) if match else ""


def tokenize(text: str) -> list[str]:
    """Normalize query text into unique lowercase search tokens."""
    seen: set[str] = set()
    tokens: list[str] = []
    for tok in TOKEN_PATTERN.findall(text.lower()):
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def score_note(
    rel_path: str,
    text: str,
    query_tokens: list[str],
    domain_tokens: list[str],
) -> tuple[int, list[str], list[str]]:
    """Score a note against query and domain keywords using filename, headings, and body."""
    rel_lower = rel_path.lower()
    stem_lower = Path(rel_path).stem.lower()
    headings = [h.strip() for h in HEADING_PATTERN.findall(text)[:6]]
    headings_lower = " ".join(headings).lower()
    body_lower = text.lower()

    score = 0
    matched: list[str] = []
    for tok in query_tokens:
        hits = 0
        if tok in stem_lower:
            hits += 8
        elif tok in rel_lower:
            hits += 4
        if tok in headings_lower:
            hits += 5
        body_count = min(body_lower.count(tok), 5)
        hits += body_count
        if hits > 0:
            matched.append(tok)
            score += hits

    for dom in domain_tokens:
        if dom in rel_lower:
            score += 4

    return score, matched, headings[:3]


def scan_vault_notes(
    vault_root: Path,
    query: str,
    domain: str,
    limit: int,
    include_archive: bool,
) -> dict[str, Any]:
    """Scan Markdown notes, MOCs, resource domains, and templates in the vault."""
    query_tokens = tokenize(query)
    domain_tokens = tokenize(domain)

    mocs: list[dict[str, str]] = []
    candidates: list[dict[str, Any]] = []
    resource_domains: set[str] = set()
    templates: list[str] = []
    total_notes = 0

    for root, dirs, files in os.walk(vault_root):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and (include_archive or d != "05_Archive")]
        rel_dir = os.path.relpath(root, vault_root)
        parts = [] if rel_dir == "." else rel_dir.split(os.sep)

        if len(parts) == 2 and parts[0] == "04_Resources":
            resource_domains.add(parts[1])

        for fname in sorted(files):
            if not fname.endswith(".md"):
                continue
            total_notes += 1
            full_path = Path(root) / fname
            rel_path = os.path.relpath(full_path, vault_root)

            if rel_path.startswith("04_Resources/templates/"):
                templates.append(rel_path)
                continue

            try:
                text = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            note_type = extract_frontmatter_type(text)
            is_moc = note_type.lower() == "moc" or fname.lower().endswith("-moc.md")
            if is_moc:
                if not domain_tokens or any(dt in rel_path.lower() or dt in text.lower() for dt in domain_tokens):
                    mocs.append({"path": rel_path, "depth": str(len(parts) + 1)})

            if query_tokens:
                score, matched, headings = score_note(rel_path, text, query_tokens, domain_tokens)
                if score > 0:
                    candidates.append({
                        "path": rel_path,
                        "score": score,
                        "matched_tokens": matched,
                        "type": note_type or ("moc" if is_moc else "unknown"),
                        "top_headings": headings,
                        "depth": len(parts) + 1,
                    })

    candidates.sort(key=lambda item: (-item["score"], item["path"]))
    return {
        "total_notes_scanned": total_notes,
        "resource_domains": sorted(resource_domains),
        "templates": templates,
        "matching_mocs": mocs[:12],
        "candidate_notes": candidates[: max(1, limit)],
    }


def main() -> int:
    """Execute cross-workspace vault resolution and search."""
    args = parse_args()
    vault_root, source, alternates = resolve_vault(args.vault)

    if vault_root is None:
        sys.stderr.write("Error: Unable to locate an Obsidian vault. Pass --vault or set OBSIDIAN_VAULT_PATH.\n")
        print(json.dumps({"status": "not_found", "resolution_source": source}, indent=2))
        return 1

    sys.stderr.write(f"Resolved Obsidian vault ({source}): {vault_root}\n")
    para_roots = [d for d in PARA_DIRS if (vault_root / d).is_dir()]
    daily_cfg = read_daily_notes_config(vault_root)
    review_queue = "01_Inbox/_AI_Review.md" if (vault_root / "01_Inbox" / "_AI_Review.md").is_file() else ""
    scan = scan_vault_notes(vault_root, args.query, args.domain, args.limit, args.include_archive)

    result = {
        "status": "ok",
        "vault_root": str(vault_root),
        "resolution_source": source,
        "alternate_vaults": alternates,
        "is_para_vault": len(para_roots) >= 3,
        "para_roots": para_roots,
        "review_queue_path": review_queue,
        "daily_notes": daily_cfg,
        **scan,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
