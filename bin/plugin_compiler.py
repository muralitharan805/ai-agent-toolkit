#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///

"""Canonical plugin validator and multi-target compiler for ai-agent-toolkit.

Compiles a single canonical plugin bundle (selector-based virtual plugin or
self-contained plugin directory) into physical, tool-native plugin layouts for:
  - antigravity (.agents/plugins/<name>/ or ~/.gemini/config/plugins/<name>/)
  - claude      (.claude/plugins/<name>/ or ~/.claude/plugins/<name>/)
  - codex       (.codex/plugins/<name>/ or ${CODEX_HOME:-~/.codex}/plugins/<name>/)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

CONSUMER_ROOTS = ("frameworks", "infra", "domains", "shared")
ALL_ROOTS = (*CONSUMER_ROOTS, "tools")
SUPPORTED_TOOLS = ("antigravity", "claude", "codex")
PLUGIN_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
ANTIGRAVITY_MANIFEST_KEYS = (
    "$schema",
    "name",
    "displayName",
    "version",
    "description",
    "logo",
    "suggestedPrompts",
    "author",
    "license",
    "keywords",
    "homepage",
    "repository",
    "disabled",
    "extensions",
)
ALLOWED_LOGO_EXTS = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
BRAND_PREFIX_RE = re.compile(r"^(antigravity|gemini|claude|cursor)\b", re.IGNORECASE)
BRAND_SUFFIX_RE = re.compile(r"\b(plugin|mcp)$", re.IGNORECASE)
PRELOADED_SKILL_BODY_LIMIT = 24000
SKILL_FM_RE = re.compile(r"^---\r?\n[\s\S]*?\r?\n---(?:\r?\n([\s\S]*))?$")
SECRET_PATTERNS = (
    ("age-secret-key", re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{58}")),
    ("pem-private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("openai-api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("bearer-literal", re.compile(r"(?i)bearer\s+(?!\$\{|<)[A-Za-z0-9._~+/=-]{20,}")),
)


def has_always_on_trigger(rule_path: Path) -> bool:
    """Return True when a rule Markdown file explicitly declares trigger: always_on or omits frontmatter."""
    try:
        text = rule_path.read_text(encoding="utf-8")
    except OSError:
        return False
    lines = text.splitlines()
    idx = 0
    while idx < len(lines) and lines[idx].strip() == "":
        idx += 1
    if idx >= len(lines) or lines[idx].strip() != "---":
        return True
    for line in lines[idx + 1 :]:
        if line.strip() == "---":
            return False
        if re.match(r"^trigger\s*:\s*always_on\s*$", line.strip()):
            return True
    return False


def strip_yaml_frontmatter(text: str) -> str:
    """Remove leading YAML frontmatter block while preserving Markdown body."""
    lines = text.splitlines(keepends=True)
    idx = 0
    while idx < len(lines) and lines[idx].strip() == "":
        idx += 1
    if idx >= len(lines) or lines[idx].strip() != "---":
        return text
    idx += 1
    while idx < len(lines):
        if lines[idx].strip() == "---":
            return "".join(lines[idx + 1 :]).lstrip("\r\n")
        idx += 1
    return text


def ensure_no_symlink(path: Path) -> None:
    """Reject symlink paths so physical-copy boundaries remain intact."""
    abs_path = path.expanduser().absolute()
    if any(part.is_symlink() for part in (*abs_path.parents, abs_path)):
        raise ValueError(f"Symlink path is not supported: {path}")


def ensure_safe_relative(raw_path: str, label: str) -> Path:
    """Validate that a manifest-declared relative path stays inside plugin root."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"{label} must be a non-empty relative path.")
    if any(ch in raw_path for ch in "\r\n\0"):
        raise ValueError(f"{label} contains forbidden control characters.")
    rel = Path(raw_path.strip())
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"{label} escapes plugin root: '{raw_path}'.")
    return rel


def ensure_safe_selector(selector: str, label: str) -> str:
    """Reject empty, absolute, or parent-traversing selectors."""
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError(f"{label} must be a non-empty string.")
    cleaned = selector.strip().rstrip("/")
    if any(ch in cleaned for ch in "\r\n\0"):
        raise ValueError(f"{label} contains forbidden control characters.")
    rel = Path(cleaned)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"{label} must not be absolute or contain '..': '{selector}'.")
    return cleaned


