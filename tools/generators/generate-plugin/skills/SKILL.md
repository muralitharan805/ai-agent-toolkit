---
name: generate-plugin
description: "Scaffolds and validates canonical selector-based plugins (plugins/<name>/plugin.json) in ai-agent-toolkit without duplicating SKILL.md files, ready for multi-target compilation to Antigravity, Claude Code, and OpenAI Codex via bin/context.sh. Triggered by 'plugin:', 'generate-plugin:', or '/generate-plugin'."
compatibility: "Designed for ai-agent-toolkit canonical plugins compiled by bin/plugin_compiler.py and bin/context.sh."
metadata:
  dependencies: "generate-skill, generate-rule, ai-agent-toolkit"
  framework_version: "Antigravity / Claude Code / OpenAI Codex Plugin Specs"
  last_verified_date: "2026-12-23"
---

# Generate Plugin (`generate-plugin`)

Packages related modular **Skills**, **Rules**, optional **MCP configs**, and **Lifecycle Hooks** into a single **canonical, selector-based plugin bundle** (`plugins/<name>/plugin.json`) — maintaining one source of truth while compiling tool-native layouts for **Antigravity**, **Claude Code**, and **OpenAI Codex**.

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Verify deduplication — inspect existing `plugins/` and `<category>/<topic>/plugins/` for overlapping bundles
- [ ] Step 2: Confirm every referenced skill and rule exists in `frameworks/`, `infra/`, `shared/`, or `domains/` (never copy-paste `SKILL.md` into the plugin!)
- [ ] Step 3: Scaffold `plugins/<name>/plugin.json` from [assets/plugin.json.template](assets/plugin.json.template) (plus optional `mcp.json` / `hooks.json` with zero secrets)
- [ ] Step 4: Validate with `scripts/validate_plugin.py` (must exit `0`)
- [ ] Step 5: Emit & test sync command via `bin/context.sh -w plugins/<name> --tool antigravity|claude|codex --target <project>`

---

## 2. Canonical Plugin Design Rules
1. **Virtual Composition First (`skills[]` / `rules[]`):** Reference existing toolkit modules by relative selector (e.g., `"infra/docker/compose-architect"`). Do **not** duplicate existing `SKILL.md` or rule files inside `plugins/<name>/`.
2. **No God Skills:** A plugin is the **deployment boundary** (toggle on/off as one unit); each skill remains the **context boundary** (loaded lazily on demand).
3. **Zero Secrets in `mcp.json` / `hooks.json`:** Use public HTTPS URLs or `${ENV_VAR}` placeholders only — never real API keys, bearer tokens, or private keys.
4. **Cross-Agent Compilation:** Leave tool-specific layouts (`plugin.json` vs `.claude-plugin/plugin.json` vs `.codex-plugin/plugin.json`, `mcp_config.json` vs `.mcp.json`, named frontmatter-preserved `rules/<rule>.md` vs `CLAUDE.md`/`AGENTS.md` envelopes) to `bin/plugin_compiler.py`.

---

## 3. References, Assets & Validator
- **Multi-Target Layout & Rule Emission Spec:** [references/plugin-architecture-and-targets.md](references/plugin-architecture-and-targets.md)
- **Canonical Starter Manifest:** [assets/plugin.json.template](assets/plugin.json.template)
- **Plugin Validator CLI:** [scripts/validate_plugin.py](scripts/validate_plugin.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
python3 tools/generators/generate-plugin/skills/scripts/validate_plugin.py plugins/<name>
```

---

## 4. Gotchas
- **Duplicating `SKILL.md` Inside Plugins:** Copy-pasting skills into `plugins/<name>/skills/` creates silent drift when the canonical skill updates. Use `skills[]` selectors in `plugin.json` unless a skill is strictly private to that plugin.
- **Hardcoded Secrets in `mcp.json`:** `validate_plugin.py` blocks plaintext API keys, `AGE-SECRET-KEY-`, PEM blocks, JWTs, and literal `Bearer` tokens.
- **Rules Portability on Claude Code / Codex:** Neither Claude Code nor Codex plugin folders have a native `rules/` directory; `bin/context.sh` automatically merges plugin `rules[]` into tagged envelopes in `CLAUDE.md` (Claude) or `AGENTS.md` (Codex).
- **Activation Differences:** Antigravity auto-discovers `.agents/plugins/<name>/`; Claude Code uses `claude --plugin-dir <path>`; Codex registers `.codex-plugin/plugin.json` as a local plugin root.
- **No Parent Traversal:** Relative paths inside `plugin.json` (`mcp`, `hooks`) must stay inside the plugin directory without `..` or symlinks.
- **Avoid `trigger: always_on` in Global Plugin Rules:** In Antigravity, an `always_on` rule inside an enabled global plugin injects into *every* conversation across all projects; prefer `model_decision` or `glob` (`validate_plugin.py` emits a non-blocking warning).
