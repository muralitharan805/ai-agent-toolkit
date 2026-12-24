# Canonical Plugin Architecture & Multi-Target Emitters

`bin/plugin_compiler.py` compiles one canonical toolkit plugin manifest into tool-native physical directories for **Antigravity**, **Claude Code**, and **OpenAI Codex**.

---

## 1. Canonical Source Layout (Single Source of Truth)

```text
plugins/<plugin-name>/                 # Cross-category virtual plugin (recommended)
├── plugin.json                        # Canonical manifest with skills[] and rules[] selectors
├── mcp.json                           # Optional MCP server config (URLs / ${ENV_VAR} only)
├── hooks.json                         # Optional lifecycle hooks
├── agents/                            # Optional subagent definitions
├── assets/                            # Optional logos/icons
└── README.md                          # Optional documentation
```

*(Self-contained topic-local plugins under `<category>/<topic>/plugins/<name>/` remain fully supported for backward compatibility.)*

---

## 2. Target Compilation Matrix

| Output Item | **Antigravity** (`.agents/plugins/<name>/`) | **Claude Code** (`.claude/plugins/<name>/`) | **OpenAI Codex** (`.codex/plugins/<name>/`) |
| :--- | :--- | :--- | :--- |
| Manifest | `plugin.json` (selector keys stripped) | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` (`skills`, `mcpServers`, `interface`) |
| Skills | `skills/<skill>/SKILL.md` | `skills/<skill>/SKILL.md` | `skills/<skill>/SKILL.md` |
| Rules | `rules/<rule>.md` (frontmatter preserved; `globs` normalized to comma-separated string) | Merged into workspace/global `CLAUDE.md` tagged envelope | Merged into workspace/global `AGENTS.md` tagged envelope |
| MCP Config | `mcp_config.json` | `.mcp.json` | `.mcp.json` |
| Hooks | `hooks.json` (plugin root) | `hooks/hooks.json` | Not emitted (unsupported in Codex plugin root) |
| Activation | Auto-discovered (refresh/restart if new) | `claude --plugin-dir <path>` | Register local plugin root |

---

## 3. Tagged Rule Envelope Guarantee (Claude Code & Codex)
- Emitted plugin rules are wrapped between `<!-- AGENT_TOOLKIT_START -->` and `<!-- AGENT_TOOLKIT_END -->` inside `CLAUDE.md` (`claude`) or `AGENTS.md` (`codex`).
- Existing user-authored content outside those markers is preserved untouched, `.bak` backups are written atomically before modification, and `--clean` removes only toolkit-registered plugin rules.
- Because plugin manifests strip internal `skills`/`rules`/`mcp`/`hooks` fields on emit, target IDE schema validators never reject unknown toolkit fields.

---

## 4. Security Boundaries
- Rejects symlink sources/destinations and `..` path traversal.
- Scans `mcp.json` and `hooks.json` for plaintext credentials (`AGE-SECRET-KEY-`, `AIza...`, `sk-...`, `ghp_...`, `AKIA...`, PEM blocks, literal `Bearer` tokens).
- Tracks every emitted plugin directory in `.toolkit-manifest.json` using the **emitted** SHA-256 hash so `--clean` preserves locally edited plugin copies unless `--force` is passed.