def scan_for_secrets(text: str, source_label: str) -> list[str]:
    """Return error messages for any suspected plaintext secrets inside config text."""
    findings: list[str] = []
    for pattern_name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            findings.append(f"Potential plaintext secret ({pattern_name}) detected in {source_label}.")
    return findings


IGNORED_DIR_NAMES = {"__pycache__"}
IGNORED_FILE_SUFFIXES = {".pyc", ".pyo"}


def copy_tree_physical(source: Path, destination: Path) -> None:
    """Copy a directory tree physically while rejecting symlinks and build caches."""
    ensure_no_symlink(source)
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    os.chmod(destination, 0o755)
    for item in sorted(source.rglob("*"), key=lambda p: p.as_posix()):
        rel = item.relative_to(source)
        if any(part in IGNORED_DIR_NAMES for part in rel.parts):
            continue
        if item.is_file() and item.suffix in IGNORED_FILE_SUFFIXES:
            continue
        if item.is_symlink():
            raise ValueError(f"Symlink inside source tree is not supported: {item}")
        target = destination / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            os.chmod(target, 0o755)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            is_exec = bool(item.stat().st_mode & 0o111)
            os.chmod(target, 0o755 if is_exec else 0o644)


def resolve_toolkit_path(toolkit_root: Path, selector: str) -> Path | None:
    """Resolve a toolkit selector (full or root-relative) safely inside toolkit_root."""
    toolkit_root = toolkit_root.resolve()
    direct = (toolkit_root / selector).resolve()
    if direct.is_relative_to(toolkit_root) and direct.exists():
        return direct
    for root_name in ALL_ROOTS:
        candidate = (toolkit_root / root_name / selector).resolve()
        if candidate.is_relative_to(toolkit_root) and candidate.exists():
            return candidate
    return None


def resolve_skill_entries(
    plugin_dir: Path,
    toolkit_root: Path,
    selectors: list[str],
    errors: list[str],
) -> dict[str, Path]:
    """Resolve declared skill selectors and local plugin skills into {name: skill_dir}."""
    resolved: dict[str, Path] = {}
    for raw_selector in selectors:
        try:
            selector = ensure_safe_selector(raw_selector, "skills selector")
        except ValueError as exc:
            errors.append(str(exc))
            continue
        target = resolve_toolkit_path(toolkit_root, selector)
        if target is None:
            errors.append(f"Skill selector does not exist in toolkit: '{selector}'.")
            continue
        if (target / "SKILL.md").is_file():
            name = target.parent.name if target.name == "skills" else target.name
            resolved[name] = target
        elif (target / "skills" / "SKILL.md").is_file():
            resolved[target.name] = target / "skills"
        elif (target / "skills").is_dir():
            found_nested = False
            for child in sorted((target / "skills").iterdir()):
                if child.is_dir() and (child / "SKILL.md").is_file():
                    resolved[child.name] = child
                    found_nested = True
            if not found_nested:
                errors.append(f"Skill selector '{selector}' contains no SKILL.md.")
        else:
            errors.append(f"Skill selector '{selector}' does not resolve to a skill bundle.")

    local_skills = plugin_dir / "skills"
    if local_skills.is_dir():
        for child in sorted(local_skills.iterdir()):
            if child.is_dir() and (child / "SKILL.md").is_file():
                resolved[child.name] = child
    return resolved


