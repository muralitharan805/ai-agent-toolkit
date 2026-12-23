---
name: generate-hook
description: "Scaffolds and validates deterministic Antigravity lifecycle hooks (hooks.json) for PreToolUse, PostToolUse, SessionStart, PreInvocation, PostInvocation, and Stop events with strict camelCase protojson contracts and fail-safe execution. Triggered by 'hook:', 'generate-hook:', or '/generate-hook'."
compatibility: "Designed for Google Antigravity hooks.json (native root or plugin root) with cross-agent notes for Claude Code hooks/hooks.json."
metadata:
  dependencies: "generate-plugin, ai-agent-toolkit"
  framework_version: "Antigravity Lifecycle Hooks (command v1)"
  last_verified_date: "2026-12-23"
---

# Generate Hook (`generate-hook`)

Builds deterministic **lifecycle hooks (`hooks.json`)** — shifting safety and quality gates from probabilistic prompt instructions to executable code (**Harness Engineering**).

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Select exact lifecycle event (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`)
- [ ] Step 2: Check payload grouping (`matcher` + `hooks` for `PreToolUse`/`PostToolUse` vs. flat list for all other events)
- [ ] Step 3: Scaffold `hooks.json` from [assets/hooks.json.template](assets/hooks.json.template) plus a fast script under `scripts/`
- [ ] Step 4: Emit strict camelCase protojson on `stdout` (`exit 0` to return `{"decision": "deny", "reason": "..."}`!)
- [ ] Step 5: Validate via `scripts/validate_hook.py` and unit-test both **deny** and **allow** cases

---

## 2. Core Contract Rules
1. **Strict camelCase protojson:** Antigravity rejects unrecognized keys or malformed JSON. Emit exact documented schemas only.
2. **How to Block in `PreToolUse`:** Always **exit `0`** and emit `{"decision": "deny", "reason": "..."}` on `stdout` (valid decisions: `"allow"`, `"deny"`, `"ask"`, `"force_ask"`). Non-zero exit codes in user/workspace hooks **fail open**!
3. **Debounce `PreInvocation` & Guard `Stop`:** `PreInvocation` fires before *every* model call (check `invocationNum == 0` for turn-level notices). `Stop` hooks must check `continuationActive` to avoid infinite loops.
4. **Keep Hooks Fast & Secret-Free:** Synchronous execution blocks the agent loop. Set explicit `timeout` (`5–10s` typical) and never hardcode secrets.
5. **Plugin Root Placement:** Native Antigravity plugins load `hooks.json` directly from `<plugin_dir>/hooks.json` (and `bin/plugin_compiler.py` stages `hooks/hooks.json` when compiling for Claude Code).

---

## 3. References, Assets & Validator
- **Events & Payloads Spec (+ Claude Code Differences):** [references/hook-events-and-contracts.md](references/hook-events-and-contracts.md)
- **Starter `hooks.json`:** [assets/hooks.json.template](assets/hooks.json.template)
- **Hook Validator CLI:** [scripts/validate_hook.py](scripts/validate_hook.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
python3 tools/generators/generate-hook/skills/scripts/validate_hook.py plugins/<name>/hooks.json
```

---

## 4. Gotchas
- **User/Workspace Fail-Open Trap:** Returning exit code `1` or printing prose diagnostics to `stdout` in `PreToolUse` logs an error and **fails open** (allowing the dangerous command!). Write diagnostics to `stderr` only and emit JSON on `stdout` with exit `0`.
- **Cross-Agent Payload Drift:** Antigravity (`decision` camelCase protojson) and Claude Code (`PreToolUse` hookSpecificOutput / exit-code semantics) differ — never assume an Antigravity script runs unmodified inside Claude Code without documenting or adapting stdin/stdout.
- **Over-Broad Regex False Positives:** Blocking bare `-v` breaks harmless commands like `git --version`; scope regexes tightly (e.g., `docker compose ... down ... (-v|--volumes)`).
- **Relative Script Paths:** Hooks run with `cwd` set to the folder containing `hooks.json`. Refer to bundled scripts via `./scripts/<name>.py` (and use `PLUGIN_DATA` env var for persistent caches).
