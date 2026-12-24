---
name: generate-hook
description: "Scaffolds and validates deterministic Antigravity lifecycle hooks (hooks.json) for SessionStart, PreToolUse, PostToolUse, PreInvocation, PostInvocation, and Stop events with strict camelCase protojson contracts and fail-safe execution. Triggered by 'hook:', 'generate-hook:', or '/generate-hook'. Don't use for skills (use generate-skill), rules (use generate-rule), custom subagents (use generate-subagent), or plugin manifests (use generate-plugin)."
compatibility: "Designed for native Antigravity hooks.json (workspace .agents/, global ~/.gemini/config/, or plugin root) with notes for Portable Hooks 1.1.0 and Claude Code hooks/hooks.json."
metadata:
  dependencies: "generate-plugin, ai-agent-toolkit"
  framework_version: "Antigravity Lifecycle Hooks Docs (2026-12; App v2.39+ / CLI v1.5.22+)"
  last_verified_date: "2026-12-24"
---

# Generate Hook (`generate-hook`)

Builds deterministic **lifecycle hooks (`hooks.json`)** — shifting safety and quality gates from probabilistic prompt instructions to executable code (**Harness Engineering**).

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Select exact lifecycle event (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`)
- [ ] Step 2: Check payload grouping (`matcher` + `hooks` for `PreToolUse`/`PostToolUse` vs. flat list for all other events) and active verbatim tool names
- [ ] Step 3: Scaffold `hooks.json` from [assets/hooks.json.template](assets/hooks.json.template) alongside a fast, cross-OS script under `scripts/` (prefer `python3` or `node`, not `.sh` for Windows compatibility)
- [ ] Step 4: Emit strict camelCase protojson on `stdout` (`exit 0` to block/control — wrap safety gates in `try/except` so crashes still exit `0` with `{"decision": "deny", "reason": "..."}`!)
- [ ] Step 5: Validate strictly via `scripts/validate_hook.py --strict` and unit-test both **deny** and **allow** (plus malformed input) cases

---

## 2. Core Contract Rules
1. **Strict camelCase protojson:** Antigravity ignores/fails open on unrecognized keys or malformed JSON. Emit exact documented schemas only.
2. **`PreToolUse` Blocking & 6 Decisions:** Always **exit `0`** and emit `{"decision": "...", "reason": "..."}` on `stdout` (optional, defaults to `"allow"`). Valid values: `"allow"`, `"auto_approve"`, `"deny"`, `"ask"`, `"force_ask"`, `"deny_unless_prior_grant"`. Optional `overwrite` performs a shallow merge into `toolCall.args`.
3. **Debounce `PreInvocation` & Guard `Stop`:** Injected `systemMessage`/`userMessage` steps **persist in conversation history** — inject only when content changes (`invocationNum == 0` for turn-level notices). `ephemeralMessage` is deprecated. In `Stop`, check `continuationActive` (and `fullyIdle` when waiting on background work) before returning `{"decision": "continue"}`.
4. **Keep Hooks Fast, Cross-OS & Secret-Free:** Default timeout is `30s` (`5–10s` typical for synchronous hooks). Never hardcode secrets. Prefer `python3`/`node` over `.sh` scripts (`cmd.exe` on Windows cannot run `./scripts/*.sh`).
5. **Placement & Variants:** Native Antigravity loads `.agents/hooks.json`, `~/.gemini/config/hooks.json`, or `<plugin_dir>/hooks.json` (`bin/plugin_compiler.py` stages `hooks/hooks.json` for Claude Code). Agent Plugins `1.1.0` portable `hooks.json` (App `v2.39.0+`) is a separate format.

---

## 3. References, Assets & Validator
- **Events, Tool Args, Schemas & Surface Spec:** [references/hook-events-and-contracts.md](references/hook-events-and-contracts.md)
- **Starter `hooks.json`:** [assets/hooks.json.template](assets/hooks.json.template) *(validates once copied alongside `./scripts/safety_pre_tool_use.py`)*
- **Hook Validator CLI:** [scripts/validate_hook.py](scripts/validate_hook.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
uv run tools/generators/generate-hook/skills/scripts/validate_hook.py --strict plugins/<name>/hooks.json
```

---

## 4. Gotchas
- **User/Workspace Fail-Open Trap:** Non-zero exit codes, timeouts, missing binaries, invalid JSON, or unrecognized `decision` values all **fail open** in user/workspace hooks (enterprise org-required `PreToolUse` hooks remain fail-closed). Wrap safety gates so internal errors exit `0` with `{"decision": "deny", "reason": "..."}`; write diagnostics to `stderr` only.
- **Verbatim Tool Matchers (No Legacy Rewrites):** Matchers compare verbatim against active names (`read_file`, `write_file`, `edit_file`) — retired names (`view_file`, `write_to_file`, `replace_file_content`) do not match. Match lazy + eager MCP tools with `"call_mcp_tool|mcp_.*"`. Use `""` or `"*"` to match all tools.
- **`cwd` Payload Trap:** Input `cwd` is the agent's default command working directory (empty if no workspace), **not** the hook process's `cwd`. Relative script commands resolve from the folder containing `hooks.json` (`PLUGIN_DATA` env export is documented for plugin MCP servers and portable `1.1.0` hooks, not explicitly confirmed for native `hooks.json`).
- **CLI & Trust Constraints:** Hooks in `~/.gemini/antigravity-cli/settings.json` are **not loaded** (inspect active hooks with `/hooks`). In the Antigravity App, workspace `.agents/hooks.json` stays blocked in Restricted Mode until all project folders are trusted.
- **Cross-Agent Payload Drift:** Antigravity (`decision` camelCase protojson) and Claude Code (`tool_input` / exit-code `2` blocking) differ — adapt scripts before enabling directly in Claude Code.
- **Over-Broad Regex False Positives:** Blocking bare `-v` breaks harmless commands like `git --version`; scope regexes tightly (e.g., `docker compose ... down ... (-v|--volumes)`).
