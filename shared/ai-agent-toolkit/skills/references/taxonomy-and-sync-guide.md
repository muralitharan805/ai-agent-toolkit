# Toolkit Taxonomy & Dynamic Synchronization Reference Guide

> Updated 2026-12-24 to reflect all 6 Antigravity customization primitives, `plugins/`, `apps/context-manager/`, and `bin/plugin_compiler.py`.

## 1. Overview
`ai-agent-toolkit` (`muralitharan805/ai-agent-toolkit`) is the single source of truth for reusable agent customizations across projects and coding agents (**Antigravity**, **Claude Code**, **OpenAI Codex**, and **Cursor**).

---

## 2. Directory Taxonomy & Organization

```text
ai-agent-toolkit/
├── frameworks/                 # Language & framework modules (<fw>/<topic>/{skills,rules}/)
│   ├── angular/
│   ├── nestjs/
│   └── strapi-v5/
│
├── infra/                      # Cloud, infrastructure & DevOps modules
│   ├── cloudflare/
│   ├── docker/
│   ├── github-actions/
│   ├── postgres/
│   ├── redis/
│   └── sops-age/
│
├── shared/                     # Cross-cutting consumer standards
│   └── ai-agent-toolkit/       # Repo architecture, authoring rules, and sync context
│
├── domains/                    # Reviewed public extensions only (private modules gitignored)
│
├── tools/                      # Internal toolkit tools (dynamic families; excluded from --all)
│   ├── generators/             # 11 generator, validator, eval, consolidation & audit tools
│   │   ├── generate-agent-suite/
│   │   ├── generate-skill/
│   │   ├── generate-rule/
│   │   ├── generate-subagent/
│   │   ├── generate-hook/
│   │   ├── generate-sidecar/
│   │   ├── generate-plugin/
│   │   ├── generate-prompt/
│   │   ├── eval-skill/
│   │   ├── consolidate-agent-toolkit/
│   │   └── audit-agent-toolkit/
│   └── packagers/              # Export packagers (export-skills)
│
├── plugins/                    # Canonical selector-based plugins (zero duplicate SKILL.md)
│   ├── agent-suite-builder/
│   ├── docker-ops/
│   ├── interactive-lab-tutor/
│   ├── safety-guardrails/
│   └── vps-cicd/
│
├── apps/
│   └── context-manager/        # Local browser GUI (browse, diff, install, create plugins)
│
└── bin/
    ├── context.sh              # Tool-aware sync, compile, export & cleanup CLI
    ├── plugin_compiler.py      # Canonical plugin validator & multi-target compiler
    ├── budget_report.py        # Active-rule byte/token budget checker
    └── toolkit_manifest.py     # SHA-256 ownership manifest & safe cleanup helper
```

---

## 3. Tools & Plugins Taxonomy

`tools/` stores toolkit-internal capabilities (`tools/<family>/<tool-name>/{skills,rules}/`). `generators/` and `packagers/` are dynamic families discovered recursively, not hardcoded special cases.

`plugins/<name>/plugin.json` composes existing modules across `frameworks/`, `infra/`, `domains/`, `shared/`, and `tools/` using canonical `skills[]` and `rules[]` selectors (plus optional `agents/`, `hooks.json`, `mcp.json`, `sidecars/`, `themes/`, `auth.json`, `assets/logo.svg`, and `README.md`).

- Both `tools/` and `plugins/` are excluded from consumer `--all` syncs (`CONSUMER_ROOTS` only).
- Never duplicate canonical `SKILL.md` files into `plugins/<name>/skills/`.
- Never nest `skills/<topic>/SKILL.md` inside `ai-agent-toolkit` source modules; keep `SKILL.md` directly inside `skills/`.

---

## 4. Dynamic Sync Engine Protocol (`bin/context.sh`)

`bin/context.sh` performs safe, symlink-free physical copies tracked in `.toolkit-manifest.json`.

### Key Execution Flags
- `-w, --workspace`: Workspace mode with `--target <project>` (default tool: `antigravity`).
- `-g, --global`: Global mode (supports `antigravity`, `codex`, and `claude`; `cursor` is workspace-only).
- `--all`: Syncs consumer roots (`frameworks`, `infra`, `domains`, `shared`) only — never `tools/` or `plugins/`.
- `-p, --preset <name>`: Syncs predefined bundles (e.g., `angular-spa`, `nestjs-api`, `fullstack-app`).
- `-e, --export` / `-P`: Dual-mode exports (ZIP archives and XML system prompts) for ChatGPT and Gemini.
- `--clean` / `--force-clean`: Safely removes manifest-owned targets (preserving locally modified files unless forced).

### Synchronization & Budget Rules
1. **Manifest Ownership**: Tracks `source`, `target`, `kind`, `scope`, `tool`, `tools[]`, and SHA-256 `hash`. Unmanaged content and local modifications are preserved by default.
2. **Plugin Compilation (`bin/plugin_compiler.py`)**: Compiles canonical `plugin.json` into tool-native outputs (`.agents/plugins/<name>/`, `.claude/plugins/<name>/`, `.codex/plugins/<name>/`), strips selector keys, skips `__pycache__/*.pyc`, normalizes `0755`/`0644` permissions, normalizes `globs` arrays to quoted comma-separated strings, and wraps Claude/Codex plugin rules in `<!-- AGENT_TOOLKIT_START -->` / `<!-- AGENT_TOOLKIT_END -->` envelopes.
3. **Sidecar Constraint**: Plugins bundling `sidecars/` must deploy globally (`./bin/context.sh -g plugins/<name> --tool antigravity`); Antigravity App never executes sidecars from `.agents/plugins/`, and Antigravity CLI does not run sidecars.
4. **Tagged Envelope in `GEMINI.md`**: Global Antigravity rules merge cleanly between `<!-- AGENT_TOOLKIT_START -->` and `<!-- AGENT_TOOLKIT_END -->` inside `~/.gemini/GEMINI.md` (with `.bak` backup).
5. **Size & Token Budgets**: Per-rule hard limit is **24,000 UTF-8 bytes after expanding `@[label](path)` includes** (toolkit target: 6,000–8,000 chars). Active global/`always_on` rules share a **20,000-token** budget, separate from the **20,000-token** skills/subagents/workflows/MCP customization budget.
