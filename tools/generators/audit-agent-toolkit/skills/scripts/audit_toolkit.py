#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "pyyaml>=6.0",
# ]
# ///

"""
audit_toolkit.py
Whole-ecosystem health inspector and security auditor for ai-agent-toolkit.
Audits file line/character limits, frontmatter syntax, global parity, deprecated
workflows, and open-source domain isolation.
"""

import os
import sys
import re
import json
import argparse
from typing import Dict, List, Any, Tuple

HARD_RULE_BYTES = 24000  # Official per-rule limit including expanded @[...] references.
WARN_CHAR_LIMIT = 8000
MAX_SKILL_LINES = 500  # Toolkit authoring policy (warning; fails under --strict), not an Antigravity platform limit.
PER_READ_MAX_LINES = 800
PER_READ_MAX_BYTES = 46080
PRELOADED_BODY_MAX_BYTES = 24000
STANDALONE_RULE_NAMES = {"AGENTS.md", "GEMINI.md"}
FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n([\s\S]*))?$")
# Project-specific names are intentionally not published in the public toolkit.
# Set AI_AGENT_TOOLKIT_PRIVATE_TOKENS as a comma-separated local environment
# variable before running the optional domain-name isolation check.
PROPRIETARY_TOKENS = [
    token.strip().lower()
    for token in os.environ.get("AI_AGENT_TOOLKIT_PRIVATE_TOKENS", "").split(",")
    if token.strip()
]
VALID_TRIGGERS = {"model_decision", "glob", "always_on", "manual"}


