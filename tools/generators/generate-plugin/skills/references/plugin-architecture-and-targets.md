# Canonical Plugin Architecture, Official Spec & Multi-Target Emitters

> Verified against official Antigravity Plugins & Build Plugins docs on 2026-12-24 (`https://antigravity.google/docs/plugins`, `https://antigravity.google/docs/build-plugins`).

`bin/plugin_compiler.py` compiles one canonical toolkit plugin manifest into tool-native physical directories for **Antigravity**, **Claude Code**, and **OpenAI Codex**.

---

## 1. Canonical Source Layout (Single Source of Truth)

```text
plugins/<plugin-name>/                 # Cross-category virtual plugin (recommended)
├── plugin.json                        # Canonical manifest (skills[] & rules[] selectors)
├── mcp.json                           # Optional MCP server config (HTTPS / ${ENV_VAR} only)
├── hooks.json                         # Optional lifecycle hooks
├── auth.json                          # Optional sandboxed CLI credential providers
├── agents/                            # Optional subagent definitions (<name>.md or <name>/agent.md)
├── scripts/                           # Optional helper executables (0755 in Marketplace bundles)
├── sidecars/<sidecar>/sidecar.json    # Optional background sidecars (App + global plugins only)
├── themes/<theme-id>.json             # Optional Antigravity App UI theme definitions
├── assets/logo.svg                    # Optional 1:1 icon (>=128x128, light/dark legible)
└── README.md                          # Optional pre-install docs
```

Selectors inside `skills[]` and `rules[]` resolve across `frameworks/`, `infra/`, `domains/`, `shared/`, and **`tools/`** (allowing internal authoring plugins without duplicating `SKILL.md`). Because `bin/context.sh --all` iterates `CONSUMER_ROOTS` only, plugins under `plugins/` never leak into `--all`.

*(Self-contained topic-local plugins under `<category>/<topic>/plugins/<name>/` remain supported.)*

---

## 2. Target Compilation Matrix

| Output Item | **Antigravity** (`.agents/plugins/<name>/`) | **Claude Code** (`.claude/plugins/<name>/`) | **OpenAI Codex** (`.codex/plugins/<name>/`) |
| :--- | :--- | :--- | :--- |
| Manifest | `plugin.json` (`.antigravity-plugin/plugin.json` wins in multi-tool repos; selector keys stripped) | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` (`skills`, `mcpServers`, `interface`) |
| Skills | `skills/<skill>/SKILL.md` (`<plugin>:<skill>`) | `skills/<skill>/SKILL.md` | `skills/<skill>/SKILL.md` |
| Rules | `rules/<rule>.md` (frontmatter preserved; `globs` normalized to string; `rules/AGENTS.md` always-on) | Merged into `CLAUDE.md` tagged envelope | Merged into `AGENTS.md` tagged envelope |
| MCP Config | `mcp_config.json` (`<plugin>_<server>`) | `.mcp.json` | `.mcp.json` |
| Hooks | `hooks.json` (plugin root) | `hooks/hooks.json` | Not emitted |
| Extras | `agents/`, `assets/`, `scripts/`, `sidecars/`, `themes/`, `auth.json`, `README.md`, `LICENSE` | Same physical copy | Same physical copy |
| Activation | Auto-discovered; toggle in Plugins UI / `/plugin` | `claude --plugin-dir <path>` | Register local plugin root |

---

## 3. Native Official `v1/plugin.json` vs Canonical Manifest

Official schema (`https://antigravity.google/schemas/v1/plugin.json`) uses **Draft 2020-12** and **`additionalProperties: false`**:
- Fields: `$schema`, `name` (kebab-case; required for CLI/Marketplace), `displayName` (omit leading AI brand names & trailing `Plugin`/`MCP`), `description` (120–160 chars recommended), `version` (SemVer), `disabled` (bool, default `false`), `logo` (bundled 1:1 `.svg`/`.png`/`.jpg`/`.jpeg`/`.webp`, `>=128x128`), `suggestedPrompts` (`maxItems: 3`), `skills` (on native schema: *extra relative dirs*; in canonical toolkit manifest: *repo selectors stripped on emit*), `author` (string or `{name, email, url}` with `https://`), `homepage`/`repository` (`https://`), `license`, `keywords`, `extensions`.
- Canonical-only keys stripped on Antigravity emit: `skills`, `rules`, `mcp`, `hooks`.

