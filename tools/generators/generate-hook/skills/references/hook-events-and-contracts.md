# Antigravity Lifecycle Hook Events & Contracts

Reference for authoring `hooks.json` cleanly without schema errors or infinite loops.

---

## 1. Event Structure Matrix

| Event | When It Fires | Structure | `matcher` Required? |
| :--- | :--- | :--- | :--- |
| `SessionStart` | Once per new conversation | Flat array of handlers | No |
| `PreToolUse` | Before a tool executes | Grouped `{matcher, hooks: [...]}` | Yes (e.g. `"run_command"`) |
| `PostToolUse` | After a tool completes | Grouped `{matcher, hooks: [...]}` | Yes |
| `PreInvocation` | Before **every** model call | Flat array of handlers | No |
| `PostInvocation` | After tool calls finish | Flat array of handlers | No |
| `Stop` | When execution loop ends | Flat array of handlers | No |

*Limitations:* Only `"type": "command"` is supported, and hooks run synchronously inside the agent loop.

---

## 2. Minimal Stdout Output Contracts (camelCase Only)

- **`PreToolUse`:** `{"decision": "allow" | "deny" | "ask" | "force_ask", "reason": "..."}` (optional `overwrite`, `permissionOverrides`).
  - Always **exit `0`** when returning a block decision; user/workspace hook failures fail open!
- **`PostToolUse`:** `{}` or `{"overwriteResult": "[redacted]"}`.
- **`SessionStart` / `PreInvocation`:** `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}], "terminationBehavior": ""}` (gate turn-level reminders on `invocationNum == 0`).
- **`PostInvocation`:** `{"injectSteps": [], "terminationBehavior": "" | "force_continue" | "terminate"}`.
- **`Stop`:** `{"decision": "continue" | "allow", "reason": "..."}` — always check input `continuationActive` first so you never loop endlessly.

---

## 3. Claude Code Portability Note
When `bin/plugin_compiler.py` compiles a plugin for Claude Code, it stages `hooks.json` into `hooks/hooks.json`. Because Claude Code uses its own stdin/stdout hook schema (e.g., `tool_input` / exit code `2` blocking), review and adapt command scripts before enabling them directly in Claude Code.