def resolve_rule_entries(
    plugin_dir: Path,
    toolkit_root: Path,
    selectors: list[str],
    errors: list[str],
) -> list[Path]:
    """Resolve declared rule selectors and local plugin rules into deduplicated paths."""
    toolkit_resolved = toolkit_root.resolve()
    plugin_resolved = plugin_dir.resolve()
    ordered: list[Path] = []
    seen: set[Path] = set()

    for raw_selector in selectors:
        try:
            selector = ensure_safe_selector(raw_selector, "rules selector")
        except ValueError as exc:
            errors.append(str(exc))
            continue
        target = resolve_toolkit_path(toolkit_resolved, selector)
        if target is None:
            errors.append(f"Rule selector does not exist in toolkit: '{selector}'.")
            continue
        candidates: list[Path] = []
        if target.is_file() and target.suffix == ".md":
            candidates.append(target)
        elif (target / "rules").is_dir():
            candidates.extend(sorted(p for p in (target / "rules").glob("*.md") if p.is_file()))
        elif target.is_dir() and target.name == "rules":
            candidates.extend(sorted(p for p in target.glob("*.md") if p.is_file()))
        else:
            errors.append(f"Rule selector '{selector}' does not resolve to rule Markdown file(s).")
            continue
        for rule_file in candidates:
            rp = rule_file.resolve()
            if not rp.is_relative_to(toolkit_resolved) or rp.parent.name != "rules":
                errors.append(f"Rule '{selector}' must reside inside a toolkit 'rules/' directory.")
                continue
            if rp not in seen:
                seen.add(rp)
                ordered.append(rp)

    local_rules = plugin_dir / "rules"
    if local_rules.is_dir():
        for rule_file in sorted(p for p in local_rules.glob("*.md") if p.is_file()):
            rp = rule_file.resolve()
            if rp.is_relative_to(plugin_resolved) and rp not in seen:
                seen.add(rp)
                ordered.append(rp)
    return ordered


def resolve_optional_config_file(
    plugin_dir: Path,
    declared_value: Any,
    fallback_names: tuple[str, ...],
    label: str,
    errors: list[str],
    *,
    check_secrets: bool = False,
) -> Path | None:
    """Resolve and validate an optional JSON config file (MCP or hooks)."""
    candidate: Path | None = None
    if declared_value is not None:
        try:
            rel = ensure_safe_relative(str(declared_value), label)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        path = (plugin_dir / rel).resolve()
        if not path.is_relative_to(plugin_dir.resolve()):
            errors.append(f"{label} escapes plugin directory: '{declared_value}'.")
            return None
        if not path.is_file():
            errors.append(f"Declared {label} file does not exist: '{declared_value}'.")
            return None
        candidate = path
    else:
        for name in fallback_names:
            path = plugin_dir / name
            if path.is_file():
                candidate = path.resolve()
                break

    if candidate is None:
        return None

    try:
        ensure_no_symlink(candidate)
        raw_text = candidate.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            errors.append(f"{label} file '{candidate.name}' must contain a JSON object.")
            return None
        if check_secrets:
            errors.extend(scan_for_secrets(raw_text, candidate.name))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        errors.append(f"Invalid {label} file '{candidate.name}': {exc}")
        return None
    return candidate


