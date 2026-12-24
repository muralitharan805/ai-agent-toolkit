# Antigravity Lifecycle Hook Events & Contracts

> Verified against official Antigravity Hooks docs on 2026-12-24 (`https://antigravity.google/docs/hooks`; App `v2.38–v2.39+`, CLI `v1.5.21–v1.5.22+`).

---

## 1. Locations, `<app_data_dir>` & Inspection

| Surface | Locations | `<app_data_dir>` | Notes |
| :--- | :--- | :--- | :--- |
| **Antigravity App** | `.agents/hooks.json`, `~/.gemini/config/hooks.json`, plugin `hooks.json` | `~/.gemini/antigravity` | Workspace hooks blocked in Restricted Mode until all folders trusted. |
| **Antigravity CLI & ACP IDEs** | Same 3 locations (`~/.gemini/antigravity-cli/settings.json` is **ignored**) | `~/.gemini/antigravity-cli` | Inspect loaded hooks with `/hooks`. ACP clients share this model. |
| **Standalone Antigravity IDE** | `.agents/hooks.json`, `~/.gemini/config/hooks.json` | `~/.gemini/antigravity-ide` | Manage via **… → Customizations → Hooks**. |

*Portable Hooks Note:* Antigravity App `v2.39.0+` also supports Agent Plugins `1.1.0` portable `hooks.json` (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`), which is distinct from the native format documented here.

---

## 2. Event Structure & Matcher Matrix

| Event | When It Fires | Structure | `matcher` |
| :--- | :--- | :--- | :--- |
| `SessionStart` | Once per new conversation (before first model call) | Flat handler array | Ignored |
| `PreToolUse` | Before a tool executes | Grouped `{matcher, hooks: [...]}` | Required regex (`""` or `"*"` = all) |
| `PostToolUse` | After a tool completes | Grouped `{matcher, hooks: [...]}` | Required regex (`""` or `"*"` = all) |
| `PreInvocation` | Before **every** model call | Flat handler array | Ignored |
| `PostInvocation` | Immediately after each model call completes | Flat handler array | Ignored |
| `Stop` | When execution loop terminates | Flat handler array | Ignored |

Hook definition also accepts optional `"enabled": false` (default `true`). Handler fields: `type` (only `"command"`, default `"command"`), `command` (required; run via `sh` on macOS/Linux and `cmd.exe` on Windows — avoid `.sh` for cross-OS hooks), `timeout` (optional integer seconds, default `30`).

### Supported Tool Names & Key Args (Verbatim Matching)
Matchers compare **verbatim** — retired names (`view_file`, `write_to_file`, `replace_file_content`) are **not** rewritten. Use `"call_mcp_tool|mcp_.*"` to cover both lazy and eager MCP calls.

| Category | Tool Names (`args`) |
| :--- | :--- |
| **Files** | `read_file` (`Path`, `StartLine`, `EndLine`, `ByteOffset`), `write_file` (`Path`, `Content`, `Overwrite`, `Append`, `ArtifactMetadata`), `edit_file` (`Path`, `Target`, `Replacement`, `ArtifactMetadata`) |
| **Search** | `search_web` (`query`, `domain`) |
| **System / MCP** | `run_command` (`CommandLine`, `WaitMsBeforeAsync`, `IsDaemon`, `BypassSandbox`, `NotificationTimeoutSeconds`, `toolSummary`), `manage_task` (`Action`, `TaskId`, `Input`), `schedule` (`DurationSeconds`, `CronExpression`, `MaxIterations`, `TimerCondition`, `Prompt`, `IsDaemon`, `ExactTiming`), `call_mcp_tool` (`ServerName`, `ToolName`, `Arguments`), `mcp_<server>_<tool>` (eager MCP), `list_resources` (`ServerName`), `read_resource` (`ServerName`, `Uri`) |
| **Agents** | `invoke_subagent` (`Subagents`), `define_subagent` (`name`, `description`, `system_prompt`, `enable_*`), `send_message` (`Recipient`, `Message`), `manage_subagents` (`Action`, `ConversationIds`) |
| **Interaction / Media** | `ask_question` (`questions`), `generate_image` (`Prompt`, `ImageName`, `ImagePaths`) |

---

## 3. Timeouts & Failure Semantics

| Hook Scope | Execution Failure (missing binary, non-zero exit, timeout, bad JSON, unknown `decision`) | Policy Decision |
| :--- | :--- | :--- |
| **User / Workspace `hooks.json`** | Logged and **fails open** (execution continues) | Requires exit `0` + valid JSON on `stdout` |
| **Enterprise org-required `PreToolUse`** | **Fails closed** | Requires exit `0` + valid JSON on `stdout` |

Always wrap safety-gate scripts in a top-level error handler that exits `0` with `{"decision": "deny", "reason": "..."}`.

---

## 4. Common `stdin` Input Fields (camelCase)
All events receive:
- `conversationId`, `rootConversationId` *(App `v2.38.0+`, CLI `v1.5.22+`; equals `conversationId` at top level)*
- `workspacePaths` (`string[]`), `transcriptPath`, `artifactDirectoryPath`
- `modelName`, `lastUserInput`, `hookEventName`
- `cwd` *(agent's default command cwd, empty when no workspace — NOT the hook process's cwd)*

---

## 5. Event-Specific Input / Output Contracts

- **`SessionStart`**
  - *In*: common fields.
  - *Out*: `{ "injectSteps": [ ... ] }` *(same schema as `PreInvocation` `injectSteps`)*.
- **`PreToolUse`**
  - *In*: `toolCall` (`id`, `name`, `args`), `stepIdx`, + common fields.
  - *Out*: `{ "decision"?: "allow" | "auto_approve" | "deny" | "ask" | "force_ask" | "deny_unless_prior_grant", "reason"?: "...", "overwrite"?: {...}, "permissionOverrides"?: ["read_file(/path)", "command(args)"] }`.
    - `decision` defaults to `"allow"` when omitted. `overwrite` performs a **shallow top-level merge** into `toolCall.args` (and prepends a notice naming changed keys).
- **`PostToolUse`**
  - *In*: `toolCall` (`id`, `name`, `args`), `stepIdx`, `result` *(App `v2.38.0+`, CLI `v1.5.22+`; reflects prior hook replacements)*, `error`, + common fields.
  - *Out*: `{}` or `{ "overwriteResult": "[redacted]" }` *(App `v2.38.0+`, CLI `v1.5.21+`; `""` removes output; last hook setting it wins)*.
- **`PreInvocation`**
  - *In*: `invocationNum` (0-indexed), `initialNumSteps`, + common fields.
  - *Out*: `{ "injectSteps"?: [...], "terminationBehavior"?: "terminate" | "" }`.
    - Step shapes: `systemMessage` (`{"systemMessage": {"systemMessage": "...", "metadata": {...}}}`), `userMessage` (string), `errorMessage` (`{"userMessage": "..."}` — marks turn errored with non-zero exit in `-p` mode; pair with `"terminationBehavior": "terminate"` to stop), `ephemeralMessage` (**deprecated**).
    - **History note**: Injected `systemMessage`/`userMessage` steps **stay in conversation history** — inject only when content changes!
- **`PostInvocation`**
  - *In*: same as `PreInvocation`.
  - *Out*: `{ "injectSteps"?: [...], "terminationBehavior"?: "force_continue" | "terminate" | "" }`.
- **`Stop`**
  - *In*: `executionNum`, `terminationReason` (`NO_TOOL_CALL`, `MAX_INVOCATIONS`, `MAX_FORCED_INVOCATIONS`, `MAX_TOKEN_BUDGET_EXCEEDED`, `ERROR`, `USER_CANCELED`, `TERMINAL_STEP_TYPE`, `TERMINAL_CUSTOM_HOOK`, `INJECTED_RESPONSE`), `error`, `fullyIdle` (**required boolean**), `continuationActive`, + common fields.
  - *Out*: `{ "decision": "continue" | "<any other value allows stop>", "reason"?: "..." }` (**`decision` required**). Check `continuationActive` first to prevent infinite loops!

---

## 6. Claude Code Portability Note
When `bin/plugin_compiler.py` compiles a plugin for Claude Code, it stages `hooks.json` into `hooks/hooks.json`. Because Claude Code uses its own stdin/stdout hook schema (e.g., `tool_input` / exit code `2` blocking), review and adapt command scripts before enabling them directly in Claude Code.
