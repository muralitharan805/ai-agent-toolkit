---
name: generate-subagent
description: "Scaffolds and validates least-privilege custom Antigravity subagents (agents/<name>.md) with strict tool allowlists, clear role boundaries, and read-only auditor defaults. Triggered by 'subagent:', 'generate-subagent:', or '/generate-subagent'."
compatibility: "Designed for Antigravity plugin agents/<name>.md definitions and cross-agent Markdown agent specs."
metadata:
  dependencies: "generate-plugin, ai-agent-toolkit"
  framework_version: "Antigravity Custom Subagents v1"
  last_verified_date: "2026-12-23"
---

# Generate Subagent (`generate-subagent`)

Creates focused, **least-privilege custom subagents (`agents/<name>.md`)** — separating reviewers/auditors (read-only tool allowlists) from builders/executors so agents cannot silently modify files or leak privileges.

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Define one clear role, delegation trigger, and **minimal `tools:` allowlist** (default read-only for reviewers/auditors)
- [ ] Step 2: Scaffold `agents/<kebab-name>.md` from [assets/subagent.template.md](assets/subagent.template.md)
- [ ] Step 3: Write a concise, objective `# System Prompt` with explicit output contract and zero hallucination rules
- [ ] Step 4: Validate with `scripts/validate_subagent.py` (must exit `0`)
- [ ] Step 5: Ship inside a canonical plugin (`plugins/<name>/agents/<kebab-name>.md`) and verify compilation

---

## 2. References, Assets & Validator
- **Least-Privilege Patterns & Tool Allowlists:** [references/subagent-patterns-and-least-privilege.md](references/subagent-patterns-and-least-privilege.md)
- **Starter Subagent Template:** [assets/subagent.template.md](assets/subagent.template.md)
- **Subagent Validator CLI:** [scripts/validate_subagent.py](scripts/validate_subagent.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
python3 tools/generators/generate-subagent/skills/scripts/validate_subagent.py plugins/<name>/agents/<agent>.md
```

---

## 3. Gotchas
- **Over-Privileged Auditors:** Giving a `security-auditor` or `pr-reviewer` subagent `write_file`, `edit_file`, or `run_command` defeats isolation. Omit mutation tools on read-only reviewers.
- **Name / Filename Drift:** Frontmatter `name` MUST be lowercase kebab-case matching `<name>.md` exactly.
- **Ambient MCP Leakage:** Set `inheritMcp: false` on pure code-review/audit subagents that do not need external MCP write tools.