def inspect_plugin(plugin_dir: Path, toolkit_root: Path) -> dict[str, Any]:
    """Validate a canonical plugin directory and return resolved components."""
    errors: list[str] = []
    warnings: list[str] = []
    plugin_dir = plugin_dir.expanduser().resolve()
    toolkit_root = toolkit_root.expanduser().resolve()
    manifest_file = plugin_dir / "plugin.json"

    if not plugin_dir.is_dir():
        return {"valid": False, "errors": [f"Plugin directory does not exist: {plugin_dir}"], "warnings": []}
    if not manifest_file.is_file():
        return {"valid": False, "errors": [f"Missing required plugin.json in {plugin_dir}"], "warnings": []}

    try:
        ensure_no_symlink(plugin_dir)
        ensure_no_symlink(manifest_file)
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [f"Invalid plugin.json: {exc}"], "warnings": []}

    if not isinstance(manifest, dict):
        return {"valid": False, "errors": ["plugin.json root must be a JSON object."], "warnings": []}

    name = manifest.get("name") or plugin_dir.name
    if not isinstance(name, str) or not PLUGIN_NAME_RE.match(name):
        errors.append(f"Field 'name' ('{name}') must be lowercase kebab-case.")
    elif name != plugin_dir.name:
        errors.append(f"Field 'name' ('{name}') must match plugin directory name ('{plugin_dir.name}').")

    version = manifest.get("version")
    if version is not None and (not isinstance(version, str) or not SEMVER_RE.match(version)):
        errors.append(f"Field 'version' ('{version}') must follow semantic versioning (e.g. 1.0.0).")

    description = manifest.get("description")
    if description is None or not isinstance(description, str) or not description.strip():
        warnings.append("Missing recommended 'description' field in plugin.json.")

    raw_skills = manifest.get("skills", [])
    raw_rules = manifest.get("rules", [])
    if not isinstance(raw_skills, list):
        errors.append("Field 'skills' must be a list of toolkit selectors.")
        raw_skills = []
    if not isinstance(raw_rules, list):
        errors.append("Field 'rules' must be a list of toolkit selectors.")
        raw_rules = []

    skills = resolve_skill_entries(plugin_dir, toolkit_root, raw_skills, errors)
    rules = resolve_rule_entries(plugin_dir, toolkit_root, raw_rules, errors)
    for rule_path in rules:
        if has_always_on_trigger(rule_path):
            warnings.append(
                f"Rule '{rule_path.name}' uses 'trigger: always_on' (injects into every chat while a global plugin is enabled); prefer 'model_decision' or 'glob' unless truly universal."
            )
    mcp_file = resolve_optional_config_file(
        plugin_dir, manifest.get("mcp"), ("mcp.json", "mcp_config.json", ".mcp.json"), "mcp", errors, check_secrets=True
    )
    hooks_file = resolve_optional_config_file(
        plugin_dir, manifest.get("hooks"), ("hooks.json", "hooks/hooks.json"), "hooks", errors, check_secrets=True
    )

    has_agents = (plugin_dir / "agents").is_dir()
    has_sidecars = (plugin_dir / "sidecars").is_dir()
    has_themes = (plugin_dir / "themes").is_dir()
    _validate_manifest_presentation(manifest, plugin_dir, errors, warnings)
    _validate_component_pitfalls(skills, mcp_file, hooks_file, warnings)
    if not skills and not rules and mcp_file is None and hooks_file is None and not has_agents and not has_sidecars and not has_themes:
        warnings.append("Plugin declares no skills, rules, agents, sidecars, themes, MCP config, or hooks.")

    return {
        "valid": len(errors) == 0,
        "plugin_dir": str(plugin_dir),
        "name": name,
        "manifest": manifest,
        "skills": {k: str(v) for k, v in skills.items()},
        "rules": [str(p) for p in rules],
        "mcp_file": str(mcp_file) if mcp_file else None,
        "hooks_file": str(hooks_file) if hooks_file else None,
        "errors": errors,
        "warnings": warnings,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o644)


