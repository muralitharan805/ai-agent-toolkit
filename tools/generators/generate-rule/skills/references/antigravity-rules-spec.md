# Antigravity Rules Specification & Architecture Guide

> Verified against official Antigravity Rules and Customization Discovery docs on 2026-12-24 (`https://antigravity.google/docs/rules`, `https://antigravity.google/docs/customization-discovery`). Platform requirements are distinguished below from toolkit authoring conventions.

## 1. Overview & Purpose
In Google Antigravity, **Rules** are persistent instructions, coding standards, and architectural constraints injected into the agent's context. Write a **rule** for *constraints and invariants* and a **skill** for *multi-step workflows*.

Rules are **cumulative** (never replacement-based): Antigravity combines every discovered rule across scopes and enabled plugins.

---

## 2. Where Rules Are Stored

### Directory-Scoped (Workspace + Parent Walk)
Antigravity checks the workspace folder and each parent folder up to the repository root (`.git` or non-colocated `.jj`), never descending into subfolders below the workspace folder:
- `<dir>/AGENTS.md` or `<dir>/GEMINI.md`
- `<dir>/.agents/AGENTS.md` or `<dir>/.agents/GEMINI.md`
- `<dir>/.agents/rules/*.md` *(and legacy `<dir>/.agent/rules/*.md`; `_agents/` and `_agent/` aliases also recognized)*