---

## 4. Path Variables & Component Specifics

- **`${PLUGIN_ROOT}` / `${PLUGIN_DATA}`**: Expanded in MCP server `args`, `cwd`, and custom `env` (auto-exported — do **not** duplicate in `"env"`). In `SKILL.md`, use paths relative to skill dir; in native `hooks.json`, `cwd` is `<plugin-root>` so use `./scripts/...`.
- **Skills**: Support `disable-model-invocation` (blocks auto-trigger; slash-only) in addition to `disable-slash-command` (hides from `/` menu).
- **MCP**: `mcpServers.<server>.variables` (never root!) prompts users for credentials (CLI installs **disabled** until filled); OAuth-only installs enabled. OAuth redirect URIs for DCR allowlists / pre-registered clients: `https://antigravity.google/oauth-callback` (local) and `https://antigravity.google.com/oauth/callback` (Remote Agents). CIMD works locally only. Never commit plaintext `clientSecret`.
- **Subagents**: `model` supports `inherit`, `flash_lite`, `flash`, `pro`; `inheritMcp` & `inheritCustomizations` default `true`. Terminal commands: `agy agents`, `agy --agent <name>`.
- **Sidecars**: App-only, global plugins (`~/.gemini/config/plugins/`) only; `agent_permissions`/`arguments` keep new plugin disabled until user reviews permissions.
- **`auth.json` Redirect Allowlist**: `additionalAllowedUnauthenticatedHTTPHosts` allows bare ASCII hostnames or `*.registered.tld` (no public suffix wildcards like `*.co.uk`, no credentials forwarded).

---

## 5. Agent Plugins Specification (`1.0.0` & `1.1.0` Portable Format)

- Detected via `$schema`:
  - `https://agent-plugins.org/schemas/1.0.0/{plugin,mcp}.schema.json` (App `v2.29.0+`, CLI `v1.5.9+`)
  - `https://agent-plugins.org/schemas/1.1.0/{plugin,mcp,hooks}.schema.json` (App `v2.39.0+`)
- Portable `mcp.json` uses `"type": "stdio" | "streamable-http"`; Antigravity-only fields (`authProviderType`, `oauth`, `tools`, `enabledTools`, `disabledTools`, `timeoutSeconds`, `disabled`) go in `com.google.antigravity/mcp_config.json`.
- Portable `1.1.0` `hooks.json` uses top-level `"hooks"`, `SessionStart` / `UserPromptSubmit` / `PreToolUse` / `PostToolUse` / `Stop`, **no `matcher`**, direct executable `command` + `args` (`${PLUGIN_ROOT}`/`${PLUGIN_DATA}` expanded in `args` only), **`snake_case` JSON**, empty stdout = no opinion (`{}` is **invalid**).

---

## 6. Validation, Multi-Tool CI, CLI Ops & Deep Links

- **Local toolkit gate**: `uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict plugins/<name>`
- **Official Antigravity CLI gate** *(when `agy` is installed)*:
  - `agy plugin validate --strict ./my-plugin` (standalone)
  - `agy plugin validate --json ./my-plugin` (multi-tool repo filter ignoring `.mcp.json`, `mcp.json`, `AGENTS.md`, shadowed root `plugin.json`)
  - `agy plugin list --json`, `agy plugin install <name|@antigravity-plugins-partners|github-url|./path>`, `agy plugin import [gemini|claude]`
- **Deep links**: `antigravity://customizations/marketplaces/<marketplace>/plugins/<plugin-name>` (short: `antigravity://plugin/<plugin-name>`).
- **Security & envelopes**: Rejects symlinks and `..` traversal; scans `mcp.json`/`hooks.json` for credentials; wraps Claude/Codex rules inside `<!-- AGENT_TOOLKIT_START -->` / `<!-- AGENT_TOOLKIT_END -->` with atomic `.bak` backups and `.toolkit-manifest.json` hash tracking.