def _validate_manifest_presentation(
    manifest: dict[str, Any],
    plugin_dir: Path,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate optional presentation/Marketplace fields from Antigravity v1 plugin.json schema."""
    if "disabled" in manifest and not isinstance(manifest["disabled"], bool):
        errors.append("Field 'disabled' must be a boolean (true or false).")

    prompts = manifest.get("suggestedPrompts")
    if prompts is not None:
        if not isinstance(prompts, list) or not all(isinstance(p, str) and p.strip() for p in prompts):
            errors.append("Field 'suggestedPrompts' must be a list of non-empty strings.")
        elif len(prompts) > 3:
            errors.append(f"Field 'suggestedPrompts' supports at most 3 items (found {len(prompts)}).")

    display_name = manifest.get("displayName")
    if isinstance(display_name, str) and display_name.strip():
        dn = display_name.strip()
        if BRAND_PREFIX_RE.search(dn) or BRAND_SUFFIX_RE.search(dn):
            warnings.append(
                f"Field 'displayName' ('{dn}') should omit leading AI brand names (Antigravity/Gemini/Claude/Cursor) and trailing 'Plugin'/'MCP' suffixes."
            )

    logo = manifest.get("logo")
    if logo is not None:
        try:
            rel_logo = ensure_safe_relative(str(logo), "logo")
            logo_path = (plugin_dir / rel_logo).resolve()
            if not logo_path.is_relative_to(plugin_dir.resolve()):
                errors.append(f"Field 'logo' escapes plugin directory: '{logo}'.")
            elif not logo_path.is_file():
                errors.append(f"Field 'logo' file does not exist: '{logo}'.")
            elif logo_path.suffix.lower() not in ALLOWED_LOGO_EXTS:
                warnings.append(f"Field 'logo' extension '{logo_path.suffix}' should be one of {sorted(ALLOWED_LOGO_EXTS)}.")
        except ValueError as exc:
            errors.append(str(exc))

    for url_key in ("homepage", "repository"):
        url_val = manifest.get(url_key)
        if isinstance(url_val, str) and url_val.strip() and not url_val.strip().startswith("https://"):
            warnings.append(f"Field '{url_key}' should use an https:// URL for Marketplace publishing.")
    author = manifest.get("author")
    if isinstance(author, dict):
        author_url = author.get("url")
        if isinstance(author_url, str) and author_url.strip() and not author_url.strip().startswith("https://"):
            warnings.append("Field 'author.url' should use an https:// URL for Marketplace publishing.")


def _validate_component_pitfalls(
    skills: dict[str, Path],
    mcp_file: Path | None,
    hooks_file: Path | None,
    warnings: list[str],
) -> None:
    """Warn on documented Antigravity plugin pitfalls (body size, MCP variables/env, hook path vars)."""
    for skill_name, skill_dir in sorted(skills.items()):
        skill_md = skill_dir / "SKILL.md"
        try:
            raw = skill_md.read_text(encoding="utf-8")
        except OSError:
            continue
        match = SKILL_FM_RE.match(raw)
        body = match.group(1) or "" if match else raw
        body_bytes = len(body.encode("utf-8"))
        if body_bytes > PRELOADED_SKILL_BODY_LIMIT:
            warnings.append(
                f"Skill '{skill_name}' body exceeds Antigravity's {PRELOADED_SKILL_BODY_LIMIT}-byte preloaded limit ({body_bytes} bytes)."
            )

    if mcp_file is not None:
        try:
            mcp_data = json.loads(mcp_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            mcp_data = {}
        if isinstance(mcp_data, dict):
            if "variables" in mcp_data:
                warnings.append("MCP config declares 'variables' at root; place it inside mcpServers.<server>.variables instead.")
            servers = mcp_data.get("mcpServers", {})
            if isinstance(servers, dict):
                for srv_name, srv_cfg in servers.items():
                    env_map = srv_cfg.get("env") if isinstance(srv_cfg, dict) else None
                    if isinstance(env_map, dict):
                        for dup_var in ("PLUGIN_ROOT", "PLUGIN_DATA"):
                            if dup_var in env_map:
                                warnings.append(
                                    f"MCP server '{srv_name}' redundantly sets '{dup_var}' in env; Antigravity exports it automatically."
                                )

    if hooks_file is not None:
        try:
            hooks_raw = hooks_file.read_text(encoding="utf-8")
            hooks_parsed = json.loads(hooks_raw)
        except (OSError, json.JSONDecodeError):
            hooks_raw = ""
            hooks_parsed = {}
        schema_url = str(hooks_parsed.get("$schema", "")) if isinstance(hooks_parsed, dict) else ""
        is_portable_110 = "agent-plugins.org/schemas/1.1.0/hooks.schema.json" in schema_url
        if not is_portable_110 and ("${PLUGIN_ROOT}" in hooks_raw or "${PLUGIN_DATA}" in hooks_raw):
            warnings.append(
                "hooks.json references ${PLUGIN_ROOT} or ${PLUGIN_DATA}; native hooks execute with cwd=<plugin-root> and should use relative './scripts/...' paths."
            )


def copy_common_extras(plugin_dir: Path, output_dir: Path) -> None:
    """Copy non-compiled companion directories/files (agents, assets, scripts, sidecars, themes, docs, auth)."""
    for dir_name in ("agents", "assets", "scripts", "sidecars", "themes"):
        src = plugin_dir / dir_name
        if src.is_dir():
            copy_tree_physical(src, output_dir / dir_name)
    for file_name in ("README.md", "LICENSE", "auth.json"):
        src = plugin_dir / file_name
        if src.is_file():
            ensure_no_symlink(src)
            shutil.copy2(src, output_dir / file_name)


def normalize_globs_value(raw_items: list[str]) -> str:
    """Format a list of glob patterns into Antigravity's comma-separated string."""
    cleaned = [item.strip().strip('"').strip("'") for item in raw_items if item.strip().strip('"').strip("'")]
    escaped = ", ".join(cleaned).replace('"', '\\"')
    return f'globs: "{escaped}"'


def normalize_antigravity_rule_frontmatter(text: str) -> str:
    """Preserve rule YAML frontmatter while converting YAML globs arrays to comma-separated strings."""
    lines = text.splitlines(keepends=True)
    idx = 0
    while idx < len(lines) and lines[idx].strip() == "":
        idx += 1
    if idx >= len(lines) or lines[idx].strip() != "---":
        return text

    end_idx = idx + 1
    while end_idx < len(lines) and lines[end_idx].strip() != "---":
        end_idx += 1
    if end_idx >= len(lines):
        return text

    fm_lines = lines[idx + 1 : end_idx]
    normalized: list[str] = []
    pos = 0
    while pos < len(fm_lines):
        line = fm_lines[pos]
        stripped = line.strip()
        match = re.match(r"^globs\s*:\s*(.*)$", stripped)
        if not match:
            normalized.append(line)
            pos += 1
            continue

        rest = match.group(1).strip()
        if rest.startswith("[") and rest.endswith("]"):
            inner = rest[1:-1].strip()
            items = [part for part in inner.split(",")] if inner else []
            normalized.append(normalize_globs_value(items) + "\n")
            pos += 1
            continue
        if rest == "":
            items = []
            look = pos + 1
            while look < len(fm_lines):
                item_match = re.match(r"^\s*-\s+(.*)$", fm_lines[look])
                if not item_match:
                    break
                items.append(item_match.group(1))
                look += 1
            if items:
                normalized.append(normalize_globs_value(items) + "\n")
                pos = look
                continue
        normalized.append(line)
        pos += 1

    return "".join(lines[: idx + 1]) + "".join(normalized) + "".join(lines[end_idx:])


def emit_antigravity_rules(rule_paths: list[Path], rules_dir: Path) -> None:
    """Emit named rule files preserving YAML triggers instead of forcing always-on AGENTS.md."""
    used_names: set[str] = set()
    for rule_path in rule_paths:
        content = normalize_antigravity_rule_frontmatter(rule_path.read_text(encoding="utf-8"))
        if not content.strip():
            continue
        target_name = rule_path.name
        if target_name in used_names:
            scope_prefix = rule_path.parent.parent.name if rule_path.parent.name == "rules" else rule_path.parent.name
            target_name = f"{scope_prefix}-{rule_path.name}"
        # Keep distinct filenames if even prefixed names collide.
        counter = 2
        base_stem = Path(target_name).stem
        suffix = Path(target_name).suffix
        while target_name in used_names:
            target_name = f"{base_stem}-{counter}{suffix}"
            counter += 1
        used_names.add(target_name)
        rules_dir.mkdir(parents=True, exist_ok=True)
        (rules_dir / target_name).write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")


def emit_antigravity(info: dict[str, Any], output_dir: Path) -> str:
    manifest: dict[str, Any] = info["manifest"]
    clean_manifest = {k: manifest[k] for k in ANTIGRAVITY_MANIFEST_KEYS if k in manifest}
    clean_manifest["name"] = info["name"]
    write_json(output_dir / "plugin.json", clean_manifest)

    if info["rules"]:
        emit_antigravity_rules([Path(p) for p in info["rules"]], output_dir / "rules")

    if info["mcp_file"]:
        shutil.copy2(Path(info["mcp_file"]), output_dir / "mcp_config.json")
    if info["hooks_file"]:
        shutil.copy2(Path(info["hooks_file"]), output_dir / "hooks.json")

    return "Auto-discovered by Antigravity (refresh/restart if newly added; toggle in Plugins UI)."


def emit_claude(info: dict[str, Any], output_dir: Path) -> str:
    manifest: dict[str, Any] = info["manifest"]
    claude_manifest: dict[str, Any] = {
        "name": info["name"],
        "version": manifest.get("version", "1.0.0"),
        "description": manifest.get("description", ""),
    }
    for key in ("displayName", "author", "homepage", "repository", "license", "keywords"):
        if key in manifest:
            claude_manifest[key] = manifest[key]
    write_json(output_dir / ".claude-plugin" / "plugin.json", claude_manifest)

    if info["mcp_file"]:
        shutil.copy2(Path(info["mcp_file"]), output_dir / ".mcp.json")
    if info["hooks_file"]:
        hooks_out = output_dir / "hooks" / "hooks.json"
        hooks_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(info["hooks_file"]), hooks_out)

    return "Load in Claude Code via: claude --plugin-dir <emitted-path> (rules merged into CLAUDE.md envelope)."


