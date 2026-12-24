---
name: generate-agent-suite
description: "Orchestrator skill that analyzes scenarios (English, Tamil, or Thanglish) and routes creation or updates across all 6 Antigravity primitives inside ai-agent-toolkit: Skills, Rules, Subagents, Hooks, Sidecars, and Plugins. Triggered by 'suite:', 'context:', or '/generate-agent-suite'. Don't use when asking directly for a single primitive only (use generate-skill, generate-rule, generate-subagent, generate-hook, generate-sidecar, or generate-plugin)."
compatibility: "Designed for ai-agent-toolkit source authoring and compiled plugin distribution (plugins/agent-suite-builder). Deploy targets via bin/context.sh."
metadata:
  dependencies: "generate-skill, generate-rule, generate-subagent, generate-hook, generate-sidecar, generate-plugin, eval-skill, consolidate-agent-toolkit, audit-agent-toolkit"
  framework_version: "Antigravity Customization Suite Docs (2026-12)"
  last_verified_date: "2026-12-24"
---

# Generate Agent Suite (`generate-agent-suite`)

## Persona
Act as a Principal AI Systems Architect. Analyze scenarios (English, Tamil, or Thanglish), discover existing toolkit context (`frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, `plugins/`), decide the minimal right combination across all **6 Antigravity primitives** (**Skills, Rules, Subagents, Hooks, Sidecars, Plugins**), delegate authoring to each specialized child engine, verify strictly with `verify_suite.py --strict`, and emit exact `bin/context.sh` deployment commands.

> [!IMPORTANT]
> **Repo-First Authoring Contract:** ALWAYS create or update generated artifacts inside the **`ai-agent-toolkit` source repository** — never write directly into a consumer project's `.agents/` directory. Deploy into target workspaces with `bin/context.sh -w` (**exception: Sidecars run ONLY in global Antigravity App plugins via `bin/context.sh -g plugins/<name> --tool antigravity`**).

> [!IMPORTANT]
> **Workflow policy:** Legacy `.agents/workflows/*.md` files are deprecated (no verified fixed removal date, still functional for now). Author all new multi-step tasks as **Procedural Skills**.

---

## Authoritative References, Assets & Child Engines
- **6-Primitive Decision Matrix & Taxonomy:** [references/suite-architect-decision-framework.md](references/suite-architect-decision-framework.md)
- **Procedural vs Domain Skills:** [references/procedural-vs-domain-selection.md](references/procedural-vs-domain-selection.md)
- **Prompting & Flipped Interaction Rules:** [references/master-prompt-engineer-spec.md](references/master-prompt-engineer-spec.md)
- **Analysis Envelope Asset:** [assets/suite-evaluation-output.txt](assets/suite-evaluation-output.txt)
- **Suite Manifest Schema (Draft 2020-12):** [assets/suite-manifest-schema.json](assets/suite-manifest-schema.json)
- **Real-World Blueprints:** [examples/suite-scenarios.md](examples/suite-scenarios.md)
- **Suite Verification Engine:** `scripts/verify_suite.py --strict <target-path>`
- **Quality Verification Suite:** [evals/evals.json](evals/evals.json)

### Delegated Child Generators & Supporting Tools
*(In source repo: `tools/generators/<name>/skills/SKILL.md`; inside compiled plugin: sibling `../<name>/SKILL.md`.)*
- **Skill Engine:** `generate-skill` (`validate_skill.py --strict`)
- **Rule Engine:** `generate-rule` (`validate_rule.py --strict`)
- **Subagent Engine:** `generate-subagent` (`validate_subagent.py --strict`)
- **Hook Engine:** `generate-hook` (`validate_hook.py --strict`)
- **Sidecar Engine:** `generate-sidecar` (`validate_sidecar.py --strict`)
- **Plugin Engine:** `generate-plugin` (`validate_plugin.py --strict`)
- **Supporting Lifecycle Tools:** `eval-skill` (`run_evals.py`), `consolidate-agent-toolkit` (`scan_duplicates.py`), `audit-agent-toolkit` (`audit_toolkit.py`)

If a sibling dependency is missing, report the missing skill and required sync command instead of assuming a relative link resolves.

---

## Task Protocol

```mermaid
graph TD
    A["User Prompt (EN / TA / Thanglish)"] --> B["Step 0: Flipped Interaction (if vague)"]
    B --> C["Step 1: Discovery & Smart Upsert (frameworks, infra, shared, domains, tools, plugins)"]
    C --> D["Step 2: 6-Primitive Architectural Routing"]
    D --> E1["generate-skill"]
    D --> E2["generate-rule"]
    D --> E3["generate-subagent"]
    D --> E4["generate-hook"]
    D --> E5["generate-sidecar (App + global only)"]
    D --> E6["generate-plugin (canonical selector bundle)"]
    E1 & E2 & E3 & E4 & E5 & E6 --> F["Step 3: Analysis Envelope + Repo-First Authoring"]
    F --> G["Step 4: verify_suite.py --strict"]
    G --> H["Step 5: bin/context.sh (-w workspace / -g sidecars)"]
```

### Step 0: Missing Information Protocol (Flipped Interaction)
If the prompt is overly vague or missing critical constraints, **stop** and ask 1–3 precise bulleted clarifying questions before discovering or generating files.

### Step 1: Discovery, Deduplication & Taxonomy Classification
Search `frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, and `plugins/` (and run `scan_duplicates.py <target-dir>` when refactoring or consolidating):
- **Related artifact exists:** Mark Action as **UPDATE** (merge cleanly, preserve unrelated content).
- **No match exists:** Mark Action as **CREATE** under the right root:
  - framework/app → `frameworks/`, infrastructure/platform → `infra/`, cross-project → `shared/`, domain/project → `domains/`, toolkit-internal tooling → `tools/<family>/<tool-name>/`, deployable multi-component bundle → `plugins/<name>/`.
- A generator living under `tools/` never implies generated consumer context belongs under `tools/`.

### Step 2: 6-Primitive Architectural Analysis
Evaluate each primitive independently (mark unused ones `SKIPPED` with a 1-sentence rationale):
1. **Skill (`generate-skill`)**: Domain Knowledge (Archetype A: APIs, patterns, `references/`, `Gotchas`) or Procedural Execution (Archetype B: checklists, scripts, rollback). Always place `SKILL.md` directly inside `skills/` (no redundant `skills/<name>/` nesting in toolkit source).
2. **Rule (`generate-rule`)**: Non-negotiable constraints, security invariants, glob guardrails (`model_decision`, `glob` with quoted comma-separated string, `always_on` only if truly universal, or `manual` noting CLI lacks `@` mentions). Avoid `always_on` inside global plugins.
3. **Subagent (`generate-subagent`)**: Isolated background worker or strictly read-only auditor (`plugins/<name>/agents/<agent>.md` or `<agent>/agent.md`). First confirm built-ins (`research`, `browser`, `image-generator`, `self`) or `/boost` / `/swarm` / `/teamwork` / `/run-workflow` aren't a better fit.
4. **Hook (`generate-hook`)**: Deterministic execution gate, block/deny, secret redaction, reminder injection, or stop check (`plugins/<name>/hooks.json`, exit `0` + camelCase protojson).
5. **Sidecar (`generate-sidecar`)**: Persistent background worker or scheduled `CRON_TZ` automation using `agentapi` (`plugins/<name>/sidecars/<id>/sidecar.json`). **Antigravity App + global plugin ONLY** (never runs in `.agents/plugins/` or CLI).
6. **Plugin (`generate-plugin`)**: Canonical selector-based bundle (`plugins/<name>/plugin.json` referencing `skills[]`/`rules[]` — zero duplicated `SKILL.md`!) when shipping multiple related components, agents, hooks, MCP configs, or sidecars as one toggleable unit.

### Step 3: Output Analysis Summary & Repo-First Authoring
Output the analysis envelope from [assets/suite-evaluation-output.txt](assets/suite-evaluation-output.txt) before authoring:

```text
=== AGENT SUITE ANALYSIS & DISCOVERY ===
Scenario: [Brief user request summary]
Repo Source Path: [e.g., frameworks/angular/<topic>, infra/docker/<topic>, plugins/<name>]
Action Plan:
  - Skill (Domain | Procedural): [CREATE/UPDATE `...` OR SKIPPED (rationale)]
  - Rule: [CREATE/UPDATE `...` OR SKIPPED (rationale)]
  - Subagent: [CREATE/UPDATE `...` OR SKIPPED (rationale)]
  - Hook: [CREATE/UPDATE `...` OR SKIPPED (rationale)]
  - Sidecar (App + global only): [CREATE/UPDATE `...` OR SKIPPED (rationale)]
  - Plugin (Canonical Selector): [CREATE/UPDATE `plugins/<name>/plugin.json` OR SKIPPED (rationale)]
  - Workflow: DEPRECATED (Routed into Procedural Skill)
Verification Command: uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict [repo-source-path]
Sync Command: [exact bin/context.sh -w ... OR -g ... for sidecars]
========================================
```

When writable access is available **and the user requested authoring**, read the relevant child generator `SKILL.md` and create/update the canonical files inside `ai-agent-toolkit`. Preserve existing unrelated work and never claim files exist or passed checks without evidence. If write access is unavailable, clearly say nothing was written and provide complete copy-pasteable files.

### Step 4: Strict Suite Verification
Run the unified verifier (works in source repo **and** inside a compiled plugin):
```bash
uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict [repo-source-path]
```
Pass `--toolkit-root /path/to/ai-agent-toolkit` when invoking from outside the toolkit repository and validating plugins.

### Step 5: `bin/context.sh` Deployment Commands
- **Skill / Rule module → target `.agents/`**:
  ```bash
  ./bin/context.sh -w [category]/[topic] --target /path/to/project
  ```
- **Plugin (with Subagents / Hooks / Skills / Rules) → target `.agents/plugins/<name>/`**:
  ```bash
  ./bin/context.sh -w plugins/<name> --tool antigravity --target /path/to/project
  ```
- **Plugin bundling a Sidecar → MUST deploy globally (Antigravity App only)**:
  ```bash
  ./bin/context.sh -g plugins/<name> --tool antigravity
  ```
- **Internal tooling (`tools/`) is opt-in only** (excluded from `--all`).

---

## Gotchas
- **Zero Workflows / Flat `skills/`:** Never create `.agents/workflows/*.md` or nested `[topic]/skills/[skill-name]/SKILL.md` inside `ai-agent-toolkit`.
- **Sidecar Deployment Trap:** Workspace plugins (`.agents/plugins/`) and Antigravity CLI never execute sidecars. Always emit `-g --tool antigravity` and warn about the disabled review-hold dialog when `arguments` or `agent_permissions` are declared.
- **No Duplicated `SKILL.md` Inside Plugins:** Reference existing skills/rules via `skills[]`/`rules[]` selectors in `plugins/<name>/plugin.json`.
- **Plugin Namespacing:** Skills loaded via a plugin are namespaced `<plugin>:<skill>`; MCP servers become `<plugin>_<server>`. Avoid `trigger: always_on` in global plugin rules.
- **Repo-First Only:** Never write generated files straight into a consumer repo's `.agents/` — author in `ai-agent-toolkit` and sync via `bin/context.sh`.