def parse_arguments() -> argparse.Namespace:
    """Parse CLI arguments for ecosystem audit."""
    parser = argparse.ArgumentParser(
        description="Audit ai-agent-toolkit ecosystem for size limits, frontmatter, parity, and security.",
        epilog=(
            "Examples:\n"
            "  python3 scripts/audit_toolkit.py\n"
            "  python3 scripts/audit_toolkit.py --json\n"
            "  python3 scripts/audit_toolkit.py --strict\n"
            "  python3 scripts/audit_toolkit.py --check-global"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("repo_path", nargs="?", default=".", help="Path to ai-agent-toolkit root (default: current dir)")
    parser.add_argument("--json", action="store_true", help="Emit report as machine-readable JSON to stdout")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    parser.add_argument("--check-global", action="store_true", help="Audit ~/.gemini/ global context and parity")
    return parser.parse_args()


def parse_yaml_frontmatter(content: str) -> Tuple[Dict[str, Any], str, List[str]]:
    """Extract and parse YAML frontmatter and markdown body."""
    errors: List[str] = []
    frontmatter: Dict[str, Any] = {}

    if not content.startswith("---"):
        errors.append("Missing starting '---' YAML frontmatter delimiter.")
        return frontmatter, content, errors

    match = FRONTMATTER_RE.match(content)
    if not match:
        errors.append("Unclosed '---' YAML frontmatter delimiter.")
        return frontmatter, content, errors

    body = match.group(2) or ""
    try:
        import yaml
        parsed = yaml.safe_load(match.group(1))
        if isinstance(parsed, dict):
            frontmatter = parsed
        else:
            errors.append("YAML frontmatter must be a dictionary.")
    except Exception as err:
        errors.append(f"YAML parsing error: {err}")

    return frontmatter, body, errors


def audit_skills(repo_root: str) -> Tuple[List[Dict[str, Any]], int, int]:
    """Audit all skills in the repository for size and frontmatter rules."""
    skill_results: List[Dict[str, Any]] = []
    passed = 0
    failed = 0

    for root, dirs, files in os.walk(repo_root):
        if "examples" in root.split(os.sep):
            continue
        if "SKILL.md" in files:
            skill_path = os.path.join(root, "SKILL.md")
            rel_dir = os.path.relpath(root, repo_root)
            dir_name = os.path.basename(root)
            if dir_name == "skills":
                dir_name = os.path.basename(os.path.dirname(root))

            errors: List[str] = []
            warnings: List[str] = []

            with open(skill_path, "r", encoding="utf-8") as f:
                content = f.read()
                lines = content.splitlines()

            line_count = len(lines)
            file_bytes = len(content.encode("utf-8"))
            if line_count > MAX_SKILL_LINES:
                warnings.append(
                    f"Exceeds toolkit {MAX_SKILL_LINES}-line guideline ({line_count} lines)."
                )
            if line_count > PER_READ_MAX_LINES or file_bytes > PER_READ_MAX_BYTES:
                warnings.append(
                    f"Exceeds Antigravity per-read ceiling ({PER_READ_MAX_LINES} lines / {PER_READ_MAX_BYTES} bytes)."
                )

            fm, body, fm_errors = parse_yaml_frontmatter(content)
            body_bytes = len(body.encode("utf-8"))
            if body_bytes > PRELOADED_BODY_MAX_BYTES:
                warnings.append(
                    f"Body exceeds Antigravity preloaded {PRELOADED_BODY_MAX_BYTES}-byte limit ({body_bytes} bytes)."
                )
            errors.extend(fm_errors)

            name = fm.get("name")
            desc = fm.get("description")

            if not name:
                errors.append("Missing required frontmatter 'name'.")
            elif name != dir_name:
                errors.append(f"Frontmatter name '{name}' does not match directory '{dir_name}'.")

            if not desc:
                errors.append("Missing required frontmatter 'description'.")

            is_valid = len(errors) == 0
            if is_valid:
                passed += 1
            else:
                failed += 1

            skill_results.append({
                "directory": rel_dir,
                "valid": is_valid,
                "line_count": line_count,
                "errors": errors,
                "warnings": warnings,
            })

    return skill_results, passed, failed


def audit_rules(repo_root: str) -> Tuple[List[Dict[str, Any]], int, int]:
    """Audit all rule files for character budget and triggers."""
    rule_results: List[Dict[str, Any]] = []
    passed = 0
    failed = 0

    for root, dirs, files in os.walk(repo_root):
        parts = root.split(os.sep)
        if any(p in parts for p in ["evals", "references", "examples", "assets", "scripts"]):
            continue

        for file_name in files:
            if file_name.endswith(".md") and "rules" in parts:
                rule_path = os.path.join(root, file_name)
                rel_path = os.path.relpath(rule_path, repo_root)

                errors: List[str] = []
                warnings: List[str] = []

                with open(rule_path, "r", encoding="utf-8") as f:
                    content = f.read()

                char_count = len(content)
                byte_count = len(content.encode("utf-8"))
                if byte_count > HARD_RULE_BYTES:
                    errors.append(f"Exceeds Antigravity rule limit of {HARD_RULE_BYTES} bytes ({byte_count} UTF-8 bytes).")
                if char_count > WARN_CHAR_LIMIT:
                    warnings.append(f"Exceeds toolkit recommended {WARN_CHAR_LIMIT}-character budget ({char_count} chars).")
                if re.search(r"@\[[^\]]+\]\([^)]+\)", content):
                    warnings.append("Inline @[...] includes are present; their expanded size is not checked.")

                is_standalone = file_name in STANDALONE_RULE_NAMES
                rules_idx = len(parts) - 1 - parts[::-1].index("rules")
                if (len(parts) - 1) > rules_idx:
                    warnings.append(
                        "Nested rule inside subdirectory under 'rules/'; Antigravity ignores nested rules unless listed in rules.json."
                    )

                fm, _body, fm_errors = parse_yaml_frontmatter(content)
                if is_standalone and not content.startswith("---"):
                    trigger = "always_on"
                elif is_standalone and fm_errors:
                    warnings.extend(fm_errors)
                    trigger = "always_on"
                else:
                    errors.extend(fm_errors)
                    trigger = fm.get("trigger")
                    if not trigger:
                        errors.append("Missing required frontmatter 'trigger'.")
                    elif trigger not in VALID_TRIGGERS:
                        errors.append(f"Invalid trigger '{trigger}'. Must be one of: {VALID_TRIGGERS}.")
                    elif trigger == "glob":
                        globs = fm.get("globs", fm.get("glob"))
                        if not isinstance(globs, str) or not all(piece.strip() for piece in globs.split(",")):
                            errors.append("Glob triggers require 'globs' or 'glob' as a non-empty comma-separated string.")

                if not is_standalone and not fm.get("description"):
                    if trigger == "model_decision":
                        errors.append("Missing description required by model_decision rules.")
                    else:
                        warnings.append("Description is recommended for all Antigravity rules.")

                is_valid = len(errors) == 0
                if is_valid:
                    passed += 1
                else:
                    failed += 1

                rule_results.append({
                    "file": rel_path,
                    "valid": is_valid,
                    "char_count": char_count,
                    "trigger": trigger,
                    "errors": errors,
                    "warnings": warnings,
                })

    return rule_results, passed, failed


def audit_deprecated_workflows(repo_root: str) -> List[str]:
    """Flag any deprecated workflow files remaining in the repository."""
    deprecated: List[str] = []
    for root, dirs, files in os.walk(repo_root):
        parts = root.split(os.sep)
        if "workflows" in parts:
            for f in files:
                if f.endswith(".md"):
                    deprecated.append(os.path.relpath(os.path.join(root, f), repo_root))
    return deprecated


def audit_domain_security_isolation(repo_root: str) -> Tuple[bool, List[str]]:
    """Scan public folders for accidental leakage of private domain tokens."""
    leaks: List[str] = []
    public_dirs = ["frameworks", "infra", "shared"]

    for pub in public_dirs:
        pub_path = os.path.join(repo_root, pub)
        if not os.path.exists(pub_path):
            continue

        for root, dirs, files in os.walk(pub_path):
            parts = root.split(os.sep)
            if "audit-agent-toolkit" in parts:
                continue
            for file_name in files:
                if file_name in [
                    "README.md",
                    "audit_toolkit.py",
                    "audit-criteria-and-token-budgets.md",
                    "taxonomy-and-sync-guide.md",
                    "suite-architect-decision-framework.md",
                    "suite-evaluation-output.txt",
                ]:
                    continue
                file_path = os.path.join(root, file_name)
                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        text = f.read().lower()
                    for token in PROPRIETARY_TOKENS:
                        if token in text:
                            rel_file = os.path.relpath(file_path, repo_root)
                            leaks.append(f"Proprietary token '{token}' detected in public file: {rel_file}")
                except Exception:
                    pass

    return len(leaks) == 0, leaks


def audit_global_parity(repo_root: str) -> Dict[str, Any]:
    """Audit ~/.gemini/ configuration and parity."""
    home_dir = os.path.expanduser("~")
    gemini_dir = os.path.join(home_dir, ".gemini")
    gemini_md = os.path.join(gemini_dir, "GEMINI.md")

    report: Dict[str, Any] = {
        "gemini_dir_exists": os.path.isdir(gemini_dir),
        "gemini_md_exists": os.path.isfile(gemini_md),
        "gemini_md_char_count": 0,
        "gemini_md_byte_count": 0,
        "gemini_md_valid": True,
        "warnings": [],
        "errors": []
    }

    if report["gemini_md_exists"]:
        with open(gemini_md, "r", encoding="utf-8") as f:
            content = f.read()
        report["gemini_md_char_count"] = len(content)
        report["gemini_md_byte_count"] = len(content.encode("utf-8"))
        if report["gemini_md_byte_count"] > HARD_RULE_BYTES:
            report["gemini_md_valid"] = False
            report["errors"].append(
                f"~/.gemini/GEMINI.md exceeds {HARD_RULE_BYTES}-byte Antigravity rule limit "
                f"({report['gemini_md_byte_count']} UTF-8 bytes)."
            )

    return report


def main() -> int:
    """Execute ecosystem audit and display results."""
    args = parse_arguments()
    repo_root = os.path.abspath(args.repo_path)

    if not os.path.isdir(repo_root):
        sys.stderr.write(f"Error: Target path '{args.repo_path}' is not a directory.\n")
        return 1

    skills, skills_passed, skills_failed = audit_skills(repo_root)
    rules, rules_passed, rules_failed = audit_rules(repo_root)
    deprecated_workflows = audit_deprecated_workflows(repo_root)
    domain_clean, domain_leaks = audit_domain_security_isolation(repo_root)
    global_report = audit_global_parity(repo_root) if args.check_global else None

    total_checks = len(skills) + len(rules) + (1 if domain_clean else 0)
    passed_checks = skills_passed + rules_passed + (1 if domain_clean else 0)
    score = 100 if total_checks == 0 else round((passed_checks / (total_checks + len(deprecated_workflows))) * 100)

    # --check-global is a file-size check, not a complete parity or token-budget audit.
    global_ok = global_report is None or global_report["gemini_md_valid"]
    strict_warnings = sum(len(s["warnings"]) for s in skills) + sum(len(r["warnings"]) for r in rules)
    strict_warnings += len(deprecated_workflows)
    if global_report is not None:
        strict_warnings += len(global_report["warnings"])
    is_overall_pass = (
        skills_failed == 0
        and rules_failed == 0
        and domain_clean
        and global_ok
        and (not args.strict or strict_warnings == 0)
    )

    report_data = {
        "repository": repo_root,
        "score_percent": score,
        "overall_pass": is_overall_pass,
        "strict_warning_count": strict_warnings,
        "global_parity_verified": False,  # Global file size only; no hash/ownership reconciliation.
        "summary": {
            "total_skills": len(skills),
            "passed_skills": skills_passed,
            "failed_skills": skills_failed,
            "total_rules": len(rules),
            "passed_rules": rules_passed,
            "failed_rules": rules_failed,
            "deprecated_workflows_count": len(deprecated_workflows),
            "domain_security_clean": domain_clean,
            "domain_keyword_filter_configured": bool(PROPRIETARY_TOKENS),
        },
        "skills": skills,
        "rules": rules,
        "deprecated_workflows": deprecated_workflows,
        "domain_leaks": domain_leaks,
        "global_report": global_report,
    }

    if args.json:
        sys.stdout.write(json.dumps(report_data, indent=2) + "\n")
    else:
        score_emoji = "🟢" if score >= 90 else ("🟡" if score >= 75 else "🔴")
        print("\n" + "=" * 56)
        print("🛡️  AI AGENT TOOLKIT ECOSYSTEM HEALTH AUDIT")
        print("=" * 56)
        print(f"Repository Root    : {repo_root}")
        print(f"Overall Health     : {score}% {score_emoji}")
        print(f"Status             : {'✅ PASS' if is_overall_pass else '❌ NEEDS ATTENTION'}")
        print("-" * 56)
        print(f"📦 Skills Audited  : {skills_passed}/{len(skills)} Passed")
        print(f"📜 Rules Audited   : {rules_passed}/{len(rules)} Passed")
        print(f"⚠️  Deprecated WFs : {len(deprecated_workflows)} Found")
        domain_status = ("NOT CONFIGURED" if not PROPRIETARY_TOKENS else ("✅ CLEAN" if domain_clean else "❌ LEAK DETECTED"))
        print(f"🔒 Domain Keyword Scan: {domain_status}")

        if skills_failed > 0:
            print("\n❌ Failed Skills:")
            for s in skills:
                if not s["valid"]:
                    print(f"  - {s['directory']}: {', '.join(s['errors'])}")

        if rules_failed > 0:
            print("\n❌ Failed Rules:")
            for r in rules:
                if not r["valid"]:
                    print(f"  - {r['file']}: {', '.join(r['errors'])}")

        if deprecated_workflows:
            print("\n⚠️  Deprecated Workflows (Migrate to Procedural Skills):")
            for dw in deprecated_workflows:
                print(f"  - {dw}")

        if domain_leaks:
            print("\n🚨 Open-Source Domain Leaks:")
            for leak in domain_leaks:
                print(f"  - {leak}")

        if args.strict and strict_warnings:
            print(f"\n⚠️ Strict mode: {strict_warnings} warning(s) treated as failures.")
        if global_report and global_report.get("errors"):
            print("\n🌐 Global Rule Errors:")
            for err in global_report["errors"]:
                print(f"  - {err}")

        print("=" * 56 + "\n")

    return 0 if is_overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