def truncate_word_boundary(text: str, limit: int) -> str:
    """Truncate text cleanly on a word boundary when exceeding limit characters."""
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[: max(0, limit - 3)].rsplit(" ", 1)[0].rstrip(",;:-")
    return f"{cut}..." if cut else cleaned[:limit]


def emit_codex(info: dict[str, Any], output_dir: Path) -> str:
    manifest: dict[str, Any] = info["manifest"]
    codex_manifest: dict[str, Any] = {
        "name": info["name"],
        "version": manifest.get("version", "1.0.0"),
        "description": manifest.get("description", ""),
    }
    if "author" in manifest:
        codex_manifest["author"] = manifest["author"]
    if info["skills"]:
        codex_manifest["skills"] = "./skills/"
    if info["mcp_file"]:
        shutil.copy2(Path(info["mcp_file"]), output_dir / ".mcp.json")
        codex_manifest["mcpServers"] = "./.mcp.json"
    codex_manifest["interface"] = {
        "displayName": manifest.get("displayName", info["name"]),
        "shortDescription": truncate_word_boundary(str(manifest.get("description", "")), 120),
    }
    write_json(output_dir / ".codex-plugin" / "plugin.json", codex_manifest)

    return "Register <emitted-path> as a local Codex plugin root (.codex-plugin/plugin.json); rules merged into AGENTS.md envelope."


