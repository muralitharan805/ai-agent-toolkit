---
trigger: always_on
description: "Mandates ai-agent-toolkit taxonomy, 5-pillar skills, 6 Antigravity primitives, modern framework standards, accurate rule/skill budgets, and strict CLI validation gates."
framework_version: "Antigravity Customization Suite Docs (2026-12)"
last_verified_date: "2026-12-24"
---

# AI Agent Toolkit Authoring, Architecture & Quality Standards

## Description
Governs all authoring, scaffolding, refactoring, and synchronization in `ai-agent-toolkit` (`muralitharan805/ai-agent-toolkit`). Mandates deduplication, dynamic taxonomy, the 5-pillar `agentskills.io` bundle, all 6 Antigravity primitives, modern framework currency, accurate platform size limits, and strict automated validation gates.

## Constraints

### 1. Mandatory Deduplication & Smart Upsert
- Before creating any file, inspect `frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, and `plugins/` for overlap.
- When refactoring or deduplicating, run `uv run tools/generators/consolidate-agent-toolkit/skills/scripts/scan_duplicates.py <target-dir>`.
- If a related module exists, UPDATE and merge unique requirements instead of creating duplicates.

### 2. Dynamic Deep Domain Architecture & Tools Taxonomy
- **Consumer roots**: `frameworks/`, `infra/`, `shared/`, `domains/` (infinite-depth nesting ending in `skills/` or `rules/`).
- **Tools root**: `tools/<family>/<tool-name>/` (`generators/` is one dynamic family, not hardcoded). `tools/` MUST stay excluded from consumer `--all` syncs (opt-in selector only).
- **Plugins root**: `plugins/<name>/plugin.json` using canonical `skills[]` / `rules[]` selectors — NEVER copy-paste canonical `SKILL.md` files into plugins.
- **STRICTLY FORBIDDEN**:
  - Standalone `skills/` or `rules/` at repo top level.
  - Redundant nested topic dirs inside `skills/` (MUST be `.../skills/SKILL.md`, NOT `.../skills/<topic>/SKILL.md`).

### 3. The 6 Antigravity Primitives & 5-Pillar Skill Standard
- **Skill (`skills/SKILL.md`)**: YAML frontmatter (`name` kebab-case matching dir, concise `description` ≤ 1,024 chars with negative trigger, optional `disable-slash-command`/`disable-model-invocation` booleans, toolkit-custom `metadata.framework_version` + `metadata.last_verified_date`). Body < 500 lines (toolkit target), < 24,000 B preloaded body limit, < 800 lines / 46,080 B per-read ceiling, `## Gotchas` section. Supporting dirs: `references/`, `scripts/` (PEP 723 `>=3.10`, JSON stdout, diagnostics stderr, `--help`), `assets/` (JSON Schema **Draft 2020-12**), `evals/` (`evals.json`).
- **Rule (`rules/*.md`, `AGENTS.md`, `GEMINI.md`)**: Toolkit target **6,000–8,000 chars**; platform hard limit **24,000 UTF-8 bytes after expanding `@[label](path)` includes**; aggregate active rules budget **20,000 tokens** (separate from the 20,000-token skills/agents/MCP customization budget).
- **Subagent (`agents/<name>.md` or `<name>/agent.md`)**: Least-privilege explicit `tools:` allowlist, `mainAgent: false` for delegate-only helpers, no mutation tools on read-only auditors.
- **Hook (`hooks.json`)**: Native camelCase protojson; safety gates MUST exit `0` with `{"decision": "deny", "reason": "..."}` (user/workspace hooks fail open).
- **Sidecar (`sidecars/<id>/sidecar.json`)**: Antigravity App + global plugins ONLY (`~/.gemini/config/plugins/`), never workspace `.agents/plugins/` or CLI.
- **Plugin (`plugins/<name>/plugin.json`)**: Single toggleable deployment unit compiled via `bin/plugin_compiler.py` (`--all` never scans `plugins/`).

### 4. Rule Trigger Strategy
- `trigger: model_decision` *(default)*: Requires `description`; zero upfront body cost.
- `trigger: glob`: Requires **`globs: "<pattern1>, <pattern2>"`** as a **quoted comma-separated string** (NOT a YAML list!).
- `trigger: always_on`: Universal workspace invariants only; avoid in global plugins.
- `trigger: manual`: Explicit `@` mention only (not supported in Antigravity CLI).
- Invalid or camelCase triggers (`alwaysOn`, `modelDecision`) in `rules/*.md` are silently discarded by Antigravity.

### 5. Principal Architect Mindset & Modern Currency
- **No Tutorial-Ware**: Handle concurrency, timeouts, boundary validation, and cleanup (`takeUntilDestroyed()`, stream teardown).
- **Modern Stable Frameworks**: Angular v19+ standalone + Signals + `@if`/`@for` + Typed Forms + `inject()`; NestJS Clean Architecture + strict DTOs; Compose v2 + multi-stage BuildKit + non-root runtime + `pnpm`.
- **Zero Deprecated Patterns / Zero `any`**: No `NgModule`, `@Input`/`@Output` decorators, `BehaviorSubject` local state, untyped forms, or explicit `any`.

### 6. Workflows Policy & Repo-First Sync
- Legacy `.agents/workflows/*.md` files are deprecated (no verified fixed removal date, still functional for now); author all new multi-step tasks as **Procedural Skills**.
- Always author inside `ai-agent-toolkit` and sync via `bin/context.sh` (physical copies, zero symlinks, zero hardcoded destination paths). Use `-w` for `.agents/` and `-g --tool antigravity` for plugins containing Sidecars.

### 7. Mandatory Strict CLI Validation Gates
Run before finalizing any toolkit edit (must exit `0` with zero errors/warnings):
- `uv run tools/generators/generate-skill/skills/scripts/validate_skill.py --strict <skill-path>`
- `uv run tools/generators/generate-rule/skills/scripts/validate_rule.py --strict <rule-path>`
- `uv run tools/generators/generate-subagent/skills/scripts/validate_subagent.py --strict <agent-path>`
- `uv run tools/generators/generate-hook/skills/scripts/validate_hook.py --strict <hooks.json>`
- `uv run tools/generators/generate-sidecar/skills/scripts/validate_sidecar.py --strict <sidecar.json>`
- `uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict <plugin-dir>`
- `uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict <target-dir>`
- `uv run tools/generators/eval-skill/skills/scripts/run_evals.py <skill-path> --dry-run`
- `uv run tools/generators/audit-agent-toolkit/skills/scripts/audit_toolkit.py .`

## Examples

### Correct 5-Pillar Layout vs Forbidden Nesting
```text
# CORRECT
frameworks/angular/angular-enterprise-forms/
├── rules/angular-enterprise-forms-rules.md
└── skills/
    ├── SKILL.md
    ├── references/
    ├── scripts/
    ├── assets/
    └── evals/evals.json

# FORBIDDEN
frameworks/angular/angular-enterprise-forms/skills/angular-enterprise-forms/SKILL.md
```

### Correct Glob Rule Frontmatter
```yaml
---
trigger: glob
globs: "**/*.ts, **/*.tsx"
description: "TypeScript coding invariants."
framework_version: "TypeScript 5"
last_verified_date: "2026-12-24"
---
```
