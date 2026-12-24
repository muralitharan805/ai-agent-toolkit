---
name: generate-plugin
description: "Scaffolds and validates canonical selector-based plugins (plugins/<name>/plugin.json) in ai-agent-toolkit without duplicating SKILL.md files, ready for multi-target compilation to Antigravity, Claude Code, and OpenAI Codex via bin/context.sh. Triggered by 'plugin:', 'generate-plugin:', or '/generate-plugin'. Don't use for individual skills (use generate-skill), rules (use generate-rule), custom subagents (use generate-subagent), or hooks (use generate-hook)."
compatibility: "Designed for ai-agent-toolkit canonical plugins compiled by bin/plugin_compiler.py and bin/context.sh (optional agy plugin validate when agy CLI is installed)."
metadata:
  dependencies: "generate-skill, generate-rule, generate-subagent, generate-hook, ai-agent-toolkit"
  framework_version: "Antigravity Plugins Docs (2026-12) / Agent Plugins 1.0–1.1"
  last_verified_date: "2026-12-24"
---

# Generate Plugin (`generate-plugin`)

Packages related modular **Skills**, **Rules**, optional **Agents**, **MCP configs**, **Lifecycle Hooks**, **Themes**, **Sidecars**, and **`auth.json`** into a single **canonical, selector-based plugin bundle** (`plugins/<name>/plugin.json`) — maintaining one source of truth while compiling tool-native layouts for **Antigravity**, **Claude Code**, and **OpenAI Codex**.

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Verify deduplication — inspect existing `plugins/` and `<category>/<topic>/plugins/` for overlapping bundles
- [ ] Step 2: Confirm every referenced skill and rule exists in `frameworks/`, `infra/`, `shared/`, `domains/`, or `tools/` (never copy-paste `SKILL.md` into the plugin!)
- [ ] Step 3: Scaffold `plugins/<name>/plugin.json` from [assets/plugin.json.template](assets/plugin.json.template) (with concise `description`, up to 3 `suggestedPrompts`, optional `assets/logo.svg`, `README.md`, `agents/`, `mcp.json`, `hooks.json`, `sidecars/`, `themes/`, `auth.json` — zero secrets!)
- [ ] Step 4: Validate strictly with `scripts/validate_plugin.py --strict` (must exit `0`); after compiling, also run `agy plugin validate --strict <compiled-dir>` when `agy` CLI is available
- [ ] Step 5: Emit & test sync command via `bin/context.sh -w plugins/<name> --tool antigravity|claude|codex --target <project>`

---

## 2. Canonical Plugin Design Rules
1. **Virtual Composition First (`skills[]` / `rules[]`):** Reference existing toolkit modules by relative selector (e.g., `"infra/docker/compose-architect"` or `"tools/generators/generate-skill"`). Do **not** duplicate existing `SKILL.md` or rule files inside `plugins/<name>/`.
2. **No God Skills:** A plugin is the **deployment boundary** (toggle on/off as one unit); each skill remains the **context boundary** (loaded lazily on demand).
3. **Zero Secrets in `mcp.json` / `hooks.json`:** Use public HTTPS URLs or `${ENV_VAR}` placeholders declared in `mcpServers.<server>.variables` — never plaintext API keys, `clientSecret`, bearer tokens, or private keys.
4. **Cross-Agent Compilation:** Leave tool-specific layouts (`plugin.json` vs `.claude-plugin/plugin.json` vs `.codex-plugin/plugin.json`, `mcp_config.json` vs `.mcp.json`, named frontmatter-preserved `rules/<rule>.md` vs `CLAUDE.md`/`AGENTS.md` envelopes) to `bin/plugin_compiler.py`.

---

## 3. References, Assets & Validator
- **Canonical vs Native Schema, Portable 1.0/1.1 Spec & Targets:** [references/plugin-architecture-and-targets.md](references/plugin-architecture-and-targets.md)
- **Canonical Starter Manifest:** [assets/plugin.json.template](assets/plugin.json.template)
- **Plugin Validator CLI:** [scripts/validate_plugin.py](scripts/validate_plugin.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict plugins/<name>
```

---

## 4. Gotchas
- **Canonical vs Native Official `plugin.json`:** Official `https://antigravity.google/schemas/v1/plugin.json` uses `additionalProperties: false` and has **no** `rules`/`mcp`/`hooks` keys (`skills` means extra relative dirs). `bin/plugin_compiler.py` strips toolkit selectors on emit so compiled output validates cleanly.
- **Namespacing:** Bundled skills are namespaced as `<plugin>:<skill>` and MCP tools as `<plugin-name>_<server-name>`.
- **`${PLUGIN_ROOT}` / `${PLUGIN_DATA}` Trap:** Expanded inside MCP server `args`/`cwd`/`env` (never duplicate them in `"env"`!). Native `hooks.json` runs with `cwd=<plugin-root>` and must use relative `./scripts/...` paths instead.
- **MCP `variables` vs OAuth & Remote Agents:** Plugins with `variables` (must live inside `mcpServers.<server>.variables`, not root) install **disabled** in CLI until configured; OAuth-only installs enabled. Remote Agents require hosted HTTPS MCP (no local interactive `stdio` logins) and both callback URIs (`https://antigravity.google/oauth-callback` and `https://antigravity.google.com/oauth/callback`).
- **Agent Plugins `1.0.0` / `1.1.0` Portable Format:** Uses `agent-plugins.org` `$schema`, `mcp.json` + `com.google.antigravity/mcp_config.json` overlay, and `1.1.0` `snake_case` `hooks.json` (`UserPromptSubmit`, empty stdout = no opinion, `{}` invalid!).
- **Sidecars & Global `always_on` Rules:** Sidecars are **Antigravity App + global plugin only** (`agent_permissions`/`arguments` start the plugin disabled until reviewed). Avoid `trigger: always_on` in global plugin rules (prefer `model_decision` or `glob`).
- **Duplicating `SKILL.md` / Secrets / Traversal:** Never copy-paste canonical skills into `plugins/<name>/skills/`, commit plaintext secrets, or use `..` / symlinks. `bin/context.sh --all` scans `CONSUMER_ROOTS` only — plugins referencing `tools/` never leak into `--all`.
