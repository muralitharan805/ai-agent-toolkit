# Custom Subagent Patterns, Schema & Discovery Guide

> Verified against official Antigravity Custom Subagents and Customization Discovery docs on 2026-12-24 (`https://antigravity.google/docs/subagents`, `https://antigravity.google/docs/customization-discovery`).

## 1. Least-Privilege Allowlist Archetypes

| Role Archetype | Recommended `tools:` Allowlist | `mainAgent` / `subagent` | `commandExecutionPolicy` |
| :--- | :--- | :--- | :--- |
| **Read-Only Security / PR / Docker Auditor** | `["read_file", "send_message"]` | `false` / `true` | `sandbox` |
| **Read-Only Research Analyst** | `["read_file", "search_web", "send_message"]` | `false` / `true` | `sandbox` |
| **Scoped Test / Verifier** | `["read_file", "run_command", "send_message"]` | `false` / `true` | `sandbox` |
| **Scoped Builder / Fixer** | `["read_file", "edit_file", "write_file", "run_command", "send_message"]` | `false` / `true` | `sandbox` |

Always prefer the smallest explicit toolset required. Official Build Plugins docs also confirm `inheritMcp` and `inheritCustomizations` (default `true`); set `inheritMcp: false` for isolated auditors, and use `excludeDefaultComponents: true` when full default-prompt/tool removal is needed.

---

## 2. Official YAML Frontmatter Schema

| Property | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `name` | `string` | Required | Unique lowercase kebab-case identifier matching `<name>.md` or `<name>/agent.md` parent folder. |
| `description` | `string` | Required | Detailed delegation trigger used by the planner. |
| `tools` | `string[]` | `[]` | Explicit permitted tool names (toolkit requires non-empty allowlist). **Known issue:** misspelled/unmapped names can hang the subagent process. |
| `excludeDefaultComponents` | `boolean` | `false` | Omits default system prompt sections and default tools (including auto-provisioned `send_message`). Add `send_message` to `tools:` if replying to parent. |
| `mainAgent` | `boolean` | `true` | Allows selection as primary chat agent. Set `false` for delegate-only helpers. |
| `subagent` | `boolean` | `true` | Allows invocation via `invoke_subagent`. |
| `model` | `string` | `inherit` | Model tier: `inherit`, `flash_lite`, `flash`, or `pro`. |
| `commandExecutionPolicy` | `string` | `sandbox` | Shell auto-execution policy: `off`, `auto`, `eager`, or `sandbox`. |
| `mcpServers` | `object[]` | `[]` | Custom MCP servers scoped to this subagent. |
| `skills`, `plugins`, `rules`, `agents`, `hooks` | `string[]` | `[]` | Customization dependency paths (see Path Resolution below). |

### Path Resolution for Dependency Arrays
- Relative path (e.g., `skills/security-checklist`): resolves from the directory containing the agent `.md` file.
- `//...`: resolves from the repository root (or workspace folder if outside a repository).
- `/...`: absolute filesystem path.

---

## 3. Discovery, Scan Depth & Trust

| Scope | Path |
| :--- | :--- |
| **Workspace** | `.agents/agents/<name>.md` or `.agents/agents/<name>/agent.md` |
| **Global** | `~/.gemini/config/agents/<name>.md` or `~/.gemini/config/agents/<name>/agent.md` |
| **Plugins** | `plugins/<plugin-name>/agents/` |

- Scans **one level deep**; register external or deeper agents in `.agents/agents.json` or `~/.gemini/config/agents.json`.
- Shared repositories can set `"personal_customization_dir": "people/{user}"` in `.gemini/config.json`.
- **Workspace Trust**: In the Antigravity App, workspace custom agents stay blocked in Restricted Mode until every folder in the project is trusted.

---

## 4. Built-in Subagents & Multi-Agent Orchestrators

Before authoring a custom subagent, confirm built-ins or orchestrators aren't a better fit:
- **Built-in subagents**: `research` (codebase exploration), `browser` (UI/console/network playtesting; `/browser`), `image-generator` (image generation/editing, up to 3 checks), `self` (clone of caller).
- **`/boost`** *(paid plans)*: Hard, deep single problem (bugs, race conditions, algorithms) via iterative worker + verifier rounds.
- **`/swarm`** *(all plans; org settings on business/enterprise)*: Broad parallel tasks across named workers + verifier on a shared live message board (`@mentions`).
- **`/teamwork`** *(paid plans)*: Long-horizon, multi-milestone projects with scoping interview and independent audit gates.
- **`/run-workflow`**: Python-scripted fan-out/pipeline orchestration collecting structured results across many files/packages.

---

## 5. Runtime Semantics & Monitoring

- **Workspace modes**: `inherit` (same workspace), `branch` (isolated Git worktree), `share` (shared directory storage).
- **Context & safety**: Clean-slate context window on spawn; inherits parent allowed command prefixes, file scopes, and sandbox settings; approvals bubble up; max **10 levels** of nesting.
- **Lifecycle states**: **Running** (cancellable via Stop Subagent / `k`), **Idle** (auto-wakes on message, retains prior context), **Killed** (permanent; temp worktrees cleaned; transcripts kept in JSONL).
- **Direct messaging & controls**:
  - **App**: Click subagent in conversation or **Subagents** sheet in Overview to steer directly.
  - **CLI**: `/agents` (panel), `/tasks` (non-agentic background commands), `Alt+J` (jump to next approval), `Ctrl+K` (fast-path approve), `@<agent>:<role> ...` direct messaging (`#1`/`#2` disambiguation).
  - **Mobile**: Inline card, status pill, `Subagents` sheet, live browser view (`Watch live` / `Take control`), safe `Stop`.
