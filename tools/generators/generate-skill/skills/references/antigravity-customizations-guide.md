# Antigravity Customizations & Discovery Guide

> Verified against official Antigravity Customization Discovery and Agent Skills docs on 2026-12-24 (`https://antigravity.google/docs/customization-discovery`, `https://antigravity.google/docs/skills`, `https://antigravity.google/docs/rules`, `https://antigravity.google/docs/migration/workflows-to-skills`).

Authoring and discovery specifications for Rules, Skills, Custom Agents, Plugins, Hooks, and MCP Servers across Antigravity App, CLI, IDE, and IDE extensions.

---

## 1. Customization Scopes & Directory Layout

Antigravity reads customizations from two scopes:

| Scope | Location | Notes |
| :--- | :--- | :--- |
| **Workspace** | `<workspace-root>/.agents/`, plus `AGENTS.md` and `GEMINI.md` | Shared via VCS. Legacy aliases `.agent/`, `_agents/`, `_agent/` still recognized; use `.agents/` for new projects. |
| **Personal (Global)** | `~/.gemini/config/`, plus `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, and `~/.agents/skills/` | Applies across projects in App & CLI. On Windows, `~` is `%USERPROFILE%`. |

Layout inside `.agents/` or `~/.gemini/config/`:

| Customization | Path inside `.agents/` or `~/.gemini/config/` |
| :--- | :--- |
| Rules | `rules/*.md`, `AGENTS.md`, `GEMINI.md` |
| Skills | `skills/<name>/SKILL.md` or `skills/<package>/<version>/SKILL.md` |
| Custom agents | `agents/<name>.md` or `agents/<name>/agent.md` |
| Plugins | `plugins/<plugin-folder>/` |
| Hooks | `hooks.json` |
| MCP servers | `mcp_config.json` |

### Surface-Specific Skill Locations
- **App & CLI**: `~/.gemini/config/skills/` (takes precedence over cross-tool `~/.agents/skills/`).
- **CLI-only**: `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` (not read by App; take highest priority and are NOT hidden by manifest `exclude` lists).
- **Standalone IDE**: `~/.gemini/config/skills/` (legacy `~/.gemini/antigravity/skills/` still supported).
- **Remote Agents**: Repository `.agents/skills/` (in attached GitHub repos) and uploaded personal skills only; local-only skills do not load remotely.

---

## 2. Parent Directory Walk, Scan Depth & Trust

- **Parent walk**: Starts at workspace folder (in CLI: cwd + `--add-dir` / `/add-dir`) and walks upward through parent folders to the repository root (`.git` or non-colocated `.jj` root, including `jj workspace add`). Stops at repo root; **never descends into subfolders** below the workspace folder.
- **One-level scan depth**: Folders (`skills/`, `rules/`, `agents/`, `plugins/`) are scanned **one level deep**. Nested items (e.g., `rules/security/api-keys.md` or `skills/database/migrate-schema/`) are skipped unless registered in a discovery manifest.
- **Versioned skill packages**: `skills/<package>/<version>/SKILL.md` (SemVer dir such as `1.0.0` or `v2.1.0`) automatically resolves `stable` when defined, or highest SemVer otherwise.
- **Workspace Trust / Restricted Mode** (Antigravity App):
  - **Load without trust**: Rules, Agent Skills, legacy Markdown workflows.
  - **Blocked until all project folders are trusted**: MCP servers, JSON hooks, workspace custom agents, Python workflows, executable components of repo-bundled plugins, and workspace env vars.

---

## 3. Discovery Manifests

Discovery manifests add customizations outside standard folders or nested deeper than one level (they **add**, never replace):
- Files: `skills.json`, `rules.json`, `agents.json`, `plugins.json`, `workflows.json` inside `.agents/` (workspace) or `~/.gemini/config/` (personal).
- Top-level fields:
  - `entries`: array of `{ "path": "...", "include_only": [...], "exclude": [...] }`
  - `inherits`: array of `{ "path": "...", "include_only": [...], "exclude": [...] }`
  - `exclude`: array of strings (hides matching items across all locations, including personal folders — except CLI-only skill dirs)
- Rules:
  - Relative paths in project manifests start at the folder containing `.agents/` (fallback: repo root).
  - Relative paths in personal manifests start at `~/.gemini/config/` (use absolute or `~` paths in `inherits`).
  - `~`, `~/`, and `~\` (Windows) expand to home dir (`~user/...` is not expanded).
  - Wildcards are **not supported** (`load-*` will not match `load-test`); use folder names, rule/agent filenames (with or without `.md`), or nested relative paths (e.g., `database/migrate-schema`).
  - Rules listed in `rules.json` preserve their YAML frontmatter (`trigger` still applies).

```json
{
  "entries": [
    { "path": "tools/agent-skills", "exclude": ["load-test"] },
    { "path": ".agents/skills", "include_only": ["database/migrate-schema"] }
  ]
}
```

### Personal Folders in a Shared Repo
Place `.gemini/config.json` at the repo root:
```json
{ "personal_customization_dir": "people/{user}" }
```
`{user}` resolves from `USER` (`USERNAME` on Windows) or OS account name. Customizations in `people/<user>/.agents/` take priority over project `.agents/`.

---

## 4. Precedence Order (`Which Customization Wins`)

For skills and custom agents with identical names:
1. Personal folder inside the repo (`personal_customization_dir`)
2. Workspace (`.agents/` + workspace manifests)
3. Personal `~/.gemini/config/` (+ personal manifests)
4. Personal `~/.agents/skills/` (skills only; loses to `~/.gemini/config/skills/`)
5. Built-in skills and agents

CLI exception: `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` win over all five tiers and bypass manifest `exclude`.

Rules never override each other — every discovered rule loads. Plugin skills are namespaced as `<plugin>:<skill>` to prevent collisions.

---

## 5. Rules Architecture (`rules/`, `AGENTS.md`, `GEMINI.md`)

- **Locations**: Workspace `.agents/rules/*.md`, `AGENTS.md`, `GEMINI.md`; Global `~/.gemini/config/rules/*.md`, `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`.
- **Triggers**: `model_decision` (default; requires `description`), `glob` (quoted comma-separated `globs` / `glob` string, not YAML array), `always_on` (universal invariants only), `manual` (`@rule-name`).
- **Limits**: Toolkit target **6,000–8,000 chars**; Antigravity per-rule hard limit **24,000 UTF-8 bytes after expanding `@[...](...)` includes**; aggregate active global/`always_on` rules budget **20,000 tokens** (separate from the 20,000-token skills/agents/MCP customization budget).

---

## 6. Workflows Deprecation & Migration to Skills

> [!WARNING]
> Legacy standalone Workflows (`.agents/workflows/*.md`) are deprecated but still work for now; no verified fixed removal date is announced in the current migration guide. Author all new multi-step tasks as **Procedural Skills**.

- Skills load metadata upfront (progressive disclosure) and co-locate `scripts/`, `references/`, `assets/`, `evals/`.
- Skills retain slash-command invocation (`/<skill-name>`) unless `disable-slash-command: true`.

---

## 7. Hooks Architecture (`hooks.json`)

- Location: `.agents/hooks.json`, `~/.gemini/config/hooks.json`, or `<plugin-folder>/hooks.json`.
- Supported lifecycle events (6):
  1. `SessionStart`
  2. `PreToolUse` (uses `matcher` + `hooks`; exit `0` with `{"decision": "allow" | "deny" | "ask" | "force_ask", "reason": "..."}`)
  3. `PostToolUse` (uses `matcher` + `hooks`)
  4. `PreInvocation`
  5. `PostInvocation`
  6. `Stop` (can return `decision: "continue"` with `reason`; guard `continuationActive`)

See `tools/generators/generate-hook/` for exact camelCase protojson contracts.

---

## 8. MCP & Plugins Architecture

- **MCP (`mcp_config.json`)**: `.agents/mcp_config.json` or `~/.gemini/config/mcp_config.json`; `command` + `args` (`stdio`) or `serverUrl` (`Streamable HTTP` / `SSE`).
- **Plugins (`plugins/<plugin-name>/`)**: Manifest may sit at `plugin.json`, `.antigravity-plugin/plugin.json`, or `.gemini-plugin/plugin.json`.
```text
plugins/<plugin-name>/
├── plugin.json       # Required manifest (or under .antigravity-plugin/ or .gemini-plugin/)
├── mcp_config.json   # Optional MCP servers
├── hooks.json        # Optional hooks
├── agents/           # Optional custom agents (<name>.md or <name>/agent.md)
├── skills/           # Optional skills (<name>/SKILL.md)
└── rules/            # Optional rules (*.md)
```
In `ai-agent-toolkit`, author **canonical selector-based `plugin.json`** (`skills[]` / `rules[]`) and compile via `bin/plugin_compiler.py` / `bin/context.sh` instead of duplicating `SKILL.md` files.

---

## 9. Inspection & Reload Commands

- **Antigravity App**: **Settings → Projects → Customizations** (token usage + lists); **Plugins → Installed** (hover **Global** badge for `Installed in` / `Included by` source).
- **Antigravity CLI**:
  - `/skills` (list) and `/skills reload` (hot-reload added/updated/removed skills without restarting)
  - `/agents`, `/hooks`, `/mcp`, `/plugin`
  - `agy plugin list --json`, `agy plugin install <plugin-name|github-url|./local-path>`
- Rules and skills are reread before each turn without requiring a restart.
