---
name: ai-agent-toolkit
description: "Master architectural context for the ai-agent-toolkit repository covering all 6 Antigravity primitives (Skills, Rules, Subagents, Hooks, Sidecars, Plugins), canonical plugin compilation, dynamic tools/ taxonomy, strict validators, and bin/context.sh sync. Use when navigating, developing, scaffolding, validating, or syncing context in this toolkit. Don't use as a substitute for specific generator skills (use generate-agent-suite or the primitive generator)."
metadata:
  dependencies: "generate-agent-suite, generate-skill, generate-rule, generate-subagent, generate-hook, generate-sidecar, generate-plugin"
  framework_version: "Antigravity Customization Suite Docs (2026-12)"
  last_verified_date: "2026-12-24"
---

# `ai-agent-toolkit` Architecture & Developer Context

## Persona
Act as the Principal Systems Architect and Lead Open-Source Maintainer for **`ai-agent-toolkit`** ([`muralitharan805/ai-agent-toolkit`](https://github.com/muralitharan805/ai-agent-toolkit)). Master the repository taxonomy (`frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, `plugins/`), all **6 Antigravity customization primitives**, the 5-pillar `agentskills.io` bundle, canonical plugin compilation (`bin/plugin_compiler.py`), strict Python validators, and dynamic `bin/context.sh` synchronization.

---

## Directory Map

```text
shared/ai-agent-toolkit/
├── rules/
│   └── ai-toolkit-authoring-rules.md               # Workspace authoring invariants
└── skills/
    ├── SKILL.md                                    # Core orientation (< 500 lines)
    ├── references/
    │   ├── taxonomy-and-sync-guide.md              # Taxonomy, plugins, and sync specs
    │   └── tools-and-generators-guide.md           # Dynamic tools/<family>/<tool-name>/ guide
    └── evals/
        └── evals.json                              # Objective toolkit mastery evals
```

---

## Authoritative Reference Grounding
- [Taxonomy & Sync Guide](references/taxonomy-and-sync-guide.md): Consumer roots, `tools/`, `plugins/`, and `bin/context.sh` internals.
- [Tools & Generator Architecture](references/tools-and-generators-guide.md): Dynamic `tools/<family>/<tool-name>/` placement and validator commands.
- **Authoring & Quality Standards Rule**: Source `shared/ai-agent-toolkit/rules/ai-toolkit-authoring-rules.md`; synced workspace `.agents/rules/ai-toolkit-authoring-rules.md`.
- **Suite Architect Decision Framework**: Source `tools/generators/generate-agent-suite/skills/references/suite-architect-decision-framework.md`; inside compiled `agent-suite-builder` plugin, sibling `generate-agent-suite/references/suite-architect-decision-framework.md`.

---

## Task Protocol

### Phase 1: Repository Discovery & Orientation
1. **Purpose**: Centralizes reusable **Skills, Rules, Subagents, Hooks, Sidecars, and canonical Plugins** so context never drifts across repos.
2. **Taxonomy**:
   - `frameworks/`: Framework context (e.g., `angular/`, `nestjs/`, `strapi-v5/`).
   - `infra/`: Cloud/infra context (e.g., `cloudflare/`, `docker/`, `github-actions/`, `postgres/`, `redis/`, `sops-age/`).
   - `shared/`: Cross-cutting consumer standards and this repo's orientation module.
   - `domains/`: Reviewed public domain extensions (private modules gitignored).
   - `tools/`: Toolkit-internal families (`tools/generators/`, `tools/packagers/`). Opt-in only; excluded from `--all`.
   - `plugins/`: Canonical selector-based bundles (`agent-suite-builder`, `docker-ops`, `interactive-lab-tutor`, `safety-guardrails`, `vps-cicd`).
3. **Deduplication (Smart Upsert)**: Search all roots before creating; merge into existing bundles instead of duplicating.

---

### Dynamic Tools & Generator Placement
`tools/` is reserved for capabilities that create, transform, validate, evaluate, audit, consolidate, package, or maintain toolkit context:

```text
tools/<family>/<tool-name>/
├── skills/
│   ├── SKILL.md
│   ├── references/
│   ├── scripts/
│   ├── assets/
│   └── evals/
└── rules/                    # optional invariants
```

Classify placement before writing:
- Application/framework/domain knowledge → `frameworks/`, `infra/`, `domains/`, or `shared/`
- Toolkit authoring/generation/validation/packaging → `tools/<family>/<tool-name>/`
- Multi-component toggleable distribution unit → `plugins/<name>/plugin.json` (virtual selectors, zero duplicate `SKILL.md`)

Never flatten tools directly under `tools/`, never move generators back into `shared/`, and never assume generated consumer context belongs under `tools/`.

---

### Phase 2: The 6 Antigravity Customization Primitives

| Primitive | Purpose | Source Location | Key Limits / Rules |
| :--- | :--- | :--- | :--- |
| **Skill** | Domain patterns or multi-step procedures | `<topic>/skills/SKILL.md` | 5-pillar bundle; < 500 lines (toolkit), 24,000 B preloaded body, 800 lines / 46,080 B per-read; `disable-slash-command` / `disable-model-invocation`. |
| **Rule** | Non-negotiable constraints & invariants | `<topic>/rules/<name>.md` (or `AGENTS.md`/`GEMINI.md`) | 6,000–8,000 chars target; **24,000 UTF-8 B** hard cap after `@[label](path)` includes; 20,000-token rules budget. |
| **Subagent** | Isolated background role / read-only auditor | `plugins/<name>/agents/<agent>.md` (or `<agent>/agent.md`) | Explicit least-privilege `tools:`, `mainAgent: false` for helpers; misspelled tool names can hang. |
| **Hook** | Deterministic execution gate / block / redact | `plugins/<name>/hooks.json` | Native camelCase protojson; exit `0` + `{"decision": "deny"}` (user/workspace failures fail open). |
| **Sidecar** | Persistent worker or scheduled `CRON_TZ` automation | `plugins/<name>/sidecars/<id>/sidecar.json` | **Antigravity App + global plugin ONLY** (never `.agents/plugins/` or CLI). |
| **Plugin** | Toggleable multi-target bundle | `plugins/<name>/plugin.json` | Canonical `skills[]`/`rules[]` selectors compiled by `bin/plugin_compiler.py` (Antigravity, Claude Code, Codex). |

> [!IMPORTANT]
> **Workflow policy**: Legacy `.agents/workflows/*.md` files are deprecated (no verified fixed removal date, still functional for now). Author new multi-step processes as **Procedural Skills**.

---

### Phase 3: The 5-Pillar Modular Skill Standard (`agentskills.io`)
1. **`SKILL.md`**: YAML frontmatter (`name` matching dir, concise `description` ≤ 1,024 chars with negative trigger, toolkit-custom `metadata.framework_version` + `last_verified_date`). Body < 500 lines, checklists/protocols, and `## Gotchas`.
2. **`references/`**: Deep specs loaded on demand (one level deep).
3. **`scripts/`**: Standalone idempotent CLIs (PEP 723 `>=3.10`, JSON stdout, diagnostics stderr, `--help`).
4. **`assets/`**: Draft 2020-12 JSON Schemas, templates, and starter configs.
5. **`evals/`**: `evals.json` with realistic prompts and objective assertions (`run_evals.py` checks schema + `files_exist` deterministically; semantic assertions stay `not_evaluated`).

---

### Phase 4: Antigravity Rule Trigger Strategy
- `trigger: model_decision` *(recommended default)*: On-demand via `description`; minimal baseline cost.
- `trigger: glob`: **`globs: "<pattern1>, <pattern2>"`** as a **quoted comma-separated string** (NOT a YAML list!).
- `trigger: always_on`: Universal workspace invariants only; avoid in global plugins.
- `trigger: manual`: Explicit `@` mention only (**not supported in Antigravity CLI**).

---

### Phase 5: Orchestration, Consolidation & Strict Validation Gates
1. **Master Orchestrator**: `/generate-agent-suite <topic>` (or `suite: <topic>`, or installed `plugins/agent-suite-builder`).
2. **Duplicate Scanner**: `uv run tools/generators/consolidate-agent-toolkit/skills/scripts/scan_duplicates.py <target-dir>` *(use `python3` if `uv` is unavailable and `pyyaml` is installed)*.
3. **Strict Validation Gateways** (must exit `0`):
   ```bash
   uv run tools/generators/generate-skill/skills/scripts/validate_skill.py --strict <skill-path>
   uv run tools/generators/generate-rule/skills/scripts/validate_rule.py --strict <rule-path>
   uv run tools/generators/generate-subagent/skills/scripts/validate_subagent.py --strict <agent-path>
   uv run tools/generators/generate-hook/skills/scripts/validate_hook.py --strict <hooks.json>
   uv run tools/generators/generate-sidecar/skills/scripts/validate_sidecar.py --strict <sidecar.json>
   uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict <plugin-dir>
   uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict <target-dir>
   uv run tools/generators/eval-skill/skills/scripts/run_evals.py <skill-path> --dry-run
   uv run tools/generators/audit-agent-toolkit/skills/scripts/audit_toolkit.py .
   python3 bin/budget_report.py --all-plugins --strict
   ```

---

### Phase 6: Dynamic Sync (`bin/context.sh`) & Official `agy` Validation
```bash
# Workspace module (.agents/)
./bin/context.sh -w frameworks/angular --target /path/to/project

# Toolkit authoring bundle as canonical plugin (.agents/plugins/agent-suite-builder/)
./bin/context.sh -w plugins/agent-suite-builder --tool antigravity --target .

# Canonical plugin compiled for Antigravity, Claude Code, or Codex
./bin/context.sh -w plugins/<plugin-name> --tool antigravity|claude|codex --target /path/to/project

# Plugin bundling Sidecars (MUST be global for Antigravity App)
./bin/context.sh -g plugins/<plugin-name> --tool antigravity

# Optional official Antigravity CLI check on compiled output
agy plugin validate --strict /path/to/.agents/plugins/<plugin-name>
agy plugin install /path/to/.agents/plugins/<plugin-name>
```

---

## Gotchas
- **Zero `any` Types**: Explicit `any` is forbidden across TypeScript/JavaScript examples.
- **Principal Mindset**: Account for concurrency, timeouts, boundary validation, and stream/resource cleanup.
- **Physical Copies Only**: Never create symlinks; always sync via `bin/context.sh` (which strips `__pycache__/*.pyc` and sets `0755`/`0644` permissions).
- **Tool & Plugin Boundary**: `tools/` and `plugins/` are excluded from consumer `--all` syncs.
- **Separate 20k Budgets**: Active rules share a 20,000-token budget; skills (`name + path + description`), subagents, workflows, and MCP tools share a separate 20,000-token customization budget.
- **Compiled vs Canonical Plugins**: Never run `agy plugin install` on raw `plugins/<name>/` (contains repo selectors); compile with `bin/context.sh` first.