def compile_plugin(plugin_dir: Path, toolkit_root: Path, tool: str, output_dir: Path) -> dict[str, Any]:
    info = inspect_plugin(plugin_dir, toolkit_root)
    if not info["valid"]:
        return info

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(output_dir, 0o755)

    copy_common_extras(Path(info["plugin_dir"]), output_dir)
    skills_root = output_dir / "skills"
    if info["skills"]:
        skills_root.mkdir(parents=True, exist_ok=True)
        os.chmod(skills_root, 0o755)
    for skill_name, skill_src in sorted(info["skills"].items()):
        copy_tree_physical(Path(skill_src), skills_root / skill_name)

    if tool == "antigravity":
        hint = emit_antigravity(info, output_dir)
    elif tool == "claude":
        hint = emit_claude(info, output_dir)
    elif tool == "codex":
        hint = emit_codex(info, output_dir)
    else:
        raise ValueError(f"Unsupported plugin target tool: {tool}")

    return {
        "status": "compiled",
        "valid": True,
        "name": info["name"],
        "tool": tool,
        "output_dir": str(output_dir),
        "skills": sorted(info["skills"].keys()),
        "rules": info["rules"],
        "has_mcp": info["mcp_file"] is not None,
        "has_hooks": info["hooks_file"] is not None,
        "warnings": info["warnings"],
        "activation_hint": hint,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate and compile canonical ai-agent-toolkit plugins for Antigravity, Claude Code, and Codex."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    val_p = sub.add_parser("validate", help="Validate a canonical plugin directory.")
    val_p.add_argument("--plugin-dir", required=True)
    val_p.add_argument("--toolkit-root", required=True)

    cmp_p = sub.add_parser("compile", help="Compile a canonical plugin into a target tool layout.")
    cmp_p.add_argument("--plugin-dir", required=True)
    cmp_p.add_argument("--toolkit-root", required=True)
    cmp_p.add_argument("--tool", choices=SUPPORTED_TOOLS, required=True)
    cmp_p.add_argument("--output-dir", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.command == "validate":
        result = inspect_plugin(Path(args.plugin_dir), Path(args.toolkit_root))
        printable = {k: v for k, v in result.items() if k != "manifest"}
        print(json.dumps(printable, indent=2))
        return 0 if result["valid"] else 1

    result = compile_plugin(
        Path(args.plugin_dir),
        Path(args.toolkit_root),
        args.tool,
        Path(args.output_dir),
    )
    print(json.dumps(result, indent=2))
    if not result.get("valid", False):
        for err in result.get("errors", []):
            print(f"Error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
