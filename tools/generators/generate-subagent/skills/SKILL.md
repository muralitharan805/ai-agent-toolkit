---
name: generate-subagent
description: "Scaffolds and validates least-privilege custom Antigravity subagents (agents/<name>.md or agents/<name>/agent.md) with strict tool allowlists, clear role boundaries, and read-only auditor defaults. Triggered by 'subagent:', 'generate-subagent:', or '/generate-subagent'. Don't use for skills (use generate-skill), rules (use generate-rule), hooks (use generate-hook), or plugin manifests (use generate-plugin)."
compatibility: "Designed for Antigravity custom agents (workspace .agents/agents/, global ~/.gemini/config/agents/, or plugin agents/)."
metadata:
  dependencies: "generate-plugin, ai-agent-toolkit"
  framework_version: "Antigravity Custom Subagents Docs (2026-12)"
  last_verified_date: "2026-12-24"
---

# Generate Subagent (`generate-subagent`)

Creates focused, **least-privilege custom subagents (`agents/<name>.md` or `agents/<name>/agent.md`)** — separating reviewers/auditors (read-only tool allowlists) from builders/executors so agents cannot silently modify files or leak privileges.

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Confirm a custom subagent is needed (vs built-in `research`, `browser`, `image-generator`, `self`, or orchestrators `/boost`, `/swarm`, `/teamwork`, `/run-workflow`)
- [ ] Step 2: Define one clear role, delegation trigger, `mainAgent: false` / `subagent: true`, and a **minimal explicit `tools:` allowlist** (exact valid tool names — typos can hang the subagent!)
- [ ] Step 3: Scaffold `agents/<kebab-name>.md` (or `agents/<kebab-name>/agent.md`) from [assets/subagent.template.md](assets/subagent.template.md)
- [ ] Step 4: Write a concise, objective `# System Prompt` with explicit output contract and zero hallucination rules
- [ ] Step 5: Validate strictly with `scripts/validate_subagent.py --strict` (must exit `0`)
- [ ] Step 6: Place in the right scope — workspace `.agents/agents/`, global `~/.gemini/config/agents/`, plugin `plugins/<name>/agents/`, or register nested/external paths in `agents.json` / `personal_customization_dir`

---

## 2. References, Assets & Validator
- **Schema, Patterns, Discovery & Orchestrators:** [references/subagent-patterns-and-least-privilege.md](references/subagent-patterns-and-least-privilege.md)
- **Starter Subagent Template:** [assets/subagent.template.md](assets/subagent.template.md)
- **Subagent Validator CLI:** [scripts/validate_subagent.py](scripts/validate_subagent.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
uv run tools/generators/generate-subagent/skills/scripts/validate_subagent.py --strict plugins/<name>/agents/<agent>.md
```

---

## 3. Gotchas
- **Misspelled Tool Name Hang (Known Issue):** An unmapped or misspelled tool name in `tools:` (e.g., `readFile` instead of `read_file`) may cause the subagent process to **hang** at runtime. Always double-check exact tool names.
- **`excludeDefaultComponents: true` Drops `send_message`:** When `excludeDefaultComponents: true` is set, Antigravity omits default prompt sections and the auto-provisioned `send_message` tool. Explicitly include `send_message` in `tools:` if the subagent must reply to its parent.
- **Over-Privileged Auditors:** Giving a `security-auditor` or `pr-reviewer` subagent `write_file`, `edit_file`, or `run_command` defeats isolation. Omit mutation tools on read-only reviewers.
- **Default `mainAgent: true`:** On the platform, `mainAgent` defaults to `true`. Explicitly set `mainAgent: false` on delegate-only helpers so they don't clutter primary agent selection.
- **Name / Path Drift:** Lowercase kebab-case `name` MUST match `<name>.md` stem, or the parent `<name>/` directory when using `agents/<name>/agent.md`.
- **One-Level Scan Depth & Workspace Trust:** Antigravity scans `agents/` one level deep (use `agents.json` for nested paths). Workspace custom agents stay blocked in Restricted Mode in the Antigravity App until all project folders are trusted.
- **Nesting Depth Limit:** Maximum **10 levels** of subagents below the primary agent.
- **Isolation Keys Confirmed in Build Plugins:** `inheritMcp` and `inheritCustomizations` (default `true`) are documented in the official Antigravity Build Plugins guide; use `excludeDefaultComponents: true` for full prompt/tool isolation.