### Global Rules
- **Standalone global files** (no frontmatter needed, always active): `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/AGENTS.md`, or `~/.gemini/config/GEMINI.md` *(IDE & extensions list `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, and `~/.gemini/config/rules/*.md`)*.
- **Modular global rules** (YAML frontmatter required): `~/.gemini/config/rules/*.md`.

### Plugin & Remote Rules
- **Antigravity CLI plugins**: `~/.gemini/config/plugins/<plugin-folder>/rules/` auto-activates when the plugin is enabled.
- **Remote Agents**: `AGENTS.md` and `GEMINI.md` in attached GitHub repositories and persistent remote `~/.gemini` load automatically.

> [!CAUTION]
> **Flat directory scanning**: Antigravity scans only immediate `.md` children inside `rules/`. Nested files (e.g., `.agents/rules/frontend/react.md`) are silently skipped unless registered in `.agents/rules.json`.

---

## 3. YAML Frontmatter & File Type Differences

1. **`AGENTS.md` and `GEMINI.md`**: Do **not** require frontmatter (always active as `always_on`). Optional frontmatter supports `description` (or `summary` as fallback) for display and demotion fallback under the 20,000-token budget. Missing or malformed frontmatter **fails open** without modifying content.
2. **Modular `.md` files inside `rules/`**: **MUST** begin with YAML frontmatter declaring a valid `trigger`. Missing frontmatter or invalid/camelCase triggers (e.g., `alwaysOn`, `modelDecision`) cause Antigravity to **silently discard** the rule.

```yaml
---
trigger: model_decision       # Required: always_on | model_decision | glob | manual
description: "..."            # Required for model_decision; recommended for all rules
globs: "*.ts, *.tsx"          # Required for glob (singular `glob:` also accepted)
---
```

| Field | Scope | Required | Description |
| :--- | :--- | :--- | :--- |
| `trigger` | Platform | **Yes** (`rules/*.md`) | One of `model_decision`, `always_on`, `glob`, `manual` (exact snake_case). |
| `description` | Platform | **Yes** (`model_decision`) | Concise trigger summary (toolkit recommends 10–1,024 chars). Also used as fallback pointer if demoted. |
| `summary` | Platform | No (`AGENTS.md`/`GEMINI.md`) | Fallback summary field when `description` is omitted on standalone `AGENTS.md`/`GEMINI.md`. |
| `globs` / `glob` | Platform | **Yes** (`glob`) | Quoted comma-separated string (e.g., `"*.py, *_test.py"`). YAML arrays are not the documented format. Quote patterns starting with `*`. |
| `framework_version` | Toolkit-custom | Recommended | Prevents context drift inside `ai-agent-toolkit`. |
| `last_verified_date` | Toolkit-custom | Recommended | ISO `YYYY-MM-DD` date alerting maintainers to stale rules. |

---

## 4. Activation Modes

1. **`model_decision`** *(Recommended default)*: Injects only path + `description` upfront; reads full rule on demand when relevant.
2. **`glob`**: Activates when interacting with files matching any comma-separated pattern in `globs`.
3. **`always_on`**: Full text injected every turn. Reserve strictly for universal invariants; prefer standalone `AGENTS.md` / `GEMINI.md` when frontmatter isn't needed. Avoid `always_on` in global plugins.
4. **`manual`**: Loaded only when explicitly `@`-mentioned (release checklists, audit rubrics). **Note: Antigravity CLI does NOT support `@` rule mentions.**

---

## 5. File Includes (`@[label](path)` vs `@filename`)

Inside any rule (`AGENTS.md`, `GEMINI.md`, or `.agents/rules/*.md`):
- **`@[label](path)`** *(inlines contents)*: Resolves relative to the rule file (`~/` expands to home dir), strips any YAML frontmatter from the target, and splices the Markdown body **before** prompt evaluation and the 24,000-byte size check.
- **`@filename`** *(path reference only)*: Does **not** inline; resolves relative/workspace/absolute path and rewrites it to canonical `@/workspace/path`.

```markdown
@[API Design Standards](../docs/api-standards.md)
When updating models, inspect @src/db/schema.ts first.
```

---

## 6. Sharing Rules (`rules.json` & Personal Repo Folders)

Use `.agents/rules.json` (project) or `~/.gemini/config/rules.json` (global) to load rules outside `rules/` or nested deeper than one level while preserving YAML frontmatter and triggers:

```json
{
  "inherits": [{ "path": "../shared-config/.agents/rules.json" }],
  "entries": [
    { "path": "../shared-rules", "exclude": ["deprecated_rules.md"] },
    { "path": ".agents/rules", "include_only": ["frontend/react.md"] }
  ]
}
```
- Directory entries still scan **one level deep** — use `include_only` for nested files.
- `~` / `~/` (`~\` on Windows) expand; wildcards are **not supported**.
- Shared repos can also set `"personal_customization_dir": "people/{user}"` in `.gemini/config.json` at repo root.

---

## 7. Size Limits, Token Budgets & Splitting

1. **Toolkit authoring target**: Keep modular rules near **6,000–8,000 characters**; split above 8,000 characters.
2. **24 KB (`24,000` bytes) per-file limit**: Truncates any single rule exceeding 24,000 UTF-8 bytes **after** expanding `@[label](path)` includes.
3. **20,000-token aggregate rules budget**: Shared across active global and `always_on` rules (separate from the 20,000-token skills/agents/MCP customization budget). When exceeded, Antigravity demotes largest rules to lightweight pointers (`- <path>: <description>`).

### How to Split Oversized Rules
1. **Split by Subdomain**: Separate file-pattern rules (`trigger: glob`) from conceptual guides (`trigger: model_decision`).
2. **Extract Procedures to Skills**: Move multi-step commands and checklists into `skills/SKILL.md`.
3. **Trim Commentary**: Keep crisp `MUST` / `MUST NOT` invariants and minimal high-signal examples.

---

## 8. Canonical Rule Structure

```markdown
---
description: "[Concise summary of rule scope]"
trigger: model_decision
framework_version: "[Target framework/tool version]"
last_verified_date: "2026-12-24"
---

# [Title]

## Description
[Clear context and scope.]

## Constraints
### 1. [Category]
- Explicit MUST requirement.
- Explicit MUST NOT / FORBIDDEN anti-pattern.

## Examples
### Correct Implementation
```typescript
// Strict typed compliant snippet (zero any)
```

### Incorrect Implementation (FORBIDDEN)
```typescript
// Anti-pattern snippet clearly marked as prohibited
```
```

---

## 9. Inspection by Surface
- **Antigravity App**: **Plugins → Installed → Skills & Rules** (filter **Rules**); or **Settings → Projects → Customizations**.
- **Antigravity CLI**: Loaded automatically during prompt expansion (no `@` rule mentions for `manual`).
- **Antigravity IDE & extensions**: **… → Customizations → Rules** (`+ Global` / `+ Workspace`).

---

## 10. Authoring Gotchas
1. **Never use generic placeholders**: Avoid `foo`/`bar` pseudo-code; use realistic domain entities.
2. **Quote glob patterns**: Wrap patterns starting with `*` (`"**/*.ts"`) to prevent YAML alias anchor errors.
3. **Pair prohibitions with positive alternatives**: Specify what MUST be done instead.
4. **Enforce Clean Code**: Zero `any` types in TypeScript/JavaScript examples.
